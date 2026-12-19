"""Barcode normalization and check-digit validation at the API boundary."""

from __future__ import annotations

import re


class BarcodeValidationError(ValueError):
    pass


def normalize_barcode(value: str) -> str:
    candidate = value.strip().replace(" ", "").replace("-", "")
    if not candidate or len(candidate) > 64:
        raise BarcodeValidationError("Enter a supported barcode or catalogue identifier.")
    if candidate.isdigit():
        valid_check_digit = (
            _has_valid_mod10_check_digit(candidate)
            if len(candidate) in (12, 13)
            else _has_valid_mod10_check_digit(candidate) or _has_valid_upce_check_digit(candidate)
            if len(candidate) == 8 else True
        )
        if not valid_check_digit:
            raise BarcodeValidationError("The barcode check digit is invalid.")
        return candidate
    if not re.fullmatch(r"[A-Za-z0-9._:/]+", candidate):
        raise BarcodeValidationError("The identifier contains unsupported characters.")
    return candidate


def _has_valid_mod10_check_digit(value: str) -> bool:
    total = sum(int(digit) * (3 if index % 2 == 0 else 1) for index, digit in enumerate(reversed(value[:-1])))
    return (10 - total % 10) % 10 == int(value[-1])


def _has_valid_upce_check_digit(value: str) -> bool:
    """Validate an 8-digit UPC-E by expanding it to its UPC-A check sequence."""
    if len(value) != 8 or value[0] not in "01":
        return False
    number_system, d1, d2, d3, d4, d5, d6, check = value
    if d6 in "012":
        upca_without_check = f"{number_system}{d1}{d2}{d6}0000{d3}{d4}{d5}"
    elif d6 == "3":
        upca_without_check = f"{number_system}{d1}{d2}{d3}00000{d4}{d5}"
    elif d6 == "4":
        upca_without_check = f"{number_system}{d1}{d2}{d3}{d4}00000{d5}"
    else:
        upca_without_check = f"{number_system}{d1}{d2}{d3}{d4}{d5}0000{d6}"
    return _has_valid_mod10_check_digit(f"{upca_without_check}{check}")
