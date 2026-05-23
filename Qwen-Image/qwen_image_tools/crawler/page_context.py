from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup
from bs4.element import Tag

from qwen_image_tools.common.constants import (
    CONTEXT_FIELD_MAX_CHARS,
    ERROR_RESPONSE_MAX_CHARS,
    NEARBY_TEXT_MAX_CHARS,
    PAGE_TEXT_MAX_CHARS,
)
from qwen_image_tools.common.errors import PageContextError
from qwen_image_tools.common.types import PageContext, SearchCandidate
from qwen_image_tools.common.utils import clean_text, first_non_empty_text, utc_now_iso


def get_meta_content(soup: BeautifulSoup, selector: str) -> str:
    element = soup.select_one(selector)
    if not isinstance(element, Tag):
        return ""
    content = element.get("content")
    if isinstance(content, str):
        return clean_text(content, CONTEXT_FIELD_MAX_CHARS)
    return ""


def get_tag_text(tag: Tag, max_chars: int) -> str:
    return clean_text(tag.get_text(" ", strip=True), max_chars)


def get_tag_attribute(tag: Tag, attribute_name: str) -> str:
    value = tag.get(attribute_name)
    if isinstance(value, str):
        return clean_text(value, CONTEXT_FIELD_MAX_CHARS)
    return ""


def normalize_url_for_match(raw_url: str, page_url: str) -> str:
    joined_url = urljoin(page_url, raw_url)
    parsed_url = urlparse(joined_url)
    normalized_url = parsed_url._replace(fragment="").geturl()
    return normalized_url.rstrip("/")


def get_srcset_urls(srcset_value: str) -> list[str]:
    urls: list[str] = []
    for srcset_item in srcset_value.split(","):
        srcset_parts = srcset_item.strip().split()
        if len(srcset_parts) == 0:
            continue
        urls.append(srcset_parts[0])
    return urls


def image_tag_url_candidates(tag: Tag, page_url: str) -> list[str]:
    attribute_names = ["src", "data-src", "data-original", "data-lazy-src", "data-image"]
    urls: list[str] = []
    for attribute_name in attribute_names:
        attribute_value = tag.get(attribute_name)
        if isinstance(attribute_value, str) and attribute_value.strip() != "":
            urls.append(normalize_url_for_match(attribute_value, page_url))

    srcset_value = tag.get("srcset")
    if isinstance(srcset_value, str):
        for srcset_url in get_srcset_urls(srcset_value):
            urls.append(normalize_url_for_match(srcset_url, page_url))

    return urls


def image_urls_match(candidate_url: str, target_url: str, page_url: str) -> bool:
    normalized_candidate_url = normalize_url_for_match(candidate_url, page_url)
    normalized_target_url = normalize_url_for_match(target_url, page_url)
    if normalized_candidate_url == normalized_target_url:
        return True

    candidate_path = urlparse(normalized_candidate_url).path
    target_path = urlparse(normalized_target_url).path
    candidate_name = candidate_path.split("/")[-1]
    target_name = target_path.split("/")[-1]
    if candidate_name == "" or target_name == "":
        return False
    if len(candidate_name) < 8 or len(target_name) < 8:
        return False
    return candidate_name == target_name


def find_matching_image_tag(
    soup: BeautifulSoup,
    image_url: str,
    page_url: str,
) -> Tag | None:
    image_tags = soup.find_all("img")
    for image_tag in image_tags:
        if not isinstance(image_tag, Tag):
            continue
        for candidate_url in image_tag_url_candidates(image_tag, page_url):
            if image_urls_match(candidate_url, image_url, page_url):
                return image_tag
    return None


def dedupe_texts(texts: list[str]) -> list[str]:
    seen_texts: set[str] = set()
    unique_texts: list[str] = []
    for text in texts:
        cleaned_text = clean_text(text, CONTEXT_FIELD_MAX_CHARS)
        if cleaned_text == "":
            continue
        normalized_text = cleaned_text.casefold()
        if normalized_text in seen_texts:
            continue
        seen_texts.add(normalized_text)
        unique_texts.append(cleaned_text)
    return unique_texts


def collect_sibling_texts(tag: Tag) -> list[str]:
    texts: list[str] = []
    previous_sibling = tag.find_previous_sibling()
    next_sibling = tag.find_next_sibling()
    sibling_tags = [previous_sibling, next_sibling]
    for sibling_tag in sibling_tags:
        if isinstance(sibling_tag, Tag):
            texts.append(get_tag_text(sibling_tag, CONTEXT_FIELD_MAX_CHARS))
    return texts


