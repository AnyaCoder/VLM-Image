import json
from typing import cast

from openai import OpenAI

from qwen_image_tools.common.constants import API_IMAGE_MAX_SIDE, PAGE_TEXT_MAX_CHARS
from qwen_image_tools.common.errors import LabelResponseError
from qwen_image_tools.common.types import (
    DoubaoInfo,
    DownloadedImage,
    JsonObject,
    OutputPaths,
    PageContext,
    PromptResult,
    SourceInfo,
)
from qwen_image_tools.common.utils import clean_text, make_json_safe, utc_now_iso, write_json
from qwen_image_tools.crawler.image import image_file_to_data_url


def page_context_to_prompt_text(page_context: PageContext) -> str:
    context_payload: JsonObject = {
        "search_title": page_context["search_title"],
        "page_title": page_context["page_title"],
        "meta_description": page_context["meta_description"],
        "image_alt": page_context["image_alt"],
        "image_title": page_context["image_title"],
        "figcaption": page_context["figcaption"],
        "nearby_text": page_context["nearby_text"],
    }
    serialized_context = json.dumps(context_payload, ensure_ascii=False, sort_keys=True)
    return clean_text(serialized_context, PAGE_TEXT_MAX_CHARS)


def build_label_instruction(topic: str, source: SourceInfo, page_context: PageContext) -> str:
    context_text = page_context_to_prompt_text(page_context)
    return (
        "You are creating LoRA training captions for an image generation dataset.\n"
        "Use the image as the primary source of truth. Use the page context only as weak reference; "
        "ignore page context when it conflicts with visible content.\n"
        "Return only one strict JSON object with exactly two string keys: \"zh\" and \"en\". "
        "Do not return Markdown, explanations, code fences, citations, or extra keys.\n"
        "Caption policy:\n"
        "1. Focus on the core learnable visual features: subject, confirmed model or variant, pose/action, "
        "viewpoint/composition, key visible structures, paint scheme, markings, and main background.\n"
        "2. Do not force a fixed model prefix. Infer the specific model or variant from the image and prompt; "
        "if it is uncertain, use a more general subject name.\n"
        "3. Keep wording consistent: subject, pose/action, viewpoint/composition, key structures/markings, background.\n"
        "4. Remove noisy quality/style words such as HD, ultra HD, 4K, cinematic, masterpiece, professional photo, "
        "sharp details, realistic, highly detailed, dramatic lighting, and similar non-subject terms.\n"
        "5. Remove repeated modifiers, subjective praise, marketing wording, and vague words that do not help LoRA learn the subject.\n"
        "6. Do not invent facts that are not visible or strongly supported by the source context.\n"
        "7. The Chinese caption should be natural, compact, and usually 60-120 Chinese characters. "
        "The English caption should preserve the same cleaned visual facts.\n"
        f"Dataset topic: {topic}\n"
        f"Source title: {source['title']}\n"
        f"Page context: {context_text}"
    )


def response_to_json_object(response: object) -> JsonObject:
    safe_response = make_json_safe(response)
    if isinstance(safe_response, dict):
        return safe_response
    return {"response": safe_response}


def extract_response_text(response: object, response_payload: JsonObject) -> str:
    output_text = getattr(response, "output_text", None)
    if isinstance(output_text, str) and output_text.strip() != "":
        return output_text.strip()

    output_value = response_payload.get("output")
    if isinstance(output_value, list):
        text_parts: list[str] = []
        for output_item in output_value:
            if not isinstance(output_item, dict):
                continue
            content_value = output_item.get("content")
            if not isinstance(content_value, list):
                continue
            for content_item in content_value:
                if not isinstance(content_item, dict):
                    continue
                text_value = content_item.get("text")
                if isinstance(text_value, str):
                    text_parts.append(text_value)
        response_text = "\n".join(text_parts).strip()
        if response_text != "":
            return response_text

    raise LabelResponseError(
        f"Doubao response did not contain output text. keys={list(response_payload.keys())}."
    )


def parse_prompt_result(response_text: str) -> PromptResult:
    stripped_text = response_text.strip()
    if stripped_text.startswith("```") or stripped_text.endswith("```"):
        raise LabelResponseError(f"Doubao returned Markdown instead of strict JSON: {stripped_text!r}.")

    try:
        parsed_value = json.loads(stripped_text)
    except json.JSONDecodeError as error:
        raise LabelResponseError(
            f"Doubao returned invalid JSON: error={error} response_text={stripped_text!r}."
        ) from error

    if not isinstance(parsed_value, dict):
        raise LabelResponseError(f"Doubao JSON is not an object: {parsed_value!r}.")

    parsed_keys = set(parsed_value.keys())
    expected_keys = {"zh", "en"}
    if parsed_keys != expected_keys:
        raise LabelResponseError(
            f"Doubao JSON keys must be exactly {expected_keys}, got {parsed_keys}."
        )

    zh_value = parsed_value["zh"]
    en_value = parsed_value["en"]
    if not isinstance(zh_value, str) or not isinstance(en_value, str):
        raise LabelResponseError(f"Doubao prompt values must be strings: {parsed_value!r}.")

    zh_prompt = clean_text(zh_value, PAGE_TEXT_MAX_CHARS)
    en_prompt = clean_text(en_value, PAGE_TEXT_MAX_CHARS)
    if zh_prompt == "" or en_prompt == "":
        raise LabelResponseError(f"Doubao prompt values must not be empty: {parsed_value!r}.")

    return {"zh": zh_prompt, "en": en_prompt}


def label_image_with_doubao(
    client: OpenAI,
    model: str,
    topic: str,
    downloaded_image: DownloadedImage,
    page_context: PageContext,
    paths: OutputPaths,
) -> tuple[PromptResult, DoubaoInfo]:
    image_path = paths["dataset_dir"] / downloaded_image["image_path"]
    data_url = image_file_to_data_url(image_path, API_IMAGE_MAX_SIDE)
    instruction = build_label_instruction(topic, downloaded_image["source"], page_context)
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
                        "text": instruction,
                    },
                ],
            }
        ],
    )
    response_payload = response_to_json_object(response)
    raw_response_path = paths["raw_responses_dir"] / f"{downloaded_image['id']}.json"
    write_json(raw_response_path, response_payload)
    response_text = extract_response_text(response, response_payload)
    prompt_result = parse_prompt_result(response_text)
    doubao_info: DoubaoInfo = {
        "model": model,
        "labeled_at": utc_now_iso(),
        "raw_response_path": raw_response_path.relative_to(paths["dataset_dir"]).as_posix(),
    }
    return prompt_result, doubao_info
