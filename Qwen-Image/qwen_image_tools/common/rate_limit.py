import logging
import time
from urllib.parse import urlparse

from qwen_image_tools.common.types import RateLimitState


def create_rate_limit_state() -> RateLimitState:
    return {"last_request_at_by_key": {}}


def wait_for_rate_limit(
    rate_limit_state: RateLimitState,
    key: str,
    min_interval_seconds: float,
) -> RateLimitState:
    next_last_request_at_by_key = dict(rate_limit_state["last_request_at_by_key"])
    last_request_at = next_last_request_at_by_key.get(key)
    now = time.monotonic()
    if last_request_at is not None:
        elapsed_seconds = now - last_request_at
        sleep_seconds = min_interval_seconds - elapsed_seconds
        if sleep_seconds > 0:
            logging.info(
                "rate_limit_sleep",
                extra={"rate_limit_key": key, "sleep_seconds": sleep_seconds},
            )
            time.sleep(sleep_seconds)

    next_last_request_at_by_key[key] = time.monotonic()
    return {"last_request_at_by_key": next_last_request_at_by_key}


def wait_for_url_rate_limit(
    rate_limit_state: RateLimitState,
    stage: str,
    url: str,
    min_interval_seconds: float,
) -> RateLimitState:
    next_rate_limit_state = wait_for_rate_limit(
        rate_limit_state,
        "global",
        min_interval_seconds,
    )
    next_rate_limit_state = wait_for_rate_limit(
        next_rate_limit_state,
        f"stage:{stage}",
        min_interval_seconds,
    )

    domain = urlparse(url).netloc
    if domain == "":
        return next_rate_limit_state
    return wait_for_rate_limit(
        next_rate_limit_state,
        f"domain:{domain}",
        min_interval_seconds,
    )


def wait_for_named_rate_limit(
    rate_limit_state: RateLimitState,
    stage: str,
    name: str,
    min_interval_seconds: float,
) -> RateLimitState:
    next_rate_limit_state = wait_for_rate_limit(
        rate_limit_state,
        "global",
        min_interval_seconds,
    )
    next_rate_limit_state = wait_for_rate_limit(
        next_rate_limit_state,
        f"stage:{stage}",
        min_interval_seconds,
    )
    return wait_for_rate_limit(
        next_rate_limit_state,
        f"{stage}:{name}",
        min_interval_seconds,
    )
