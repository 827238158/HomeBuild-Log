from __future__ import annotations

from datetime import date
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import User, open_session
from app.api.domain import (
    _create_record_in_session,
    _current_project,
    _get_record,
    _now,
    _replace_associations,
    _replace_record_relations,
    _validate_record_refs,
    log_audit,
)
from app.core.constants import effective_record_status
from app.domain_models import (
    DEFAULT_PROJECT_ID,
    Record,
    ResearchConclusion,
    ResearchEntry,
)
from app.models import SourceEntry
from app.projections import serialize_records
from app.record_schemas import ResearchCreate, reject_conclusion_writes
from app.record_version import bump_record_version
from app.topic_service import replace_record_topics

router = APIRouter(prefix="/research", tags=["research"])
ResearchState = Literal["collecting", "comparing", "archived"]


class TopicInput(BaseModel):
    topic_ids: list[str] = Field(default_factory=list)
    space_ids: list[str] = Field(default_factory=list)
    material_ids: list[str] = Field(default_factory=list)
    participant_ids: list[str] = Field(default_factory=list)
    related_record_ids: list[str] = Field(default_factory=list)
    stage_id: str | None = None
    _reject_conclusion = model_validator(mode="before")(reject_conclusion_writes)

    title: str = Field(min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=10000)


class TopicUpdate(BaseModel):
    expected_version: int = Field(ge=1)
    topic_ids: list[str] | None = None
    space_ids: list[str] = Field(default_factory=list)
    material_ids: list[str] = Field(default_factory=list)
    participant_ids: list[str] = Field(default_factory=list)
    related_record_ids: list[str] = Field(default_factory=list)
    stage_id: str | None = None
    _reject_conclusion = model_validator(mode="before")(reject_conclusion_writes)

    title: str | None = Field(default=None, min_length=1, max_length=300)
    description: str | None = Field(default=None, max_length=10000)
    status: ResearchState | None = None


class EntryInput(BaseModel):
    research_date: date
    content: str = Field(min_length=1, max_length=20000)
    sources: list[str] = Field(default_factory=list, max_length=100)
    uncertainties: str | None = Field(default=None, max_length=10000)


def _required(value: str | None, label: str) -> str:
    if not value or not value.strip():
        raise HTTPException(status_code=422, detail=f"{label}不能为空。")
    return value.strip()


def _topic(db: Session, record_id: str) -> Record:
    item = _get_record(db, record_id)
    if item.record_type != "research" or item.archived_at is not None:
        raise HTTPException(status_code=404, detail="调研主题不存在。")
    return item


def _serialize_topics(db: Session, records: list[Record]) -> list[dict[str, Any]]:
    topics = serialize_records(db, records)
    if not topics:
        return []
    for record in records:
        item = topics[record.id]
        item["created_at"] = record.created_at
        item["updated_at"] = record.updated_at
        item["entries"] = []
        item["conclusion_history"] = []
    entries = db.scalars(select(ResearchEntry).where(
        ResearchEntry.record_id.in_(list(topics))
    ).order_by(ResearchEntry.research_date, ResearchEntry.created_at, ResearchEntry.id))
    for entry in entries:
        topics[entry.record_id]["entries"].append({
            "id": entry.id, "record_id": entry.record_id, "research_date": entry.research_date,
            "content": entry.content, "sources": entry.sources,
            "uncertainties": entry.uncertainties,
            "created_at": entry.created_at,
        })
    history = db.scalars(select(ResearchConclusion).where(
        ResearchConclusion.record_id.in_(list(topics))
    ).order_by(ResearchConclusion.created_at, ResearchConclusion.id))
    for row in history:
        topics[row.record_id]["conclusion_history"].append({
            "id": row.id, "record_id": row.record_id, "conclusion": row.conclusion,
            "reason": row.reason, "entry_id": row.entry_id, "created_at": row.created_at,
        })
    return list(topics.values())


def _serialize(db: Session, item: Record) -> dict[str, Any]:
    return _serialize_topics(db, [item])[0]


