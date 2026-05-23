import logging
from pathlib import Path
from typing import cast

import httpx
from openai import OpenAI
from tqdm import tqdm

from qwen_image_tools.common.constants import ARK_BASE_URL
from qwen_image_tools.common.rate_limit import (
    create_rate_limit_state,
    wait_for_named_rate_limit,
    wait_for_url_rate_limit,
)
from qwen_image_tools.common.types import (
    Config,
    DatasetRecord,
    DownloadedImage,
    DoubaoInfo,
    JsonObject,
    OutputPaths,
    PageContext,
    PipelineState,
    PromptResult,
    RateLimitState,
    SearchCandidate,
)
from qwen_image_tools.common.utils import (
    append_error_record,
    append_jsonl,
    build_output_paths,
    create_doubao_client,
    create_http_client,
    ensure_output_paths,
    make_json_safe,
    read_jsonl,
    read_queries,
    read_required_env,
    run_with_retries,
    sanitize_dataset_name,
)
from qwen_image_tools.crawler.image import download_and_save_image
from qwen_image_tools.crawler.page_context import build_minimal_page_context, fetch_page_context
from qwen_image_tools.crawler.search import search_candidates_for_query
from qwen_image_tools.labeler.doubao import label_image_with_doubao


def build_dataset_record(
    config: Config,
    downloaded_image: DownloadedImage,
    page_context: PageContext,
    prompts: PromptResult,
    doubao: DoubaoInfo,
) -> DatasetRecord:
    return {
        "id": downloaded_image["id"],
        "dataset_name": config["dataset_name"],
        "topic": config["topic"],
        "image_path": downloaded_image["image_path"],
        "source": downloaded_image["source"],
        "image": downloaded_image["image"],
        "page_context": page_context,
        "prompts": {"zh": prompts["zh"], "en": prompts["en"]},
        "doubao": {
            "model": doubao["model"],
            "labeled_at": doubao["labeled_at"],
            "raw_response_path": doubao["raw_response_path"],
        },
    }


def load_existing_dataset_state(dataset_path: Path) -> PipelineState:
    existing_records = read_jsonl(dataset_path)
    existing_ids: set[str] = set()
    existing_image_urls: set[str] = set()
    existing_hashes: set[str] = set()
    for record in existing_records:
        id_value = record.get("id")
        if isinstance(id_value, str):
            existing_ids.add(id_value)

        source_value = record.get("source")
        if isinstance(source_value, dict):
            image_url_value = source_value.get("image_url")
            if isinstance(image_url_value, str):
                existing_image_urls.add(image_url_value)

        image_value = record.get("image")
        if isinstance(image_value, dict):
            sha256_value = image_value.get("sha256")
            if isinstance(sha256_value, str):
                existing_hashes.add(sha256_value)

    return {
        "sample_count": len(existing_ids),
        "seen_image_urls": existing_image_urls,
        "seen_hashes": existing_hashes,
        "rate_limit_state": create_rate_limit_state(),
    }


