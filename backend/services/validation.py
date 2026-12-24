from __future__ import annotations

import re

from backend.errors import UnprocessableError

ISO3_RE = re.compile(r"^[A-Z]{3}$")
MAX_COMPARISON_COUNTRIES = 5


def normalize_iso3(code: str, field: str = "country_code") -> str:
    value = code.strip().upper()
    if not ISO3_RE.match(value):
        raise UnprocessableError(f"{field} must be a 3-letter ISO-3 code, got '{code}'.")
    return value


def parse_country_codes(raw: str, max_codes: int = MAX_COMPARISON_COUNTRIES) -> list[str]:
    codes: list[str] = []
    for part in raw.split(","):
        if not part.strip():
            continue
        code = normalize_iso3(part, "country_codes")
        if code not in codes:
            codes.append(code)
    if not codes:
        raise UnprocessableError("country_codes must contain at least one ISO-3 code.")
    if len(codes) > max_codes:
        raise UnprocessableError(f"At most {max_codes} country codes are allowed, got {len(codes)}.")
    return codes


def validate_year_range(start_year: int | None, end_year: int | None) -> None:
    if start_year is not None and end_year is not None and start_year > end_year:
        raise UnprocessableError(f"start_year ({start_year}) must be <= end_year ({end_year}).")