@router.get("")
def list_topics(
    request: Request, user: User,
    state: Literal["all", "collecting", "comparing", "archived"] = "all",
) -> dict[str, Any]:
    db = open_session(request)
    try:
        records = db.scalars(select(Record).where(
            Record.project_id == DEFAULT_PROJECT_ID, Record.record_type == "research",
            Record.archived_at.is_(None),
        ).order_by(Record.updated_at.desc(), Record.id)).all()
        summary = {"total": len(records), **{
            key: sum(effective_record_status(row.record_type, row.status) == key for row in records)
            for key in ("collecting", "comparing", "archived")
        }}
        items = _serialize_topics(db, [
            row for row in records
            if state == "all" or effective_record_status(row.record_type, row.status) == state
        ])
        return {"items": items, "summary": summary}
    finally:
        db.close()


@router.post("", status_code=201)
def create_topic(request: Request, body: TopicInput, user: User) -> dict[str, Any]:
    db = open_session(request)
    try:
        _current_project(db)
        title = _required(body.title, "调研问题")
        # 随手记录同时保留原始来源，继续遵守正式记录的事实追溯约束。
        source = SourceEntry(project_id=DEFAULT_PROJECT_ID, input_type="text",
                             original_text=title + ("\n" + body.description
                                                    if body.description else ""))
        db.add(source)
        db.flush()
        log_audit(db, "create", "source_entries", source.id,
                  after={"input_type": "text", "original_text": source.original_text})
        record = _create_record_in_session(db, ResearchCreate(
            record_type="research", title=title, question=title, status="collecting",
            description=body.description, source_refs=[{"source_id": source.id}],
            topic_ids=body.topic_ids,
            space_ids=body.space_ids, material_ids=body.material_ids,
            participant_ids=body.participant_ids, related_record_ids=body.related_record_ids,
            stage_id=body.stage_id,
        ))
        result = _serialize(db, record)
        db.commit()
        return result
    finally:
        db.close()


@router.get("/{record_id}")
def get_topic(record_id: str, request: Request, user: User) -> dict[str, Any]:
    db = open_session(request)
    try:
        return _serialize(db, _topic(db, record_id))
    finally:
        db.close()


@router.patch("/{record_id}")
def update_topic(
    record_id: str, request: Request, body: TopicUpdate, user: User,
) -> dict[str, Any]:
    db = open_session(request)
    try:
        item = _topic(db, record_id)
        before = serialize_records(db, [item])[item.id]
        payload = body.model_dump(exclude_unset=True)
        bump_record_version(db, item, payload.pop("expected_version"))
        if "title" in payload:
            payload["title"] = _required(payload["title"], "调研问题")
        if "status" in payload and payload["status"] is None:
            raise HTTPException(status_code=422, detail="调研状态不能为空。")
        # 专项编辑复用正式记录校验与关联写入，全部变更和审计共用当前事务。
        _validate_record_refs(db, {**before, **payload})
        for key in {"title", "description", "status", "stage_id"} & payload.keys():
            setattr(item, key, payload[key])
        _replace_associations(db, item.id, payload)
        _replace_record_relations(db, item.id, payload)
        if "topic_ids" in payload:
            replace_record_topics(db, item, payload["topic_ids"])
        item.updated_at = _now()
        db.flush()
        result = _serialize(db, item)
        log_audit(db, "update", "records", item.id, before=before, after=result)
        db.commit()
        return result
    finally:
        db.close()


@router.post("/{record_id}/entries", status_code=201)
def append_entry(
    record_id: str, request: Request, body: EntryInput, user: User,
) -> dict[str, Any]:
    db = open_session(request)
    try:
        item = _topic(db, record_id)
        if item.status == "archived":
            raise HTTPException(status_code=409, detail={
                "code": "research_archived", "message": "请先恢复调研。",
            })
        entry = ResearchEntry(
            record_id=item.id, research_date=body.research_date,
            content=_required(body.content, "调研内容"),
            sources=[_required(value, "来源") for value in body.sources],
            uncertainties=body.uncertainties,
        )
        # 以读取版本原子写入，防止检查后被其他请求归档仍追加成功。
        bump_record_version(db, item, item.version)
        db.add(entry)
        item.updated_at = _now()
        db.flush()
        log_audit(db, "create", "research_entries", entry.id, after=body.model_dump())
        result = _serialize(db, item)
        db.commit()
        return result
    finally:
        db.close()


@router.post("/{record_id}/conclusions")
def revise_conclusion(record_id: str, user: User) -> None:
    raise HTTPException(status_code=410, detail="结论功能已停用，请将内容追加为调研。")
