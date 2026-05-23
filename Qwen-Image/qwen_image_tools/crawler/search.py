import json
from collections.abc import Mapping
from typing import cast

import httpx
from ddgs import DDGS

from qwen_image_tools.common.constants import (
    BAIDU_IMAGE_SEARCH_URL,
    CONTEXT_FIELD_MAX_CHARS,
    ERROR_RESPONSE_MAX_CHARS,
)
from qwen_image_tools.common.errors import SearchResultError
from qwen_image_tools.common.types import JsonObject, SearchCandidate, SourceInfo
from qwen_image_tools.common.utils import (
    clean_text,
    first_non_empty_text,
    get_domain,
    looks_like_http_url,
    make_json_safe,
    utc_now_iso,
)


def baidu_decode_url(encoded_url: str) -> str:
    decode_table = {
        "w": "a",
        "k": "b",
        "v": "c",
        "1": "d",
        "j": "e",
        "u": "f",
        "2": "g",
        "i": "h",
        "t": "i",
        "3": "j",
        "h": "k",
        "s": "l",
        "4": "m",
        "g": "n",
        "5": "o",
        "r": "p",
        "q": "q",
        "6": "r",
        "f": "s",
        "p": "t",
        "7": "u",
        "e": "v",
        "o": "w",
        "8": "1",
        "d": "2",
        "n": "3",
        "9": "4",
        "c": "5",
        "m": "6",
        "0": "7",
        "b": "8",
        "l": "9",
        "a": "0",
    }
    replacements = {
        "_z2C$q": ":",
        "_z&e3B": ".",
        "AzdH3F": "/",
    }
    decoded_url = encoded_url
    for old_value, new_value in replacements.items():
        decoded_url = decoded_url.replace(old_value, new_value)

    decoded_chars: list[str] = []
    for char in decoded_url:
        decoded_chars.append(decode_table.get(char, char))
    return "".join(decoded_chars)


def decode_baidu_url(raw_url: str) -> str:
    if looks_like_http_url(raw_url):
        return raw_url
    try:
        decoded_url = baidu_decode_url(raw_url)
    except Exception as error:
        raise SearchResultError(f"Failed to decode Baidu URL: raw_url={raw_url!r}.") from error
    if looks_like_http_url(decoded_url):
        return decoded_url
    return ""


def normalize_ddgs_search_result(raw_result: Mapping[str, object], query: str) -> SearchCandidate:
    image_url = first_non_empty_text(
        [
            raw_result.get("image"),
            raw_result.get("image_url"),
            raw_result.get("content"),
            raw_result.get("thumbnail"),
        ]
    )
    if image_url == "" or not looks_like_http_url(image_url):
        raise SearchResultError(
            f"Search result has no valid image URL: query={query!r} raw={raw_result!r}."
        )

    page_url_candidates = [
        raw_result.get("url"),
        raw_result.get("page_url"),
        raw_result.get("source"),
    ]
    page_url = ""
    for page_url_candidate in page_url_candidates:
        if isinstance(page_url_candidate, str) and looks_like_http_url(page_url_candidate):
            page_url = page_url_candidate.strip()
            break

    title = clean_text(first_non_empty_text([raw_result.get("title")]), CONTEXT_FIELD_MAX_CHARS)
    source: SourceInfo = {
        "image_url": image_url,
        "page_url": page_url,
        "domain": get_domain(page_url, image_url),
        "title": title,
        "query": query,
        "search_backend": "ddgs",
    }
    return {
        "source": source,
        "raw": cast(JsonObject, make_json_safe(dict(raw_result))),
        "searched_at": utc_now_iso(),
    }


