import json
from pathlib import Path

from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/api/v1/pipeline", tags=["Pipeline"])

PROJECT_ROOT = Path(__file__).resolve().parents[2]
STATUS_FILE = PROJECT_ROOT / "data" / "pipeline_status.json"


@router.get("/status")
def get_pipeline_status():
    if not STATUS_FILE.exists():
        raise HTTPException(
            status_code=404,
            detail="No pipeline execution recorded yet"
        )

    try:
        return json.loads(STATUS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise HTTPException(
            status_code=503,
            detail="Pipeline status temporarily unavailable"
        )