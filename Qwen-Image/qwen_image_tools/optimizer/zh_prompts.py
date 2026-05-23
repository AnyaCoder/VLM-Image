from __future__ import annotations

import json
from pathlib import Path
from typing import TypedDict, cast

from openai import OpenAI
from tqdm import tqdm

from qwen_image_tools.common.constants import API_IMAGE_MAX_SIDE, ARK_BASE_URL
from qwen_image_tools.common.rate_limit import create_rate_limit_state, wait_for_named_rate_limit
from qwen_image_tools.common.types import JsonObject, RateLimitState
from qwen_image_tools.common.utils import (
    append_jsonl,
    create_doubao_client,
    make_json_safe,
    read_required_env,
    run_with_retries,
    utc_now_iso,
    write_json,
)
from qwen_image_tools.crawler.image import image_file_to_data_url
from qwen_image_tools.labeler.doubao import extract_response_text, response_to_json_object


class SourceRecord(TypedDict):
    title: str
    query: str


class PromptRecord(TypedDict):
    zh: str
    en: str


class DatasetRecord(TypedDict):
    id: str
    dataset_name: str
    topic: str
    image_path: str
    source: SourceRecord
    prompts: PromptRecord


class OptimizedPromptRecord(TypedDict):
    zh: str


class OptimizationInfo(TypedDict):
    model: str
    optimized_at: str
    raw_response_path: str


def load_dataset_records(input_jsonl: Path) -> list[DatasetRecord]:
    if not input_jsonl.exists():
        raise FileNotFoundError(f"Input JSONL does not exist: {input_jsonl}.")

    records: list[DatasetRecord] = []
    for line_number, line in enumerate(input_jsonl.read_text(encoding="utf-8").splitlines(), start=1):
        stripped_line = line.strip()
        if stripped_line == "":
            continue
        parsed_value = json.loads(stripped_line)
        if not isinstance(parsed_value, dict):
            raise ValueError(f"Record is not an object: file={input_jsonl} line={line_number}.")

        record_id = parsed_value.get("id")
        dataset_name = parsed_value.get("dataset_name")
        topic = parsed_value.get("topic")
        image_path = parsed_value.get("image_path")
        prompts = parsed_value.get("prompts")
        source = parsed_value.get("source")
        if not isinstance(record_id, str) or record_id == "":
            raise ValueError(f"Missing id string: file={input_jsonl} line={line_number}.")
        if not isinstance(dataset_name, str):
            raise ValueError(f"Missing dataset_name string: file={input_jsonl} line={line_number}.")
        if not isinstance(topic, str):
            raise ValueError(f"Missing topic string: file={input_jsonl} line={line_number}.")
        if not isinstance(image_path, str):
            raise ValueError(f"Missing image_path string: file={input_jsonl} line={line_number}.")
        if not isinstance(prompts, dict):
            raise ValueError(f"Missing prompts object: file={input_jsonl} line={line_number}.")
        if not isinstance(source, dict):
            raise ValueError(f"Missing source object: file={input_jsonl} line={line_number}.")

        zh_prompt = prompts.get("zh")
        en_prompt = prompts.get("en")
        title = source.get("title")
        query = source.get("query")
        if not isinstance(zh_prompt, str) or zh_prompt.strip() == "":
            raise ValueError(f"Missing non-empty prompts.zh: file={input_jsonl} line={line_number}.")
        if not isinstance(en_prompt, str):
            raise ValueError(f"Missing prompts.en string: file={input_jsonl} line={line_number}.")
        if not isinstance(title, str):
            title = ""
        if not isinstance(query, str):
            query = ""

        records.append(
            {
                "id": record_id,
                "dataset_name": dataset_name,
                "topic": topic,
                "image_path": image_path,
                "source": {
                    "title": title,
                    "query": query,
                },
                "prompts": {
                    "zh": zh_prompt.strip(),
                    "en": en_prompt,
                },
            }
        )

    if len(records) == 0:
        raise ValueError(f"Input JSONL has no records: {input_jsonl}.")
    return records


