from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.domain_models import DEFAULT_PROJECT_ID, Pitfall, PitfallResolution
from app.topic_service import get_pitfall_topic_ids


def resolution_json(item: PitfallResolution) -> dict[str, Any]:
    return {
        "id": item.id,
        "pitfall_id": item.pitfall_id,
        "resolved_date": item.resolved_date,
        "content": item.content,
        "created_at": item.created_at,
        "updated_at": item.updated_at,
    }


def pitfall_json(item: Pitfall, db: Session | None = None) -> dict[str, Any]:
    resolutions = sorted(item.resolutions, key=lambda row: (row.resolved_date, row.created_at))
    return {
        "id": item.id,
        "occurred_date": item.occurred_date,
        "description": item.description,
        "status": "resolved" if resolutions else "unresolved",
        "resolutions": [resolution_json(row) for row in resolutions],
        "created_at": item.created_at,
        "updated_at": item.updated_at,
        "topic_ids": get_pitfall_topic_ids(db, item.id) if db is not None else [],
    }


def get_pitfall(db: Session, pitfall_id: str) -> Pitfall:
    item = db.execute(
        select(Pitfall)
        .options(selectinload(Pitfall.resolutions))
        .where(Pitfall.id == pitfall_id, Pitfall.project_id == DEFAULT_PROJECT_ID)
    ).scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=404, detail="踩坑记录不存在。")
    return item
