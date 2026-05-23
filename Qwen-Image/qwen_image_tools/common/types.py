from pathlib import Path
from typing import TypeVar, TypedDict


JsonPrimitive = str | int | float | bool | None
JsonValue = JsonPrimitive | list["JsonValue"] | dict[str, "JsonValue"]
JsonObject = dict[str, JsonValue]
RetryResult = TypeVar("RetryResult")


class Config(TypedDict):
    dataset_name: str
    topic: str
    queries_file: Path
    output_root: Path
    max_images: int
    search_backend: str
    search_region: str
    search_results_per_query: int
    min_long_side: int
    min_short_side: int
    max_image_bytes: int
    download_timeout_seconds: float
    page_timeout_seconds: float
    api_timeout_seconds: float
    retry_count: int
    request_delay_seconds: float
    label_model: str


class OutputPaths(TypedDict):
    dataset_dir: Path
    images_dir: Path
    metadata_dir: Path
    errors_dir: Path
    raw_responses_dir: Path
    search_candidates: Path
    page_contexts: Path
    downloaded_images: Path
    doubao_labels: Path
    dataset: Path
    search_errors: Path
    page_context_errors: Path
    download_errors: Path
    label_errors: Path


class SourceInfo(TypedDict):
    image_url: str
    page_url: str
    domain: str
    title: str
    query: str
    search_backend: str


class SearchCandidate(TypedDict):
    source: SourceInfo
    raw: JsonObject
    searched_at: str


class PageContext(TypedDict):
    page_url: str
    status: str
    search_title: str
    page_title: str
    meta_description: str
    image_alt: str
    image_title: str
    figcaption: str
    nearby_text: str
    extracted_at: str


class ImageInfo(TypedDict):
    sha256: str
    width: int
    height: int
    format: str
    bytes: int
    content_type: str
    downloaded_at: str


class DownloadedImage(TypedDict):
    id: str
    image_path: str
    source: SourceInfo
    image: ImageInfo


class PromptResult(TypedDict):
    zh: str
    en: str


class DoubaoInfo(TypedDict):
    model: str
    labeled_at: str
    raw_response_path: str


class DatasetRecord(TypedDict):
    id: str
    dataset_name: str
    topic: str
    image_path: str
    source: SourceInfo
    image: ImageInfo
    page_context: PageContext
    prompts: PromptResult
    doubao: DoubaoInfo


class RateLimitState(TypedDict):
    last_request_at_by_key: dict[str, float]


class PipelineState(TypedDict):
    sample_count: int
    seen_image_urls: set[str]
    seen_hashes: set[str]
    rate_limit_state: RateLimitState
