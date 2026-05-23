from __future__ import annotations

import json
from pathlib import Path
from typing import TypedDict, cast


class PromptRecord(TypedDict):
    zh: str
    en: str


class DatasetRecord(TypedDict):
    id: str
    image_path: str
    prompts: PromptRecord


def load_dataset_records(metadata_file: Path) -> list[DatasetRecord]:
    if not metadata_file.exists():
        raise FileNotFoundError(f"Metadata file does not exist: {metadata_file}.")

    records: list[DatasetRecord] = []
    for line_number, line in enumerate(metadata_file.read_text(encoding="utf-8").splitlines(), start=1):
        stripped_line = line.strip()
        if stripped_line == "":
            continue

        parsed_value = json.loads(stripped_line)
        if not isinstance(parsed_value, dict):
            raise ValueError(f"Dataset record is not an object: file={metadata_file} line={line_number}.")

        image_path = parsed_value.get("image_path")
        prompts = parsed_value.get("prompts")
        if not isinstance(image_path, str):
            raise ValueError(f"Missing image_path string: file={metadata_file} line={line_number}.")
        if not isinstance(prompts, dict):
            raise ValueError(f"Missing prompts object: file={metadata_file} line={line_number}.")

        zh_prompt = prompts.get("zh")
        en_prompt = prompts.get("en")
        if not isinstance(zh_prompt, str) or zh_prompt.strip() == "":
            raise ValueError(f"Missing non-empty prompts.zh: file={metadata_file} line={line_number}.")
        if not isinstance(en_prompt, str):
            raise ValueError(f"Missing prompts.en string: file={metadata_file} line={line_number}.")

        records.append(
            {
                "id": cast(str, parsed_value.get("id", "")),
                "image_path": image_path,
                "prompts": {
                    "zh": zh_prompt.strip(),
                    "en": en_prompt,
                },
            }
        )

    if len(records) == 0:
        raise ValueError(f"Metadata file has no dataset records: {metadata_file}.")
    return records


def resolve_image_path(dataset_dir: Path, image_path: str) -> Path:
    image_file = dataset_dir / image_path
    if not image_file.exists():
        raise FileNotFoundError(f"Image file does not exist: {image_file}.")
    if not image_file.is_file():
        raise ValueError(f"Image path is not a file: {image_file}.")
    return image_file


def write_prompt_file(image_file: Path, zh_prompt: str) -> Path:
    prompt_file = image_file.with_suffix(".txt")
    prompt_file.write_text(f"{zh_prompt}\n", encoding="utf-8")
    return prompt_file


def export_zh_prompts(dataset_dir: Path, metadata_file: Path) -> int:
    records = load_dataset_records(metadata_file)
    exported_count = 0
    for record in records:
        image_file = resolve_image_path(dataset_dir, record["image_path"])
        write_prompt_file(image_file, record["prompts"]["zh"])
        exported_count += 1
    return exported_count
