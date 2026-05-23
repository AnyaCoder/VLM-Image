from __future__ import annotations

import argparse
from pathlib import Path

from qwen_image_tools.optimizer.export_zh_prompts import export_zh_prompts


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Export Chinese prompts to sidecar .txt files next to dataset images."
    )
    parser.add_argument("--dataset-dir", required=True, type=Path)
    parser.add_argument("--metadata-file", required=True, type=Path)
    return parser.parse_args()


def main() -> None:
    namespace = parse_args()
    exported_count = export_zh_prompts(namespace.dataset_dir, namespace.metadata_file)
    print(f"Exported {exported_count} Chinese prompt sidecar files.")


if __name__ == "__main__":
    main()
