from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from backend import repository
from backend.db import DuckDBPool
from backend.dependencies import get_pool
from backend.errors import NotFoundError
from backend.schemas import ComparisonResponse, CountryListResponse
from backend.services.comparison import build_comparison
from backend.services.validation import MAX_COMPARISON_COUNTRIES, parse_country_codes, validate_year_range

router = APIRouter(prefix="/countries", tags=["countries"])


@router.get("", response_model=CountryListResponse, summary="List available countries")
def list_countries(
    region: str | None = Query(default=None, max_length=80, description="Filter by World Bank region name (case-insensitive)."),
    pool: DuckDBPool = Depends(get_pool),
) -> CountryListResponse:
    rows = repository.list_countries(pool, region)
    return CountryListResponse(count=len(rows), countries=rows)


@router.get("/comparison", response_model=ComparisonResponse, summary="Compare up to 5 countries over time")
def compare_countries(
    country_codes: str = Query(
        ..., min_length=3, max_length=64,
        description=f"Comma-separated ISO-3 codes, max {MAX_COMPARISON_COUNTRIES}. Example: USA,CHN,IND",
    ),
    start_year: int | None = Query(default=None, ge=1960, le=2100),
    end_year: int | None = Query(default=None, ge=1960, le=2100),
    pool: DuckDBPool = Depends(get_pool),
) -> ComparisonResponse:
    codes = parse_country_codes(country_codes)
    validate_year_range(start_year, end_year)

    found = repository.get_countries_by_codes(pool, codes)
    if not found:
        raise NotFoundError(f"None of the requested countries exist in the dataset: {', '.join(codes)}.")
    rows = repository.fetch_comparison_rows(pool, list(found), start_year, end_year)
    return ComparisonResponse(**build_comparison(codes, found, rows, start_year, end_year))