def normalize_baidu_search_result(raw_result: Mapping[str, object], query: str) -> SearchCandidate:
    image_url = first_non_empty_text(
        [
            raw_result.get("middleURL"),
            raw_result.get("hoverURL"),
            raw_result.get("thumbURL"),
            raw_result.get("objURL"),
        ]
    )
    if not looks_like_http_url(image_url):
        image_url = decode_baidu_url(image_url)
    if image_url == "" or not looks_like_http_url(image_url):
        raise SearchResultError(
            f"Baidu result has no valid image URL: query={query!r} raw={raw_result!r}."
        )

    page_url = ""
    for page_url_value in [
        raw_result.get("fromJumpUrl"),
        raw_result.get("fromURL"),
    ]:
        if isinstance(page_url_value, str) and page_url_value.strip() != "":
            decoded_page_url = decode_baidu_url(page_url_value.strip())
            if looks_like_http_url(decoded_page_url):
                page_url = decoded_page_url
                break

    title = clean_text(
        first_non_empty_text(
            [
                raw_result.get("fromPageTitleEnc"),
                raw_result.get("fromPageTitle"),
                raw_result.get("bdFromPageTitlePrefix"),
                raw_result.get("title"),
            ]
        ),
        CONTEXT_FIELD_MAX_CHARS,
    )
    domain = get_domain(page_url, image_url)
    if domain == "":
        domain = first_non_empty_text([raw_result.get("fromURLHost")])
    source: SourceInfo = {
        "image_url": image_url,
        "page_url": page_url,
        "domain": domain,
        "title": title,
        "query": query,
        "search_backend": "baidu",
    }
    return {
        "source": source,
        "raw": cast(JsonObject, make_json_safe(dict(raw_result))),
        "searched_at": utc_now_iso(),
    }


def search_ddgs_candidates_for_query(
    query: str,
    region: str,
    max_results: int,
    timeout_seconds: float,
) -> list[SearchCandidate]:
    search_client = DDGS(timeout=int(timeout_seconds))
    raw_results = search_client.images(
        query,
        region=region,
        safesearch="moderate",
        max_results=max_results,
    )
    candidates: list[SearchCandidate] = []
    for raw_result in raw_results:
        if not isinstance(raw_result, Mapping):
            raise SearchResultError(
                f"Search result is not a mapping: query={query!r} raw={raw_result!r}."
            )
        candidates.append(normalize_ddgs_search_result(raw_result, query))

    close_method = getattr(search_client, "close", None)
    if callable(close_method):
        close_method()

    return candidates


def build_baidu_search_params(query: str, offset: int, page_size: int) -> dict[str, str]:
    return {
        "tn": "resultjson_com",
        "ipn": "rj",
        "ct": "201326592",
        "fp": "result",
        "queryWord": query,
        "cl": "2",
        "lm": "-1",
        "ie": "utf-8",
        "oe": "utf-8",
        "word": query,
        "pn": str(offset),
        "rn": str(page_size),
    }


def search_baidu_candidates_for_query(
    client: httpx.Client,
    query: str,
    max_results: int,
) -> list[SearchCandidate]:
    candidates: list[SearchCandidate] = []
    page_size = min(max_results, 60)
    offset = 0
    while len(candidates) < max_results:
        params = build_baidu_search_params(query, offset, page_size)
        response = client.get(BAIDU_IMAGE_SEARCH_URL, params=params)
        response_body = response.text[:ERROR_RESPONSE_MAX_CHARS]
        if response.status_code != 200:
            raise SearchResultError(
                f"Baidu image search failed: query={query!r} status_code={response.status_code} "
                f"response_body={response_body!r}."
            )

        try:
            payload = response.json()
        except json.JSONDecodeError as error:
            raise SearchResultError(
                f"Baidu image search returned invalid JSON: query={query!r} "
                f"response_body={response_body!r}."
            ) from error
        if not isinstance(payload, dict):
            raise SearchResultError(f"Baidu image search payload is not an object: query={query!r}.")

        data_value = payload.get("data")
        if not isinstance(data_value, list):
            raise SearchResultError(f"Baidu image search payload has no data list: query={query!r}.")
        if len(data_value) == 0:
            break

        for raw_result in data_value:
            if not isinstance(raw_result, Mapping):
                continue
            if len(raw_result) == 0:
                continue
            try:
                candidates.append(normalize_baidu_search_result(raw_result, query))
            except SearchResultError:
                continue
            if len(candidates) >= max_results:
                break

        offset += page_size
        if offset > max_results + page_size:
            break

    return candidates


def search_candidates_for_query(
    backend: str,
    client: httpx.Client,
    query: str,
    region: str,
    max_results: int,
    timeout_seconds: float,
) -> list[SearchCandidate]:
    if backend == "baidu":
        return search_baidu_candidates_for_query(client, query, max_results)
    if backend == "ddgs":
        return search_ddgs_candidates_for_query(query, region, max_results, timeout_seconds)
    raise ValueError(f"Unsupported search backend: {backend}.")