def collect_parent_texts(tag: Tag) -> list[str]:
    text_tags = ["h1", "h2", "h3", "h4", "p", "li", "figcaption"]
    texts: list[str] = []
    current_tag: Tag = tag
    for _ in range(4):
        parent = current_tag.parent
        if not isinstance(parent, Tag):
            break
        if parent.name in ("body", "html"):
            break
        for text_tag in parent.find_all(text_tags, recursive=True):
            if not isinstance(text_tag, Tag):
                continue
            texts.append(get_tag_text(text_tag, CONTEXT_FIELD_MAX_CHARS))
            if len(texts) >= 12:
                return texts
        current_tag = parent
    return texts


def collect_nearby_text(image_tag: Tag) -> str:
    nearby_texts = dedupe_texts(collect_sibling_texts(image_tag) + collect_parent_texts(image_tag))
    nearby_text = " ".join(nearby_texts)
    return clean_text(nearby_text, NEARBY_TEXT_MAX_CHARS)


def extract_figcaption(image_tag: Tag) -> str:
    figure_tag = image_tag.find_parent("figure")
    if not isinstance(figure_tag, Tag):
        return ""
    figcaption_tag = figure_tag.find("figcaption")
    if not isinstance(figcaption_tag, Tag):
        return ""
    return get_tag_text(figcaption_tag, CONTEXT_FIELD_MAX_CHARS)


def remove_unhelpful_tags(soup: BeautifulSoup) -> None:
    unhelpful_tags = soup.find_all(["script", "style", "noscript", "svg"])
    for unhelpful_tag in unhelpful_tags:
        if isinstance(unhelpful_tag, Tag):
            unhelpful_tag.decompose()


def build_minimal_page_context(candidate: SearchCandidate, status: str) -> PageContext:
    source = candidate["source"]
    return {
        "page_url": source["page_url"],
        "status": status,
        "search_title": source["title"],
        "page_title": "",
        "meta_description": "",
        "image_alt": "",
        "image_title": "",
        "figcaption": "",
        "nearby_text": "",
        "extracted_at": utc_now_iso(),
    }


def parse_page_context(html: str, candidate: SearchCandidate) -> PageContext:
    source = candidate["source"]
    soup = BeautifulSoup(html[:PAGE_TEXT_MAX_CHARS * 100], "html.parser")
    remove_unhelpful_tags(soup)

    title_tag = soup.find("title")
    page_title = get_tag_text(title_tag, CONTEXT_FIELD_MAX_CHARS) if isinstance(title_tag, Tag) else ""
    meta_description = first_non_empty_text(
        [
            get_meta_content(soup, 'meta[name="description"]'),
            get_meta_content(soup, 'meta[property="og:description"]'),
            get_meta_content(soup, 'meta[name="twitter:description"]'),
        ]
    )

    matching_image_tag = find_matching_image_tag(soup, source["image_url"], source["page_url"])
    if matching_image_tag is None:
        return {
            "page_url": source["page_url"],
            "status": "page_parsed_without_matching_image",
            "search_title": source["title"],
            "page_title": page_title,
            "meta_description": meta_description,
            "image_alt": "",
            "image_title": "",
            "figcaption": "",
            "nearby_text": "",
            "extracted_at": utc_now_iso(),
        }

    return {
        "page_url": source["page_url"],
        "status": "matched_image_context",
        "search_title": source["title"],
        "page_title": page_title,
        "meta_description": meta_description,
        "image_alt": get_tag_attribute(matching_image_tag, "alt"),
        "image_title": get_tag_attribute(matching_image_tag, "title"),
        "figcaption": extract_figcaption(matching_image_tag),
        "nearby_text": collect_nearby_text(matching_image_tag),
        "extracted_at": utc_now_iso(),
    }


def fetch_page_context(client: httpx.Client, candidate: SearchCandidate) -> PageContext:
    source = candidate["source"]
    page_url = source["page_url"]
    if page_url == "":
        return build_minimal_page_context(candidate, "missing_page_url")

    response = client.get(page_url)
    content_type = response.headers.get("content-type", "")
    response_body = response.text[:ERROR_RESPONSE_MAX_CHARS]
    if response.status_code != 200:
        raise PageContextError(
            f"Page context request failed: page_url={page_url} "
            f"status_code={response.status_code} response_body={response_body!r}."
        )
    if content_type != "" and "html" not in content_type and "text/" not in content_type:
        raise PageContextError(
            f"Page context response is not HTML/text: page_url={page_url} "
            f"status_code={response.status_code} content_type={content_type!r}."
        )

    return parse_page_context(response.text, candidate)
