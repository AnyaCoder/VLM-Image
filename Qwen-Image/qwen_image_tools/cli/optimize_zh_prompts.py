from __future__ import annotations

import argparse
from pathlib import Path

from qwen_image_tools.cli.args import (
    parse_non_negative_float,
    parse_positive_float,
    parse_positive_int,
)
from qwen_image_tools.optimizer.zh_prompts import optimize_dataset


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Use Doubao to optimize Chinese prompts in dataset.jsonl for focused LoRA captions."
    )
    parser.add_argument("--input-jsonl", required=True, type=Path)
    parser.add_argument("--output-jsonl", required=True, type=Path)
    parser.add_argument("--raw-output-dir", required=True, type=Path)
    parser.add_argument("--model", required=True)
    parser.add_argument("--api-timeout-seconds", required=True, type=parse_positive_float)
    parser.add_argument("--retry-count", required=True, type=parse_positive_int)
    parser.add_argument("--request-delay-seconds", required=True, type=parse_non_negative_float)
    parser.add_argument("--dataset-dir", required=True, type=Path)
    parser.add_argument("--write-sidecar-txt", action="store_true")
    return parser.parse_args()


def main() -> None:
    namespace = parse_args()
    optimized_count = optimize_dataset(
        namespace.input_jsonl,
        namespace.output_jsonl,
        namespace.raw_output_dir,
        namespace.model,
        namespace.api_timeout_seconds,
        namespace.retry_count,
        namespace.request_delay_seconds,
        namespace.write_sidecar_txt,
        namespace.dataset_dir,
    )
    print(f"Optimized {optimized_count} Chinese prompts.")


if __name__ == "__main__":
    main()
