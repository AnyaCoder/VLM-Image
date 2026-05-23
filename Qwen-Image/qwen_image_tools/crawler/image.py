import base64
import hashlib
import io
from pathlib import Path

import httpx
from PIL import Image, UnidentifiedImageError

from qwen_image_tools.common.errors import ImageDownloadError
from qwen_image_tools.common.types import DownloadedImage, ImageInfo, OutputPaths, SearchCandidate
from qwen_image_tools.common.utils import utc_now_iso


def extension_for_image_format(image_format: str) -> str:
    normalized_format = image_format.lower()
    if normalized_format == "jpeg":
        return "jpg"
    if normalized_format in ("png", "webp", "gif", "bmp", "tiff"):
        return normalized_format
    raise ImageDownloadError(f"Unsupported image format after Pillow validation: {image_format}.")


def inspect_image_bytes(
    image_bytes: bytes,
    min_long_side: int,
    min_short_side: int,
) -> tuple[int, int, str]:
    try:
        with Image.open(io.BytesIO(image_bytes)) as image:
            image.load()
            width, height = image.size
            image_format = image.format
    except UnidentifiedImageError as error:
        raise ImageDownloadError(f"Downloaded bytes are not a supported image: {error}.") from error

    if image_format is None:
        raise ImageDownloadError("Pillow could not determine image format.")

    long_side = max(width, height)
    short_side = min(width, height)
    if long_side < min_long_side or short_side < min_short_side:
        raise ImageDownloadError(
            f"Image is below size threshold: width={width} height={height} "
            f"min_long_side={min_long_side} min_short_side={min_short_side}."
        )

    return width, height, image_format


def download_image_bytes(
    client: httpx.Client,
    image_url: str,
    max_image_bytes: int,
) -> tuple[bytes, str]:
    with client.stream("GET", image_url) as response:
        content_type = response.headers.get("content-type", "")
        if response.status_code != 200:
            raise ImageDownloadError(
                f"Image download failed: image_url={image_url} "
                f"status_code={response.status_code} content_type={content_type!r}."
            )

        content_length_header = response.headers.get("content-length")
        if content_length_header is not None:
            try:
                content_length = int(content_length_header)
            except ValueError as error:
                raise ImageDownloadError(
                    f"Invalid content-length header: image_url={image_url} "
                    f"content_length={content_length_header!r}."
                ) from error
            if content_length > max_image_bytes:
                raise ImageDownloadError(
                    f"Image exceeds max byte limit before download: image_url={image_url} "
                    f"content_length={content_length} max_image_bytes={max_image_bytes}."
                )

        chunks: list[bytes] = []
        total_bytes = 0
        for chunk in response.iter_bytes():
            if chunk == b"":
                continue
            total_bytes += len(chunk)
            if total_bytes > max_image_bytes:
                raise ImageDownloadError(
                    f"Image exceeds max byte limit during download: image_url={image_url} "
                    f"bytes={total_bytes} max_image_bytes={max_image_bytes}."
                )
            chunks.append(chunk)

    image_bytes = b"".join(chunks)
    if len(image_bytes) == 0:
        raise ImageDownloadError(f"Image response body is empty: image_url={image_url}.")
    return image_bytes, content_type


def save_downloaded_image(
    image_bytes: bytes,
    content_type: str,
    candidate: SearchCandidate,
    paths: OutputPaths,
    min_long_side: int,
    min_short_side: int,
) -> DownloadedImage:
    width, height, image_format = inspect_image_bytes(image_bytes, min_long_side, min_short_side)
    image_sha256 = hashlib.sha256(image_bytes).hexdigest()
    image_id = image_sha256[:16]
    extension = extension_for_image_format(image_format)
    image_dir = paths["images_dir"] / image_sha256[:2]
    image_dir.mkdir(parents=True, exist_ok=True)
    image_path = image_dir / f"{image_sha256}.{extension}"
    if not image_path.exists():
        image_path.write_bytes(image_bytes)

    relative_image_path = image_path.relative_to(paths["dataset_dir"]).as_posix()
    image_info: ImageInfo = {
        "sha256": image_sha256,
        "width": width,
        "height": height,
        "format": image_format,
        "bytes": len(image_bytes),
        "content_type": content_type,
        "downloaded_at": utc_now_iso(),
    }
    return {
        "id": image_id,
        "image_path": relative_image_path,
        "source": candidate["source"],
        "image": image_info,
    }


def download_and_save_image(
    client: httpx.Client,
    candidate: SearchCandidate,
    paths: OutputPaths,
    max_image_bytes: int,
    min_long_side: int,
    min_short_side: int,
) -> DownloadedImage:
    image_bytes, content_type = download_image_bytes(
        client,
        candidate["source"]["image_url"],
        max_image_bytes,
    )
    return save_downloaded_image(
        image_bytes,
        content_type,
        candidate,
        paths,
        min_long_side,
        min_short_side,
    )


def image_file_to_data_url(image_path: Path, max_side: int) -> str:
    with Image.open(image_path) as image:
        rgb_image = image.convert("RGB")
        rgb_image.thumbnail((max_side, max_side))
        output_buffer = io.BytesIO()
        rgb_image.save(output_buffer, format="JPEG", quality=90)
    encoded_image = base64.b64encode(output_buffer.getvalue()).decode("utf-8")
    return f"data:image/jpeg;base64,{encoded_image}"