def read_existing_output_ids(output_jsonl: Path) -> set[str]:
    if not output_jsonl.exists():
        return set()

    record_ids: set[str] = set()
    for line_number, line in enumerate(output_jsonl.read_text(encoding="utf-8").splitlines(), start=1):
        stripped_line = line.strip()
        if stripped_line == "":
            continue
        parsed_value = json.loads(stripped_line)
        if not isinstance(parsed_value, dict):
            raise ValueError(f"Output record is not an object: file={output_jsonl} line={line_number}.")
        record_id = parsed_value.get("id")
        if isinstance(record_id, str):
            record_ids.add(record_id)
    return record_ids


def resolve_image_path(dataset_dir: Path, image_path: str) -> Path:
    image_file = dataset_dir / image_path
    if not image_file.exists():
        raise FileNotFoundError(f"Image file does not exist: {image_file}.")
    if not image_file.is_file():
        raise ValueError(f"Image path is not a file: {image_file}.")
    return image_file


def build_optimization_instruction(record: DatasetRecord) -> str:
    original_prompt = record["prompts"]["zh"]
    return (
        "你是用于 LoRA 训练数据集的中文提示词清洗器。\n"
        "任务：结合图片和原始中文提示词，把提示词改写成统一、短而准确、只关注主体核心特征的训练 caption。\n"
        "必须遵守：\n"
        "1. 只返回一个严格 JSON 对象，且只能包含一个字符串字段：\"zh\"。\n"
        "2. 不要使用固定型号开头；具体型号、变体、版本必须根据图片可见内容和原提示词判断。\n"
        "3. 句式尽量统一为：主体，姿态/动作，视角或构图，关键可见结构/标识，主要背景。\n"
        "4. 保留主体类型、可确认型号/变体、姿态/动作、视角、关键可见结构、涂装、标识、主要背景。\n"
        "5. 删除无关画质词和风格词，例如：高清、超高清、4K、电影感、大师作品、细节拉满、真实摄影、专业摄影、画面锐利、逼真、氛围感。\n"
        "6. 删除重复修饰、主观评价、营销词和无法稳定学习的空泛词。\n"
        "7. 不要新增图片中不确定的事实；不确定的型号或标识就用更泛化的主体描述。\n"
        "8. 中文自然流畅，长度控制在 60 到 120 个汉字左右。\n"
        f"数据主题：{record['topic']}\n"
        f"搜索标题：{record['source']['title']}\n"
        f"搜索词：{record['source']['query']}\n"
        f"原始中文提示词：{original_prompt}"
    )


def parse_optimized_prompt(response_text: str) -> OptimizedPromptRecord:
    stripped_text = response_text.strip()
    if stripped_text.startswith("```") or stripped_text.endswith("```"):
        raise ValueError(f"Doubao returned Markdown instead of strict JSON: {stripped_text!r}.")

    parsed_value = json.loads(stripped_text)
    if not isinstance(parsed_value, dict):
        raise ValueError(f"Doubao JSON is not an object: {parsed_value!r}.")
    if set(parsed_value.keys()) != {"zh"}:
        raise ValueError(f"Doubao JSON keys must be exactly {{'zh'}}, got {set(parsed_value.keys())}.")

    zh_prompt = parsed_value["zh"]
    if not isinstance(zh_prompt, str) or zh_prompt.strip() == "":
        raise ValueError(f"Doubao optimized zh must be a non-empty string: {parsed_value!r}.")
    return {"zh": " ".join(zh_prompt.split())}