def process_candidate(
    config: Config,
    paths: OutputPaths,
    page_client: httpx.Client,
    download_client: httpx.Client,
    doubao_client: OpenAI,
    candidate: SearchCandidate,
    pipeline_state: PipelineState,
) -> tuple[DatasetRecord | None, PipelineState]:
    current_rate_limit_state = pipeline_state["rate_limit_state"]
    current_seen_hashes = set(pipeline_state["seen_hashes"])
    page_context: PageContext
    try:
        current_rate_limit_state = wait_for_url_rate_limit(
            current_rate_limit_state,
            "page_context",
            candidate["source"]["page_url"],
            config["request_delay_seconds"],
        )
        page_context = run_with_retries(
            "fetch_page_context",
            config["retry_count"],
            config["request_delay_seconds"],
            {
                "page_url": candidate["source"]["page_url"],
                "image_url": candidate["source"]["image_url"],
            },
            lambda: fetch_page_context(page_client, candidate),
        )
    except Exception as error:
        append_error_record(
            paths["page_context_errors"],
            "page_context",
            error,
            config["retry_count"],
            {
                "page_url": candidate["source"]["page_url"],
                "image_url": candidate["source"]["image_url"],
                "title": candidate["source"]["title"],
            },
        )
        page_context = build_minimal_page_context(candidate, "fallback_after_page_context_error")

    append_jsonl(paths["page_contexts"], cast(JsonObject, make_json_safe(page_context)))

    try:
        current_rate_limit_state = wait_for_url_rate_limit(
            current_rate_limit_state,
            "download",
            candidate["source"]["image_url"],
            config["request_delay_seconds"],
        )
        downloaded_image = run_with_retries(
            "download_image",
            config["retry_count"],
            config["request_delay_seconds"],
            {"image_url": candidate["source"]["image_url"]},
            lambda: download_and_save_image(
                download_client,
                candidate,
                paths,
                config["max_image_bytes"],
                config["min_long_side"],
                config["min_short_side"],
            ),
        )
    except Exception as error:
        append_error_record(
            paths["download_errors"],
            "download",
            error,
            config["retry_count"],
            {
                "image_url": candidate["source"]["image_url"],
                "page_url": candidate["source"]["page_url"],
                "title": candidate["source"]["title"],
            },
        )
        return None, {
            "sample_count": pipeline_state["sample_count"],
            "seen_image_urls": set(pipeline_state["seen_image_urls"]),
            "seen_hashes": current_seen_hashes,
            "rate_limit_state": current_rate_limit_state,
        }

    append_jsonl(paths["downloaded_images"], cast(JsonObject, make_json_safe(downloaded_image)))
    image_hash = downloaded_image["image"]["sha256"]
    if image_hash in current_seen_hashes:
        return None, {
            "sample_count": pipeline_state["sample_count"],
            "seen_image_urls": set(pipeline_state["seen_image_urls"]),
            "seen_hashes": current_seen_hashes,
            "rate_limit_state": current_rate_limit_state,
        }
    current_seen_hashes.add(image_hash)

    try:
        current_rate_limit_state = wait_for_named_rate_limit(
            current_rate_limit_state,
            "doubao",
            config["label_model"],
            config["request_delay_seconds"],
        )
        prompts, doubao = run_with_retries(
            "label_image_with_doubao",
            config["retry_count"],
            config["request_delay_seconds"],
            {
                "image_id": downloaded_image["id"],
                "image_path": downloaded_image["image_path"],
                "model": config["label_model"],
            },
            lambda: label_image_with_doubao(
                doubao_client,
                config["label_model"],
                config["topic"],
                downloaded_image,
                page_context,
                paths,
            ),
        )
    except Exception as error:
        append_error_record(
            paths["label_errors"],
            "label",
            error,
            config["retry_count"],
            {
                "image_id": downloaded_image["id"],
                "image_path": downloaded_image["image_path"],
                "model": config["label_model"],
                "image_url": candidate["source"]["image_url"],
            },
        )
        return None, {
            "sample_count": pipeline_state["sample_count"],
            "seen_image_urls": set(pipeline_state["seen_image_urls"]),
            "seen_hashes": current_seen_hashes,
            "rate_limit_state": current_rate_limit_state,
        }

    label_record: JsonObject = {
        "id": downloaded_image["id"],
        "prompts": cast(JsonObject, make_json_safe(prompts)),
        "doubao": cast(JsonObject, make_json_safe(doubao)),
    }
    append_jsonl(paths["doubao_labels"], label_record)
    return build_dataset_record(config, downloaded_image, page_context, prompts, doubao), {
        "sample_count": pipeline_state["sample_count"],
        "seen_image_urls": set(pipeline_state["seen_image_urls"]),
        "seen_hashes": current_seen_hashes,
        "rate_limit_state": current_rate_limit_state,
    }


