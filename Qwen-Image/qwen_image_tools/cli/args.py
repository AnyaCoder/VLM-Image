from __future__ import annotations

import argparse


def parse_positive_int(value: str) -> int:
    parsed_value = int(value)
    if parsed_value <= 0:
        raise argparse.ArgumentTypeError(f"Expected a positive integer, got {value}.")
    return parsed_value


def parse_non_negative_float(value: str) -> float:
    parsed_value = float(value)
    if parsed_value < 0:
        raise argparse.ArgumentTypeError(f"Expected a non-negative float, got {value}.")
    return parsed_value


def parse_positive_float(value: str) -> float:
    parsed_value = float(value)
    if parsed_value <= 0:
        raise argparse.ArgumentTypeError(f"Expected a positive float, got {value}.")
    return parsed_value