def optimize_prompt_once(
    client: OpenAI,
    model: str,
    record: DatasetRecord,
    image_path: Path,
) -> tuple[OptimizedPromptRecord, JsonObject]:
    data_url = image_file_to_data_url(image_path, API_IMAGE_MAX_SIDE)
    response = client.responses.create(
        model=model,
        input=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "input_image",
                        "image_url": data_url,
                    },
                    {
                        "type": "input_text",
                        "text": build_optimization_instruction(record),
                    },
                ],
            }
        ],
    )
    response_payload = response_to_json_object(response)
    response_text = extract_response_text(response, response_payload)
    optimized_prompt = parse_optimized_prompt(response_text)
    return optimized_prompt, response_payload


def optimize_prompt_with_retries(
    client: OpenAI,
    model: str,
    record: DatasetRecord,
    image_path: Path,
    retry_count: int,
    request_delay_seconds: float,
) -> tuple[OptimizedPromptRecord, JsonObject]:
    return run_with_retries(
        "optimize_prompt_with_doubao",
        retry_count,
        request_delay_seconds,
        {
            "image_id": record["id"],
            "image_path": record["image_path"],
            "model": model,
        },
        lambda: optimize_prompt_once(client, model, record, image_path),
    )


def write_sidecar_txt(dataset_dir: Path, image_path: str, zh_prompt: str) -> None:
    image_file = dataset_dir / image_path
    if not image_file.exists():
        raise FileNotFoundError(f"Image file does not exist: {image_file}.")
    text_file = image_file.with_suffix(".txt")
    text_file.write_text(f"{zh_prompt}\n", encoding="utf-8")


def build_output_record(
    record: DatasetRecord,
    optimized_prompt: OptimizedPromptRecord,
    optimization_info: OptimizationInfo,
) -> JsonObject:
    output_record = cast(JsonObject, make_json_safe(record))
    output_record["prompts"] = {
        "zh": optimized_prompt["zh"],
        "en": record["prompts"]["en"],
    }
    output_record["prompt_optimization"] = optimization_info
    output_record["original_prompts"] = {
        "zh": record["prompts"]["zh"],
        "en": record["prompts"]["en"],
    }
    return output_record


def optimize_dataset(
    input_jsonl: Path,
    output_jsonl: Path,
    raw_output_dir: Path,
    model: str,
    api_timeout_seconds: float,
    retry_count: int,
    request_delay_seconds: float,
    write_sidecar_files: bool,
    dataset_dir: Path,
) -> int:
    output_jsonl.parent.mkdir(parents=True, exist_ok=True)
    raw_output_dir.mkdir(parents=True, exist_ok=True)
    records = load_dataset_records(input_jsonl)
    existing_ids = read_existing_output_ids(output_jsonl)
    pending_records = [record for record in records if record["id"] not in existing_ids]
    client = create_doubao_client(read_required_env("ARK_API_KEY", ARK_BASE_URL), api_timeout_seconds)
    rate_limit_state: RateLimitState = create_rate_limit_state()

    optimized_count = 0
    with tqdm(total=len(pending_records), desc="optimize prompts", unit="prompt") as progress:
        for record in pending_records:
            image_path = resolve_image_path(dataset_dir, record["image_path"])
            rate_limit_state = wait_for_named_rate_limit(
                rate_limit_state,
                "doubao_prompt_optimizer",
                model,
                request_delay_seconds,
            )
            optimized_prompt, raw_response = optimize_prompt_with_retries(
                client,
                model,
                record,
                image_path,
                retry_count,
                request_delay_seconds,
            )
            raw_response_path = raw_output_dir / f"{record['id']}.json"
            write_json(raw_response_path, raw_response)
            optimization_info: OptimizationInfo = {
                "model": model,
                "optimized_at": utc_now_iso(),
                "raw_response_path": raw_response_path.as_posix(),
            }
            append_jsonl(output_jsonl, build_output_record(record, optimized_prompt, optimization_info))
            if write_sidecar_files:
                write_sidecar_txt(dataset_dir, record["image_path"], optimized_prompt["zh"])
            optimized_count += 1
            progress.update(1)

    return optimized_count
