import json
import logging
import os
import time
from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import cast
from urllib.parse import urlparse

import httpx
from openai import OpenAI

from qwen_image_tools.common.constants import ARK_BASE_URL, HTTP_CONNECT_TIMEOUT_SECONDS, USER_AGENT
from qwen_image_tools.common.errors import PipelineError
from qwen_image_tools.common.types import JsonObject, JsonValue, OutputPaths, RetryResult


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def sanitize_dataset_name(dataset_name: str) -> str:
    if dataset_name in ("", ".", ".."):
        raise ValueError(f"Invalid dataset name: {dataset_name!r}.")
    if "/" in dataset_name or "\\" in dataset_name:
        raise ValueError(f"Dataset name must not contain path separators: {dataset_name!r}.")

    allowed_chars: list[str] = []
    for char in dataset_name:
        if char.isalnum() or char in ("-", "_", "."):
            allowed_chars.append(char)
        else:
            raise ValueError(
                f"Dataset name contains unsupported character {char!r}: {dataset_name!r}."
            )
    return "".join(allowed_chars)


def build_output_paths(output_root: Path, dataset_name: str) -> OutputPaths:
    dataset_dir = output_root / dataset_name
    images_dir = dataset_dir / "images"
    metadata_dir = dataset_dir / "metadata"
    errors_dir = dataset_dir / "errors"
    raw_responses_dir = dataset_dir / "raw_responses"
    return {
        "dataset_dir": dataset_dir,
        "images_dir": images_dir,
        "metadata_dir": metadata_dir,
        "errors_dir": errors_dir,
        "raw_responses_dir": raw_responses_dir,
        "search_candidates": metadata_dir / "search_candidates.jsonl",
        "page_contexts": metadata_dir / "page_contexts.jsonl",
        "downloaded_images": metadata_dir / "downloaded_images.jsonl",
        "doubao_labels": metadata_dir / "doubao_labels.jsonl",
        "dataset": metadata_dir / "dataset.jsonl",
        "search_errors": errors_dir / "search_errors.jsonl",
        "page_context_errors": errors_dir / "page_context_errors.jsonl",
        "download_errors": errors_dir / "download_errors.jsonl",
        "label_errors": errors_dir / "label_errors.jsonl",
    }


def ensure_output_paths(paths: OutputPaths) -> None:
    directory_paths = [
        paths["images_dir"],
        paths["metadata_dir"],
        paths["errors_dir"],
        paths["raw_responses_dir"],
    ]
    for directory_path in directory_paths:
        directory_path.mkdir(parents=True, exist_ok=True)

    jsonl_paths = [
        paths["search_candidates"],
        paths["page_contexts"],
        paths["downloaded_images"],
        paths["doubao_labels"],
        paths["dataset"],
        paths["search_errors"],
        paths["page_context_errors"],
        paths["download_errors"],
        paths["label_errors"],
    ]
    for jsonl_path in jsonl_paths:
        jsonl_path.touch(exist_ok=True)


def read_queries(queries_file: Path) -> list[str]:
    if not queries_file.exists():
        raise FileNotFoundError(f"Queries file does not exist: {queries_file}.")

    lines = queries_file.read_text(encoding="utf-8").splitlines()
    queries: list[str] = []
    for line in lines:
        stripped_line = line.strip()
        if not stripped_line:
            continue
        if stripped_line.startswith("#"):
            continue
        queries.append(stripped_line)

    if len(queries) == 0:
        raise ValueError(f"Queries file has no usable queries: {queries_file}.")
    return queries


def read_required_env(name: str, base_url: str) -> str:
    value = os.environ.get(name)
    if value is None or value.strip() == "":
        raise EnvironmentError(
            f"Missing required environment variable {name}. "
            f"Set it before calling Doubao through Ark base_url={base_url}."
        )
    return value.strip()