def process_query(
    config: Config,
    paths: OutputPaths,
    search_client: httpx.Client,
    page_client: httpx.Client,
    download_client: httpx.Client,
    doubao_client: OpenAI,
    query: str,
    pipeline_state: PipelineState,
    sample_progress: tqdm,
) -> PipelineState:
    current_rate_limit_state = wait_for_named_rate_limit(
        pipeline_state["rate_limit_state"],
        "search",
        config["search_backend"],
        config["request_delay_seconds"],
    )
    candidates = run_with_retries(
        "search_images",
        config["retry_count"],
        config["request_delay_seconds"],
        {
            "query": query,
            "region": config["search_region"],
            "search_backend": config["search_backend"],
        },
        lambda: search_candidates_for_query(
            config["search_backend"],
            search_client,
            query,
            config["search_region"],
            config["search_results_per_query"],
            config["page_timeout_seconds"],
        ),
    )

    current_sample_count = pipeline_state["sample_count"]
    current_seen_image_urls = set(pipeline_state["seen_image_urls"])
    current_seen_hashes = set(pipeline_state["seen_hashes"])
    for candidate in tqdm(candidates, desc=f"query={query}", leave=False):
        append_jsonl(paths["search_candidates"], cast(JsonObject, make_json_safe(candidate)))
        image_url = candidate["source"]["image_url"]
        if image_url in current_seen_image_urls:
            continue
        current_seen_image_urls.add(image_url)

        candidate_state: PipelineState = {
            "sample_count": current_sample_count,
            "seen_image_urls": current_seen_image_urls,
            "seen_hashes": current_seen_hashes,
            "rate_limit_state": current_rate_limit_state,
        }
        dataset_record, next_candidate_state = process_candidate(
            config,
            paths,
            page_client,
            download_client,
            doubao_client,
            candidate,
            candidate_state,
        )
        current_seen_image_urls = set(next_candidate_state["seen_image_urls"])
        current_seen_hashes = set(next_candidate_state["seen_hashes"])
        current_rate_limit_state = next_candidate_state["rate_limit_state"]
        if dataset_record is None:
            continue

        append_jsonl(paths["dataset"], cast(JsonObject, make_json_safe(dataset_record)))
        current_sample_count += 1
        sample_progress.update(1)
        logging.info(
            "dataset_record_added",
            extra={
                "image_id": dataset_record["id"],
                "sample_count": current_sample_count,
                "max_images": config["max_images"],
            },
        )
        if current_sample_count >= config["max_images"]:
            break

    return {
        "sample_count": current_sample_count,
        "seen_image_urls": current_seen_image_urls,
        "seen_hashes": current_seen_hashes,
        "rate_limit_state": current_rate_limit_state,
    }


def run_pipeline(config: Config) -> None:
    sanitized_dataset_name = sanitize_dataset_name(config["dataset_name"])
    runtime_config = dict(config)
    runtime_config["dataset_name"] = sanitized_dataset_name
    typed_runtime_config = cast(Config, runtime_config)

    api_key = read_required_env("ARK_API_KEY", ARK_BASE_URL)
    paths = build_output_paths(config["output_root"], sanitized_dataset_name)
    ensure_output_paths(paths)
    queries = read_queries(config["queries_file"])
    doubao_client = create_doubao_client(api_key, config["api_timeout_seconds"])
    pipeline_state = load_existing_dataset_state(paths["dataset"])

    if pipeline_state["sample_count"] >= config["max_images"]:
        logging.info(
            "dataset_already_complete",
            extra={"sample_count": pipeline_state["sample_count"], "max_images": config["max_images"]},
        )
        return

    with tqdm(
        total=config["max_images"],
        initial=pipeline_state["sample_count"],
        desc="dataset samples",
        unit="sample",
    ) as sample_progress:
        with create_http_client(config["page_timeout_seconds"]) as search_client:
            with create_http_client(config["page_timeout_seconds"]) as page_client:
                with create_http_client(config["download_timeout_seconds"]) as download_client:
                    for query in queries:
                        if pipeline_state["sample_count"] >= config["max_images"]:
                            break
                        try:
                            pipeline_state = process_query(
                                typed_runtime_config,
                                paths,
                                search_client,
                                page_client,
                                download_client,
                                doubao_client,
                                query,
                                pipeline_state,
                                sample_progress,
                            )
                        except Exception as error:
                            append_error_record(
                                paths["search_errors"],
                                "search",
                                error,
                                config["retry_count"],
                                {
                                    "query": query,
                                    "region": config["search_region"],
                                    "search_backend": config["search_backend"],
                                },
                            )
                            continue

    if pipeline_state["sample_count"] < config["max_images"]:
        raise RuntimeError(
            f"Insufficient valid images: target={config['max_images']} actual={pipeline_state['sample_count']} "
            f"dataset_path={paths['dataset']} error_dir={paths['errors_dir']}."
        )
