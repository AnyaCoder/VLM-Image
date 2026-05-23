from __future__ import annotations

import argparse
from pathlib import Path

from qwen_image_tools.cli.args import (
    parse_non_negative_float,
    parse_positive_float,
    parse_positive_int,
)
from qwen_image_tools.common.types import Config
from qwen_image_tools.common.utils import setup_logging
from qwen_image_tools.pipelines.crawl_label import run_pipeline


def parse_args() -> Config:
    parser = argparse.ArgumentParser(
        description="Crawl topic images, collect page context, and reverse prompts with Doubao."
    )
    parser.add_argument("--dataset-name", required=True)
    parser.add_argument("--topic", required=True)
    parser.add_argument("--queries-file", required=True, type=Path)
    parser.add_argument("--output-root", required=True, type=Path)
    parser.add_argument("--max-images", required=True, type=parse_positive_int)
    parser.add_argument("--search-backend", required=True, choices=["baidu", "ddgs"])
    parser.add_argument("--search-region", required=True)
    parser.add_argument("--search-results-per-query", required=True, type=parse_positive_int)
    parser.add_argument("--min-long-side", required=True, type=parse_positive_int)
    parser.add_argument("--min-short-side", required=True, type=parse_positive_int)
    parser.add_argument("--max-image-bytes", required=True, type=parse_positive_int)
    parser.add_argument("--download-timeout-seconds", required=True, type=parse_positive_float)
    parser.add_argument("--page-timeout-seconds", required=True, type=parse_positive_float)
    parser.add_argument("--api-timeout-seconds", required=True, type=parse_positive_float)
    parser.add_argument("--retry-count", required=True, type=parse_positive_int)
    parser.add_argument("--request-delay-seconds", required=True, type=parse_non_negative_float)
    parser.add_argument("--label-model", required=True)
    namespace = parser.parse_args()

    return {
        "dataset_name": namespace.dataset_name,
        "topic": namespace.topic,
        "queries_file": namespace.queries_file,
        "output_root": namespace.output_root,
        "max_images": namespace.max_images,
        "search_backend": namespace.search_backend,
        "search_region": namespace.search_region,
        "search_results_per_query": namespace.search_results_per_query,
        "min_long_side": namespace.min_long_side,
        "min_short_side": namespace.min_short_side,
        "max_image_bytes": namespace.max_image_bytes,
        "download_timeout_seconds": namespace.download_timeout_seconds,
        "page_timeout_seconds": namespace.page_timeout_seconds,
        "api_timeout_seconds": namespace.api_timeout_seconds,
        "retry_count": namespace.retry_count,
        "request_delay_seconds": namespace.request_delay_seconds,
        "label_model": namespace.label_model,
    }


def main() -> None:
    setup_logging()
    config = parse_args()
    run_pipeline(config)


if __name__ == "__main__":
    main()