def create_http_client(timeout_seconds: float) -> httpx.Client:
    timeout = httpx.Timeout(
        timeout_seconds,
        connect=HTTP_CONNECT_TIMEOUT_SECONDS,
        read=timeout_seconds,
        write=timeout_seconds,
        pool=timeout_seconds,
    )
    return httpx.Client(
        timeout=timeout,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    )


def create_doubao_client(api_key: str, api_timeout_seconds: float) -> OpenAI:
    return OpenAI(
        base_url=ARK_BASE_URL,
        api_key=api_key,
        timeout=api_timeout_seconds,
    )


def append_jsonl(path: Path, record: Mapping[str, JsonValue]) -> None:
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(record, ensure_ascii=False, sort_keys=True))
        file.write("\n")


def write_json(path: Path, payload: JsonValue) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True),
        encoding="utf-8",
    )


def read_jsonl(path: Path) -> list[JsonObject]:
    if not path.exists():
        return []

    records: list[JsonObject] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        stripped_line = line.strip()
        if not stripped_line:
            continue
        value = json.loads(stripped_line)
        if not isinstance(value, dict):
            raise ValueError(f"JSONL record is not an object: path={path} line={line_number}.")
        records.append(cast(JsonObject, value))
    return records


def make_json_safe(value: object) -> JsonValue:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value

    if isinstance(value, Path):
        return str(value)

    if isinstance(value, dict):
        safe_dict: JsonObject = {}
        for key, item in value.items():
            safe_dict[str(key)] = make_json_safe(item)
        return safe_dict

    if isinstance(value, (list, tuple, set)):
        return [make_json_safe(item) for item in value]

    model_dump_method = getattr(value, "model_dump", None)
    if callable(model_dump_method):
        dumped_value = model_dump_method(mode="json")
        return make_json_safe(dumped_value)

    return str(value)


def build_error_record(
    stage: str,
    error: Exception,
    attempts: int,
    context: Mapping[str, JsonValue],
) -> JsonObject:
    return {
        "stage": stage,
        "error_type": type(error).__name__,
        "message": str(error),
        "attempts": attempts,
        "context": make_json_safe(dict(context)),
        "created_at": utc_now_iso(),
    }


def append_error_record(
    path: Path,
    stage: str,
    error: Exception,
    attempts: int,
    context: Mapping[str, JsonValue],
) -> None:
    append_jsonl(path, build_error_record(stage, error, attempts, context))


def run_with_retries(
    operation_name: str,
    retry_count: int,
    delay_seconds: float,
    context: Mapping[str, JsonValue],
    operation: Callable[[], RetryResult],
) -> RetryResult:
    last_error: Exception | None = None
    for attempt in range(1, retry_count + 1):
        try:
            return operation()
        except Exception as error:
            last_error = error
            logging.warning(
                "operation_failed",
                extra={
                    "operation": operation_name,
                    "attempt": attempt,
                    "retry_count": retry_count,
                    "operation_context": dict(context),
                    "error_type": type(error).__name__,
                    "error_message": str(error),
                },
            )
            if attempt < retry_count:
                time.sleep(delay_seconds)

    if last_error is None:
        raise PipelineError(
            f"Operation failed without an exception: operation={operation_name}."
        )
    raise last_error


def clean_text(value: str, max_chars: int) -> str:
    cleaned_value = " ".join(value.split())
    if len(cleaned_value) <= max_chars:
        return cleaned_value
    return cleaned_value[:max_chars].rstrip()


def first_non_empty_text(values: list[object]) -> str:
    for value in values:
        if isinstance(value, str) and value.strip() != "":
            return value.strip()
    return ""


def looks_like_http_url(value: str) -> bool:
    parsed_url = urlparse(value)
    return parsed_url.scheme in ("http", "https") and parsed_url.netloc != ""


def get_domain(page_url: str, image_url: str) -> str:
    url_value = page_url if page_url else image_url
    parsed_url = urlparse(url_value)
    return parsed_url.netloc
