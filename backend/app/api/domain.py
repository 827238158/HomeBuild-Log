from __future__ import annotations

import copy
import hashlib
import json
from collections import Counter
from datetime import UTC, date, datetime
from typing import Annotated, Any, Literal
from unicodedata import normalize
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field, TypeAdapter, ValidationError
from sqlalchemy import delete, func, insert, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.audit import log_audit as _write_audit
from app.auth import CurrentUser, require_user
from app.candidate_fields import candidate_validation_message, normalize_measurement_role
from app.core.constants import DETAIL_MODELS, DETAIL_RENAMES_TO_DB, effective_record_status
from app.db import create_session_factory
from app.domain_models import (
    DEFAULT_PROJECT_ID,
    DEFAULT_ROOT_SPACE_ID,
    CandidateBundle,
    LedgerDetail,
    Material,
    MeasurementValue,
    Participant,
    Project,
    ProjectStage,
    Record,
    RecordRelation,
    Space,
    Vendor,
    record_attachments,
    record_materials,
    record_participants,
    record_sources,
    record_spaces,
)
from app.ledger_refunds import payment_refund_totals, refund_projection
from app.ledger_rules import LEDGER_DIRECTION_BY_KIND, valid_statuses_for_ledger_kind
from app.local_suggestions import suggest_from_text
from app.models import Attachment, AuditEntry, SourceEntry
from app.projections import serialize_records
from app.record_schemas import DirectRecordCreate, RecordCreate, RecordUpdate
from app.record_version import bump_record_version
from app.topic_models import RecordTopic, Topic
from app.topic_service import get_record_topic_ids, log_issue_status, replace_record_topics

router = APIRouter(tags=["domain"])
User = Annotated[CurrentUser, Depends(require_user)]
RECORD_CREATE_ADAPTER = TypeAdapter(RecordCreate)

COMMON_FIELDS = {
    "title",
    "description",
    "occurred_date",
    "original_time_text",
    "timezone",
    "stage_id",
    "status",
}
ASSOCIATION_FIELDS = {
    "topic_ids",
    "source_refs",
    "space_ids",
    "material_ids",
    "participant_ids",
    "attachment_ids",
    "related_record_ids",
}


def _db(request: Request) -> Session:
    return create_session_factory(request.app.state.engine)()


def _now() -> datetime:
    return datetime.now(tz=UTC)


def _today() -> date:
    return _now().astimezone(ZoneInfo("Asia/Shanghai")).date()


def log_audit(
    db: Session,
    action: str,
    target_table: str,
    target_id: str,
    *,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
) -> None:
    # 审计 JSON 必须先规范化日期和 Decimal，避免业务写入在提交阶段失败。
    _write_audit(
        db,
        action,
        target_table,
        target_id,
        before=jsonable_encoder(before) if before is not None else None,
        after=jsonable_encoder(after) if after is not None else None,
    )


def _not_found(label: str = "资源") -> HTTPException:
    return HTTPException(status_code=404, detail=f"{label}不存在。")


def _current_project(db: Session) -> Project:
    project = db.get(Project, DEFAULT_PROJECT_ID)
    if project is None:
        # 迁移会创建默认项目；测试或首次空库建表时在首次访问中兜底创建。
        project = Project(id=DEFAULT_PROJECT_ID, name="我的装修", is_active=True)
        db.add(project)
        db.flush()
    return project


class ProjectUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class SpaceInput(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    kind: Literal["house", "room", "component", "surface"]
    parent_id: str | None = None


class SpaceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    kind: Literal["house", "room", "component", "surface"] | None = None
    parent_id: str | None = None


class NamedEntityInput(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    notes: str | None = None
    brand: str | None = None
    model: str | None = None
    color: str | None = None
    finish: str | None = None
    contact: str | None = None
    role: str | None = None
    sort_order: int = 0


class NamedEntityUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    notes: str | None = None
    brand: str | None = None
    model: str | None = None
    color: str | None = None
    finish: str | None = None
    contact: str | None = None
    role: str | None = None
    sort_order: int | None = None


class ArchiveMergeInput(BaseModel):
    source_id: str = Field(min_length=1, max_length=32)
    target_id: str = Field(min_length=1, max_length=32)
    allow_distinct: bool = False


ArchiveType = Literal["spaces", "materials", "participants", "vendors", "stages"]


class ArchiveSplitRecord(BaseModel):
    id: str = Field(min_length=1, max_length=32)
    version: int = Field(ge=1, strict=True)


class ArchiveSplitInput(BaseModel):
    archive: dict[str, Any]
    records: list[ArchiveSplitRecord] = Field(min_length=1)


class RelationInput(BaseModel):
    from_record_id: str
    to_record_id: str
    relation_type: Literal["relates_to"] | None = None


class SuggestionSelection(BaseModel):
    key: str
    payload: dict[str, Any]


class SuggestionConfirmRequest(BaseModel):
    selections: list[SuggestionSelection] = Field(min_length=1)


class PaymentRefundCreate(BaseModel):
    amount_minor: int = Field(gt=0, strict=True)
    refund_date: date
    description: str | None = Field(default=None, max_length=10000)
    expected_version: int = Field(ge=1)
    request_id: UUID
    space_ids: list[str] | None = None
    stage_id: str | None = None

    model_config = {"extra": "forbid"}


@router.get("/projects/current")
def get_current_project(request: Request, user: User) -> dict[str, Any]:
    db = _db(request)
    try:
        project = _current_project(db)
        return {"id": project.id, "name": project.name, "is_active": project.is_active}
    finally:
        db.close()


@router.patch("/projects/current")
def update_current_project(request: Request, body: ProjectUpdate, user: User) -> dict[str, Any]:
    db = _db(request)
    try:
        project = _current_project(db)
        before = {"name": project.name}
        project.name = body.name
        project.updated_at = _now()
        log_audit(db, "update", "projects", project.id, before=before, after={"name": project.name})
        db.commit()
        return {"id": project.id, "name": project.name, "is_active": project.is_active}
    finally:
        db.close()


ARCHIVE_IDENTITY_FIELDS = {
    "spaces": ("parent_id", "name"),
    "materials": ("name", "brand", "model", "color", "finish"),
    "participants": ("name", "contact"),
    "vendors": ("name",),
    "stages": ("name",),
}
ARCHIVE_RECORD_REFS = {
    "spaces": (record_spaces.c.record_id, record_spaces.c.space_id),
    "materials": (record_materials.c.record_id, record_materials.c.material_id),
    "participants": (record_participants.c.record_id, record_participants.c.participant_id),
    "vendors": (LedgerDetail.__table__.c.record_id, LedgerDetail.__table__.c.vendor_id),
    "stages": (Record.__table__.c.id, Record.__table__.c.stage_id),
}
ARCHIVE_MULTI_REFS = {"spaces", "materials", "participants"}


def _archive_text(value: str | None) -> str:
    return " ".join(normalize("NFKC", value or "").split()).casefold()


def _archive_identity(archive_type: str, values: dict[str, Any]) -> tuple[str | None, ...]:
    return tuple(
        values.get(field) if field == "parent_id" else _archive_text(values.get(field))
        for field in ARCHIVE_IDENTITY_FIELDS[archive_type]
    )


def _mark_archive_duplicates(
    db: Session, archive_type: str, rows: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    keys = [_archive_identity(archive_type, row) for row in rows]
    counts = Counter(keys)
    duplicates = [(row, key) for row, key in zip(rows, keys, strict=True) if counts[key] > 1]
    if duplicates:
        _, archive_id = ARCHIVE_RECORD_REFS[archive_type]
        reference_counts = dict(db.execute(
            select(archive_id, func.count()).where(
                archive_id.in_([row["id"] for row, _ in duplicates])
            ).group_by(archive_id)
        ).tuples().all())
        groups: dict[tuple[str | None, ...], str] = {}
        for row, key in duplicates:
            row.update(
                duplicate=True,
                duplicate_group=groups.setdefault(key, row["id"]),
                record_count=reference_counts.get(row["id"], 0),
            )
    return rows


def _lock_archive_write(db: Session) -> None:
    # 查询前取得 SQLite 写锁，避免并发请求同时通过查重。
    db.execute(text("BEGIN IMMEDIATE"))


def _check_archive_duplicate(
    db: Session, archive_type: str, values: dict[str, Any],
    before: dict[str, Any] | None = None,
) -> None:
    if "name" in values and not _archive_text(values["name"]):
        raise HTTPException(status_code=422, detail="档案名称不能为空。")
    identity_fields = ARCHIVE_IDENTITY_FIELDS[archive_type]
    if before is not None and all(
        field not in values or values[field] == before.get(field) for field in identity_fields
    ):
        return
    key = _archive_identity(archive_type, {**(before or {}), **values})
    model = Space if archive_type == "spaces" else ENTITY_MODELS[archive_type]
    query = select(model).where(model.project_id == DEFAULT_PROJECT_ID)
    if before is not None:
        query = query.where(model.id != before["id"])
    matches = []
    for row in db.scalars(query.order_by(model.name, model.id)):
        result = _space_json(row) if archive_type == "spaces" else _entity_json(row, archive_type)
        if _archive_identity(archive_type, result) == key:
            matches.append(result)
    if matches:
        label = "空间" if archive_type == "spaces" else ENTITY_LABELS[archive_type]
        raise HTTPException(status_code=409, detail={
            "code": "archive_duplicate",
            "message": f"已存在相同的{label}，请选择已有档案。",
            "matches": jsonable_encoder(matches),
        })


def _space_json(space: Space) -> dict[str, Any]:
    return {
        "id": space.id,
        "project_id": space.project_id,
        "parent_id": space.parent_id,
        "name": space.name,
        "kind": space.kind,
        "archived_at": space.archived_at,
    }


@router.get("/spaces")
def list_spaces(request: Request, user: User) -> list[dict[str, Any]]:
    db = _db(request)
    try:
        rows = db.execute(
            select(Space).where(Space.project_id == DEFAULT_PROJECT_ID)
            .order_by(Space.name, Space.created_at, Space.id)
        ).scalars()
        return _mark_archive_duplicates(db, "spaces", [_space_json(row) for row in rows])
    finally:
        db.close()


def _validate_parent(db: Session, parent_id: str | None, current_id: str | None = None) -> None:
    if parent_id is None:
        return
    if parent_id == current_id:
        raise HTTPException(status_code=400, detail="空间不能以自身作为父级。")
    parent = db.get(Space, parent_id)
    if parent is None or parent.project_id != DEFAULT_PROJECT_ID:
        raise HTTPException(status_code=400, detail="父级空间无效。")
    ancestor = parent
    visited = {parent.id}
    while ancestor.parent_id is not None:
        if ancestor.parent_id == current_id:
            raise HTTPException(status_code=400, detail="空间层级不能形成循环。")
        if ancestor.parent_id in visited:
            raise HTTPException(status_code=400, detail="空间父级链无效。")
        visited.add(ancestor.parent_id)
        ancestor = db.get(Space, ancestor.parent_id)
        if ancestor is None or ancestor.project_id != DEFAULT_PROJECT_ID:
            raise HTTPException(status_code=400, detail="空间父级链无效。")


def _new_space(db: Session, body: SpaceInput) -> dict[str, Any]:
    _validate_parent(db, body.parent_id)
    values = body.model_dump()
    _check_archive_duplicate(db, "spaces", values)
    space = Space(project_id=DEFAULT_PROJECT_ID, **values)
    db.add(space)
    db.flush()
    result = _space_json(space)
    log_audit(db, "create", "spaces", space.id, after=result)
    return result


@router.post("/spaces", status_code=201)
def create_space(request: Request, body: SpaceInput, user: User) -> dict[str, Any]:
    db = _db(request)
    try:
        _lock_archive_write(db)
        _current_project(db)
        result = _new_space(db, body)
        db.commit()
        return result
    finally:
        db.close()


@router.patch("/spaces/{space_id}")
def update_space(space_id: str, request: Request, body: SpaceUpdate, user: User) -> dict[str, Any]:
    db = _db(request)
    try:
        _lock_archive_write(db)
        space = db.get(Space, space_id)
        if space is None or space.project_id != DEFAULT_PROJECT_ID:
            raise _not_found("空间")
        changes = body.model_dump(exclude_unset=True)
        if any(field in changes and changes[field] is None for field in ("name", "kind")):
            raise HTTPException(status_code=422, detail="空间名称和类型不能为空。")
        _validate_parent(db, changes.get("parent_id"), space.id)
        if (
            space.kind == "house" and space.parent_id is None
            and (changes.get("kind", space.kind) != "house" or changes.get("parent_id") is not None)
            and not _another_root_house_exists(db, space.id)
        ):
            raise HTTPException(
                status_code=409, detail="请先建立另一个根房屋，再调整最后一个根房屋。",
            )
        before = _space_json(space)
        _check_archive_duplicate(db, "spaces", changes, before)
        for key, value in changes.items():
            setattr(space, key, value)
        space.updated_at = _now()
        after = _space_json(space)
        log_audit(db, "update", "spaces", space.id, before=before, after=after)
        db.commit()
        return after
    finally:
        db.close()


def _another_root_house_exists(db: Session, space_id: str) -> bool:
    return db.scalar(select(Space.id).where(
        Space.project_id == DEFAULT_PROJECT_ID,
        Space.kind == "house",
        Space.parent_id.is_(None),
        Space.id != space_id,
    ).limit(1)) is not None


@router.delete("/spaces/{space_id}", status_code=204)
def delete_space(space_id: str, request: Request, user: User) -> None:
    db = _db(request)
    try:
        _lock_archive_write(db)
        space = db.get(Space, space_id)
        if space is None or space.project_id != DEFAULT_PROJECT_ID:
            raise _not_found("空间")

        # 空间层级和历史记录必须先由用户显式调整，删除不能静默断开引用。
        child = db.execute(select(Space.id).where(Space.parent_id == space.id).limit(1)).first()
        if child is not None:
            raise HTTPException(
                status_code=409,
                detail="该空间仍包含下级空间，请先调整或删除下级空间。",
            )
        record_ref = db.execute(
            select(record_spaces.c.record_id)
            .where(record_spaces.c.space_id == space.id)
            .limit(1)
        ).first()
        if record_ref is not None:
            raise HTTPException(
                status_code=409,
                detail="该空间已被正式记录使用，请先解除记录关联。",
            )
        if (
            space.kind == "house" and space.parent_id is None
            and not _another_root_house_exists(db, space.id)
        ):
            label = (
                "系统默认的整套房屋"
                if space.id == DEFAULT_ROOT_SPACE_ID
                else "最后一个根房屋"
            )
            raise HTTPException(
                status_code=409,
                detail=f"{label}不能删除，请先建立另一个根房屋。",
            )

        before = _space_json(space)
        db.delete(space)
        log_audit(db, "delete", "spaces", space.id, before=before)
        db.commit()
    finally:
        db.close()


ENTITY_MODELS = {
    "materials": Material,
    "vendors": Vendor,
    "participants": Participant,
    "stages": ProjectStage,
}
ENTITY_LABELS = {
    "materials": "材料",
    "vendors": "商家",
    "participants": "参与者",
    "stages": "装修阶段",
}
ENTITY_FIELDS = {
    "materials": {"name", "notes", "brand", "model", "color", "finish"},
    "vendors": {"name", "notes", "contact"},
    "participants": {"name", "notes", "role", "contact"},
    "stages": {"name", "notes", "sort_order"},
}


def _entity_json(entity: Any, entity_type: str) -> dict[str, Any]:
    keys = {"id", "project_id"} | ENTITY_FIELDS[entity_type]
    return {key: getattr(entity, key) for key in keys}


def _list_entities(entity_type: str, request: Request) -> list[dict[str, Any]]:
    db = _db(request)
    try:
        model = ENTITY_MODELS[entity_type]
        rows = db.execute(
            select(model).where(model.project_id == DEFAULT_PROJECT_ID)
            .order_by(model.name, model.created_at, model.id)
        ).scalars()
        return _mark_archive_duplicates(
            db, entity_type, [_entity_json(row, entity_type) for row in rows]
        )
    finally:
        db.close()


def _new_entity(db: Session, entity_type: str, body: NamedEntityInput) -> dict[str, Any]:
    model = ENTITY_MODELS[entity_type]
    values = body.model_dump(include=ENTITY_FIELDS[entity_type])
    _check_archive_duplicate(db, entity_type, values)
    entity = model(project_id=DEFAULT_PROJECT_ID, **values)
    db.add(entity)
    db.flush()
    result = _entity_json(entity, entity_type)
    log_audit(db, "create", model.__tablename__, entity.id, after=result)
    return result


def _create_entity(entity_type: str, request: Request, body: NamedEntityInput) -> dict[str, Any]:
    db = _db(request)
    try:
        _lock_archive_write(db)
        _current_project(db)
        result = _new_entity(db, entity_type, body)
        db.commit()
        return result
    finally:
        db.close()


def _update_entity(
    entity_type: str, entity_id: str, request: Request, body: NamedEntityUpdate
) -> dict[str, Any]:
    db = _db(request)
    try:
        _lock_archive_write(db)
        model = ENTITY_MODELS[entity_type]
        entity = db.get(model, entity_id)
        if entity is None or entity.project_id != DEFAULT_PROJECT_ID:
            raise _not_found("共享实体")
        before = _entity_json(entity, entity_type)
        values = body.model_dump(exclude_unset=True, include=ENTITY_FIELDS[entity_type])
        if any(field in values and values[field] is None for field in ("name", "sort_order")):
            raise HTTPException(status_code=422, detail="档案名称和排序不能为空。")
        _check_archive_duplicate(db, entity_type, values, before)
        for key, value in values.items():
            setattr(entity, key, value)
        entity.updated_at = _now()
        after = _entity_json(entity, entity_type)
        log_audit(db, "update", model.__tablename__, entity.id, before=before, after=after)
        db.commit()
        return after
    finally:
        db.close()


def _entity_reference_exists(db: Session, entity_type: str, entity_id: str) -> bool:
    record_id, archive_id = ARCHIVE_RECORD_REFS[entity_type]
    return db.scalar(select(record_id).where(archive_id == entity_id).limit(1)) is not None


def _delete_entity(entity_type: str, entity_id: str, request: Request) -> None:
    db = _db(request)
    try:
        _lock_archive_write(db)
        model = ENTITY_MODELS[entity_type]
        entity = db.get(model, entity_id)
        label = ENTITY_LABELS[entity_type]
        if entity is None or entity.project_id != DEFAULT_PROJECT_ID:
            raise _not_found(label)
        if _entity_reference_exists(db, entity_type, entity.id):
            raise HTTPException(
                status_code=409,
                detail=f"该{label}已被正式记录使用，请先解除记录关联。",
            )

        before = _entity_json(entity, entity_type)
        db.delete(entity)
        log_audit(db, "delete", model.__tablename__, entity.id, before=before)
        db.commit()
    finally:
        db.close()


def _merge_archive_record_refs(
    db: Session, archive_type: str, source_id: str, target_id: str
) -> list[str]:
    record_id, archive_id = ARCHIVE_RECORD_REFS[archive_type]
    affected = select(record_id).where(archive_id == source_id)
    record_ids = list(db.scalars(affected))
    # 先更新受影响记录的版本，使早于合并打开的编辑表单触发版本冲突。
    db.execute(update(Record).where(Record.id.in_(affected)).values(
        version=Record.version + 1, updated_at=_now(),
    ).execution_options(synchronize_session=False))
    if archive_type in ARCHIVE_MULTI_REFS:
        # 同时引用两份档案时，先去掉多余关联，避免触发联合主键冲突。
        already_linked = select(record_id).where(archive_id == target_id)
        db.execute(delete(archive_id.table).where(
            archive_id == source_id, record_id.in_(already_linked),
        ))
    db.execute(update(archive_id.table).where(archive_id == source_id).values(
        {archive_id: target_id}
    ))
    return record_ids


def _merge_archive_candidate_refs(
    db: Session, archive_type: str, source_id: str, target_id: str
) -> list[str]:
    _, archive_id = ARCHIVE_RECORD_REFS[archive_type]
    multiple = archive_type in ARCHIVE_MULTI_REFS
    field = f"{archive_id.key}s" if multiple else archive_id.key
    bundle_ids = []
    bundles = db.scalars(select(CandidateBundle).join(SourceEntry).where(
        SourceEntry.project_id == DEFAULT_PROJECT_ID, CandidateBundle.status != "superseded",
    ))
    for bundle in bundles:
        content = copy.deepcopy(bundle.bundle_json)
        changed = False
        for candidate in content.get("suggestions", []):
            payload = candidate.get("payload", {})
            value = payload.get(field)
            if multiple and isinstance(value, list) and source_id in value:
                replaced = [target_id if item == source_id else item for item in value]
                first = replaced.index(target_id)
                payload[field] = replaced[:first + 1] + [
                    item for item in replaced[first + 1:] if item != target_id
                ]
            elif not multiple and value == source_id:
                payload[field] = target_id
            else:
                continue
            changed = True
        if changed:
            # 已确认候选也可能因正式记录删除而重新启用，保留可用的档案引用。
            bundle.bundle_json = content
            bundle.version += 1
            bundle.updated_at = _now()
            bundle_ids.append(bundle.id)
    return bundle_ids


def _merge_space_children(db: Session, source: Space, target: Space) -> list[str]:
    if source.kind != target.kind:
        raise HTTPException(status_code=409, detail="空间类型不同，无法合并。")
    _validate_parent(db, target.id, source.id)
    if (
        source.kind == "house" and source.parent_id is None and target.parent_id is not None
        and not _another_root_house_exists(db, source.id)
    ):
        raise HTTPException(status_code=409, detail="最后一个根房屋不能合并到下级房屋。")
    children = db.scalars(select(Space).where(Space.parent_id == source.id)).all()
    target_children = {
        _archive_text(name) for name in db.scalars(select(Space.name).where(
            Space.parent_id == target.id, Space.id != source.id,
        ))
    }
    collisions = sorted({
        child.name for child in children if _archive_text(child.name) in target_children
    })
    if collisions:
        names = "、".join(collisions)
        raise HTTPException(
            status_code=409, detail=f"下级空间重名：{names}。请先调整其名称或上级。",
        )
    if source.parent_id == target.id and any(child.name == source.name for child in children):
        # 源与待迁入的子空间同名时先腾出名称，避免事务中间态触发唯一约束。
        source.parent_id = None
        db.flush()
    for child in children:
        child.parent_id = target.id
        child.updated_at = _now()
    return [child.id for child in children]


def _merge_entity_details(archive_type: str, source: Any, target: Any) -> None:
    notes = [target.notes] if target.notes and target.notes.strip() else []
    if source.notes and source.notes.strip() and source.notes not in notes:
        notes.append(source.notes)
    field_labels = {
        "contact": "联系方式", "role": "角色", "brand": "品牌", "model": "型号",
        "color": "颜色", "finish": "表面处理",
    }
    for field, label in field_labels.items():
        if field not in ENTITY_FIELDS[archive_type]:
            continue
        source_value = getattr(source, field)
        target_value = getattr(target, field)
        source_text, target_text = _archive_text(source_value), _archive_text(target_value)
        if not source_text or source_text == target_text:
            continue
        if not target_text and field not in ARCHIVE_IDENTITY_FIELDS[archive_type]:
            setattr(target, field, source_value)
        else:
            # 保持目标的判重字段，来源的不同值追加到备注。
            notes.append(f"合并档案的{label}：{source_value}")
    if notes:
        target.notes = "\n\n".join(notes)


@router.post("/archives/{archive_type}/merge")
def merge_archive(
    archive_type: ArchiveType,
    request: Request, body: ArchiveMergeInput, user: User,
) -> dict[str, Any]:
    if body.source_id == body.target_id:
        raise HTTPException(status_code=409, detail="请选择另一份档案作为保留档案。")
    db = _db(request)
    try:
        _lock_archive_write(db)
        model = Space if archive_type == "spaces" else ENTITY_MODELS[archive_type]
        label = "空间" if archive_type == "spaces" else ENTITY_LABELS[archive_type]
        source = db.get(model, body.source_id)
        target = db.get(model, body.target_id)
        if any(row is None or row.project_id != DEFAULT_PROJECT_ID for row in (source, target)):
            raise HTTPException(status_code=404, detail=f"所选{label}已不存在，请刷新档案列表。")

        def serialize(row):
            return _space_json(row) if archive_type == "spaces" else _entity_json(row, archive_type)

        source_before, target_before = serialize(source), serialize(target)
        if (
            not body.allow_distinct
            and _archive_identity(archive_type, source_before)
            != _archive_identity(archive_type, target_before)
        ):
            raise HTTPException(status_code=409, detail={
                "code": "archive_merge_changed",
                "message": f"所选{label}已不符合重复条件，档案列表将重新加载。",
            })

        child_ids = []
        if archive_type == "spaces":
            child_ids = _merge_space_children(db, source, target)
        else:
            _merge_entity_details(archive_type, source, target)
        target.updated_at = _now()
        record_ids = _merge_archive_record_refs(db, archive_type, source.id, target.id)
        bundle_ids = _merge_archive_candidate_refs(db, archive_type, source.id, target.id)
        # 先落地新引用，再移除源档案，审计和数据修改随同一事务提交。
        db.flush()
        db.delete(source)
        result = serialize(target)
        log_audit(db, "merge", model.__tablename__, source.id, before=source_before, after={
            "retained_archive": result,
            "previous_retained_archive": target_before,
            "record_ids": record_ids,
            "candidate_bundle_ids": bundle_ids,
            "child_space_ids": child_ids,
        })
        db.commit()
        return {"item": result, "moved_record_count": len(record_ids)}
    finally:
        db.close()


def _split_source(db: Session, archive_type: ArchiveType, source_id: str) -> Any:
    model = Space if archive_type == "spaces" else ENTITY_MODELS[archive_type]
    source = db.get(model, source_id)
    if source is None or source.project_id != DEFAULT_PROJECT_ID:
        label = "空间" if archive_type == "spaces" else ENTITY_LABELS[archive_type]
        raise _not_found(label)
    return source


def _archive_split_records(db: Session, archive_type: ArchiveType, source_id: str) -> list[Record]:
    record_id, archive_id = ARCHIVE_RECORD_REFS[archive_type]
    return list(db.scalars(select(Record).where(
        Record.project_id == DEFAULT_PROJECT_ID,
        Record.id.in_(select(record_id).where(archive_id == source_id)),
    ).order_by(Record.occurred_date.desc().nulls_last(), Record.created_at.desc(), Record.id)))


def _refund_parents(db: Session, record_ids: list[str]) -> dict[str, str]:
    if not record_ids:
        return {}
    return dict(db.execute(select(LedgerDetail.record_id, LedgerDetail.refund_of_record_id).where(
        LedgerDetail.record_id.in_(record_ids), LedgerDetail.refund_of_record_id.is_not(None),
    )).tuples().all())


def _vendor_refund_groups(db: Session, record_ids: list[str]) -> dict[str, set[str]]:
    if not record_ids:
        return {}
    parents = set(record_ids) | set(_refund_parents(db, record_ids).values())
    groups: dict[str, set[str]] = {}
    for refund_id, parent_id in db.execute(
        select(LedgerDetail.record_id, LedgerDetail.refund_of_record_id)
        .where(LedgerDetail.refund_of_record_id.in_(parents))
    ):
        groups.setdefault(parent_id, {parent_id}).add(refund_id)
    return {record_id: group for group in groups.values() for record_id in group}


@router.get("/archives/{archive_type}/{source_id}/split-records")
def list_archive_split_records(
    archive_type: ArchiveType, source_id: str, request: Request, user: User,
) -> list[dict[str, Any]]:
    with _db(request) as db:
        _split_source(db, archive_type, source_id)
        records = _archive_split_records(db, archive_type, source_id)
        record_ids = {record.id for record in records}
        groups = _vendor_refund_groups(db, list(record_ids)) if archive_type == "vendors" else {}
        return [{
            "id": record.id,
            "title": record.title,
            "record_type": record.record_type,
            "occurred_date": record.occurred_date,
            "version": record.version,
            "required_record_ids": sorted(
                (groups.get(record.id, set()) & record_ids) - {record.id}
            ),
            "blocked_reason": (
                "这笔付款和退款使用不同的商家，请先核对账目归属。"
                if groups.get(record.id, set()) - record_ids else None
            ),
        } for record in records]


@router.post("/archives/{archive_type}/{source_id}/split", status_code=201)
def split_archive(
    archive_type: ArchiveType, source_id: str, request: Request,
    body: ArchiveSplitInput, user: User,
) -> dict[str, Any]:
    selected = {item.id: item.version for item in body.records}
    if len(selected) != len(body.records):
        raise HTTPException(status_code=422, detail="请勿重复选择关联记录。")
    try:
        new_archive = (
            SpaceInput.model_validate(body.archive) if archive_type == "spaces"
            else NamedEntityInput.model_validate(body.archive)
        )
    except ValidationError as exc:
        errors = exc.errors(include_url=False, include_context=False, include_input=False)
        raise HTTPException(status_code=422, detail=errors) from exc

    with _db(request) as db:
        _lock_archive_write(db)
        source = _split_source(db, archive_type, source_id)
        records = {record.id: record.version for record in _archive_split_records(
            db, archive_type, source_id,
        )}
        if any(records.get(record_id) != version for record_id, version in selected.items()):
            raise HTTPException(status_code=409, detail={
                "code": "archive_split_changed",
                "message": "所选记录已更新或已解除关联，请重新加载后再选择。",
            })
        if archive_type == "vendors":
            groups = _vendor_refund_groups(db, list(selected))
            if any(groups.get(record_id, set()) - selected.keys() for record_id in selected):
                raise HTTPException(status_code=409, detail={
                    "code": "archive_split_refund_group",
                    "message": "请选择同一商家的原付款及全部关联退款一起迁移。",
                })

        item = (
            _new_space(db, new_archive) if isinstance(new_archive, SpaceInput)
            else _new_entity(db, archive_type, new_archive)
        )
        version_ids = selected.keys() | set(_refund_parents(db, list(selected)).values())
        db.execute(update(Record).where(
            Record.project_id == DEFAULT_PROJECT_ID, Record.id.in_(version_ids),
        ).values(version=Record.version + 1, updated_at=_now()))
        record_id, archive_id = ARCHIVE_RECORD_REFS[archive_type]
        # 仅迁移勾选的正式记录。新档案的 ID 尚未被引用，无需合并去重。
        db.execute(update(archive_id.table).where(
            archive_id == source_id, record_id.in_(selected.keys()),
        ).values({archive_id: item["id"]}))
        log_audit(db, "split", source.__tablename__, source.id, after={
            "new_archive": item,
            "record_ids": list(selected),
        })
        db.commit()
        return {"item": item, "moved_record_count": len(selected)}


def _entity_list_endpoint(entity_type: str):
    def endpoint(request: Request, user: User) -> list[dict[str, Any]]:
        return _list_entities(entity_type, request)

    return endpoint


def _entity_create_endpoint(entity_type: str):
    def endpoint(request: Request, body: NamedEntityInput, user: User) -> dict[str, Any]:
        return _create_entity(entity_type, request, body)

    return endpoint


def _entity_update_endpoint(entity_type: str):
    def endpoint(
        entity_id: str, request: Request, body: NamedEntityUpdate, user: User
    ) -> dict[str, Any]:
        return _update_entity(entity_type, entity_id, request, body)

    return endpoint


def _entity_delete_endpoint(entity_type: str):
    def endpoint(entity_id: str, request: Request, user: User) -> None:
        return _delete_entity(entity_type, entity_id, request)

    return endpoint


for _entity_type in ENTITY_MODELS:
    router.add_api_route(
        f"/{_entity_type}",
        _entity_list_endpoint(_entity_type),
        methods=["GET"],
    )
    router.add_api_route(
        f"/{_entity_type}",
        _entity_create_endpoint(_entity_type),
        methods=["POST"],
        status_code=201,
    )
    router.add_api_route(
        f"/{_entity_type}/{{entity_id}}",
        _entity_update_endpoint(_entity_type),
        methods=["PATCH"],
    )
    router.add_api_route(
        f"/{_entity_type}/{{entity_id}}",
        _entity_delete_endpoint(_entity_type),
        methods=["DELETE"],
        status_code=204,
    )


def _ensure_ids(db: Session, model: Any, ids: list[str], label: str) -> list[Any]:
    if not ids:
        return []
    rows = db.execute(select(model).where(model.id.in_(set(ids)))).scalars().all()
    if len(rows) != len(set(ids)) or any(row.project_id != DEFAULT_PROJECT_ID for row in rows):
        raise HTTPException(status_code=400, detail=f"{label}包含无效或跨项目引用。")
    return rows


def _validate_record_refs(db: Session, payload: dict[str, Any]) -> None:
    source_ids = [item["source_id"] for item in payload.get("source_refs", [])]
    sources = (
        db.execute(select(SourceEntry).where(SourceEntry.id.in_(set(source_ids)))).scalars().all()
    )
    if not source_ids or len(sources) != len(set(source_ids)):
        raise HTTPException(status_code=400, detail="每条记录必须关联有效的原始来源。")
    if any(source.project_id != DEFAULT_PROJECT_ID for source in sources):
        raise HTTPException(status_code=400, detail="来源不能跨项目关联。")
    _ensure_ids(db, Space, payload.get("space_ids", []), "空间")
    _ensure_ids(db, Material, payload.get("material_ids", []), "材料")
    _ensure_ids(db, Participant, payload.get("participant_ids", []), "参与者")
    if payload.get("stage_id"):
        _ensure_ids(db, ProjectStage, [payload["stage_id"]], "装修阶段")
    attachment_ids = payload.get("attachment_ids", [])
    if attachment_ids:
        attachments = (
            db.execute(select(Attachment).where(Attachment.id.in_(set(attachment_ids))))
            .scalars()
            .all()
        )
        if len(attachments) != len(set(attachment_ids)):
            raise HTTPException(status_code=400, detail="附件包含无效引用。")
        linked_sources = {item["source_id"] for item in payload["source_refs"]}
        if any(item.source_id not in linked_sources for item in attachments):
            raise HTTPException(status_code=400, detail="附件必须属于当前记录关联的来源。")
    vendor_id = payload.get("vendor_id")
    if vendor_id:
        _ensure_ids(db, Vendor, [vendor_id], "商家")
    _ensure_ids(db, Record, payload.get("related_record_ids", []), "关联记录")


def _detail_values(record_type: str, payload: dict[str, Any]) -> dict[str, Any]:
    excluded = COMMON_FIELDS | ASSOCIATION_FIELDS | {
        "record_type", "version", "expected_version", "values", "conclusion",
        "conclusion_reason", "conclusion_entry_id"
    }
    values = {key: value for key, value in payload.items() if key not in excluded}
    renames = DETAIL_RENAMES_TO_DB.get(record_type, {})
    return {renames.get(key, key): value for key, value in values.items()}


def _replace_associations(db: Session, record_id: str, payload: dict[str, Any]) -> None:
    mappings = (
        ("space_ids", record_spaces, "space_id"),
        ("material_ids", record_materials, "material_id"),
        ("participant_ids", record_participants, "participant_id"),
        ("attachment_ids", record_attachments, "attachment_id"),
    )
    if "source_refs" in payload:
        db.execute(delete(record_sources).where(record_sources.c.record_id == record_id))
        source_ids = [source_ref["source_id"] for source_ref in payload["source_refs"]]
        revisions = {
            source.id: source.revision
            for source in db.scalars(
                select(SourceEntry).where(SourceEntry.id.in_(source_ids))
            ).all()
        }
        db.execute(
            insert(record_sources),
            [
                {
                    "record_id": record_id,
                    **source_ref,
                    "source_revision": revisions[source_ref["source_id"]],
                }
                for source_ref in payload["source_refs"]
            ],
        )
    for field, table, column in mappings:
        if field not in payload:
            continue
        db.execute(delete(table).where(table.c.record_id == record_id))
        if payload[field]:
            db.execute(
                insert(table),
                [{"record_id": record_id, column: value} for value in payload[field]],
            )


def _canonical_relation_ids(first_id: str, second_id: str) -> tuple[str, str]:
    """通用关系没有方向，统一端点顺序以阻止反向重复。"""
    return tuple(sorted((first_id, second_id)))


def _related_record_ids(db: Session, record_id: str) -> list[str]:
    rows = db.execute(
        select(RecordRelation).where(
            (RecordRelation.from_record_id == record_id)
            | (RecordRelation.to_record_id == record_id)
        )
    ).scalars()
    return sorted(
        relation.to_record_id
        if relation.from_record_id == record_id
        else relation.from_record_id
        for relation in rows
    )


def _replace_record_relations(
    db: Session, record_id: str, payload: dict[str, Any]
) -> None:
    if "related_record_ids" not in payload:
        return
    related_ids = set(payload["related_record_ids"] or [])
    if record_id in related_ids:
        raise HTTPException(status_code=400, detail="记录不能关联自身。")
    old_ids = set(_related_record_ids(db, record_id))
    for related_id in sorted(old_ids ^ related_ids):
        bump_record_version(db, _get_record(db, related_id))
    db.execute(
        delete(RecordRelation).where(
            (RecordRelation.from_record_id == record_id)
            | (RecordRelation.to_record_id == record_id)
        )
    )
    for related_id in sorted(related_ids):
        from_id, to_id = _canonical_relation_ids(record_id, related_id)
        db.add(
            RecordRelation(
                project_id=DEFAULT_PROJECT_ID,
                from_record_id=from_id,
                to_record_id=to_id,
                relation_type="relates_to",
            )
        )


def _replace_measurements(db: Session, record_id: str, values: list[dict[str, Any]]) -> None:
    db.execute(delete(MeasurementValue).where(MeasurementValue.record_id == record_id))
    for ordinal, value in enumerate(values):
        db.add(MeasurementValue(record_id=record_id, ordinal=ordinal, **value))


def _source_refs(db: Session, record_id: str) -> list[dict[str, Any]]:
    rows = db.execute(
        select(
            record_sources.c.source_id,
            record_sources.c.evidence_excerpt,
            record_sources.c.source_revision,
            SourceEntry.revision.label("current_revision"),
        )
        .join(SourceEntry, SourceEntry.id == record_sources.c.source_id)
        .where(record_sources.c.record_id == record_id)
    ).all()
    return [
        {
            "source_id": row.source_id,
            "evidence_excerpt": row.evidence_excerpt,
            "source_revision": row.source_revision,
            "needs_review": row.source_revision < row.current_revision,
        }
        for row in rows
    ]


def _association_ids(db: Session, table: Any, column: str, record_id: str) -> list[str]:
    return list(
        db.execute(select(getattr(table.c, column)).where(table.c.record_id == record_id)).scalars()
    )


def _record_json(db: Session, record: Record) -> dict[str, Any]:
    detail_model = DETAIL_MODELS[record.record_type]
    detail = db.get(detail_model, record.id)
    detail_values = {
        column.name: getattr(detail, column.name)
        for column in detail_model.__table__.columns
        if column.name != "record_id"
    }


    reverse = {
        value: key
        for key, value in DETAIL_RENAMES_TO_DB.get(record.record_type, {}).items()
    }
    detail_values = {reverse.get(key, key): value for key, value in detail_values.items()}
    if record.record_type == "ledger" and detail_values.get("ledger_kind") == "payment":
        detail_values.update(refund_projection(
            detail_values.get("amount_minor"),
            payment_refund_totals(db, [record.id]).get(record.id, 0),
        ))
    if record.record_type == "measurement":
        values = db.execute(
            select(MeasurementValue)
            .where(MeasurementValue.record_id == record.id)
            .order_by(MeasurementValue.ordinal)
        ).scalars()
        detail_values["values"] = [
            {"axis": item.axis, "value": float(item.value), "unit": item.unit} for item in values
        ]
    return {
        "id": record.id,
        "version": record.version,
        "project_id": record.project_id,
        "record_type": record.record_type,
        "title": record.title,
        "description": record.description,
        "occurred_date": record.occurred_date,
        "original_time_text": record.original_time_text,
        "timezone": record.timezone,
        "stage_id": record.stage_id,
        "status": effective_record_status(record.record_type, record.status),
        "archived_at": record.archived_at,
        "source_refs": _source_refs(db, record.id),
        "space_ids": _association_ids(db, record_spaces, "space_id", record.id),
        "material_ids": _association_ids(db, record_materials, "material_id", record.id),
        "participant_ids": _association_ids(db, record_participants, "participant_id", record.id),
        "attachment_ids": _association_ids(db, record_attachments, "attachment_id", record.id),
        "related_record_ids": _related_record_ids(db, record.id),
        "topic_ids": get_record_topic_ids(db, record.id),
        **detail_values,
    }


def _source_origin_key(prefix: str, source: SourceEntry, key: str) -> str:
    return (
        f"{prefix}:{source.id}:{key}"
        if source.revision == 1
        else f"{prefix}:{source.id}:r{source.revision}:{key}"
    )


def _create_record_in_session(
    db: Session,
    body: Any,
    *,
    origin_key: str | None = None,
) -> Record:
    payload = body.model_dump()
    # 只约束新建：历史记录的编辑与已确认候选的幂等重试继续兼容缺失归属。
    missing = []
    if not payload.get("space_ids") or not all(
        isinstance(value, str) and value.strip() for value in payload["space_ids"]
    ):
        missing.append("空间")
    if not str(payload.get("stage_id") or "").strip():
        missing.append("装修阶段")
    if missing:
        raise HTTPException(status_code=422, detail=f"请选择{'和'.join(missing)}。")
    # 问题完成时自动登记北京时间日期；未完成记录不能伪造完成日期。
    if payload["record_type"] == "issue":
        if payload.get("status") == "done":
            if not str(payload.get("actual_result") or "").strip():
                raise HTTPException(status_code=422, detail="问题完成时必须填写实际处理结果。")
            if payload.get("completed_at") is None:
                payload["completed_at"] = _today()
        elif payload.get("completed_at") is not None:
            raise HTTPException(
                status_code=422,
                detail="问题只有在已完成状态下才能填写实际完成日期。",
            )
    _validate_record_refs(db, payload)
    record = Record(
        project_id=DEFAULT_PROJECT_ID,
        record_type=payload["record_type"],
        origin_key=origin_key,
        **{key: payload[key] for key in COMMON_FIELDS},
    )
    db.add(record)
    db.flush()
    detail_model = DETAIL_MODELS[record.record_type]
    db.add(detail_model(record_id=record.id, **_detail_values(record.record_type, payload)))
    _replace_associations(db, record.id, payload)
    _replace_record_relations(db, record.id, payload)
    if record.record_type == "measurement":
        _replace_measurements(db, record.id, payload["values"])
    # 主题归属与业务历史同正式记录一起提交，失败时不保留半条数据。
    replace_record_topics(db, record, payload.get("topic_ids", []))
    if record.record_type == "issue":
        log_issue_status(db, record, None)
    db.flush()
    log_audit(db, "create", "records", record.id, after=payload)
    return record


@router.post("/records", status_code=status.HTTP_201_CREATED)
def create_record(request: Request, body: RecordCreate, user: User) -> dict[str, Any]:
    db = _db(request)
    try:
        _current_project(db)
        record = _create_record_in_session(db, body)
        result = _record_json(db, record)
        db.commit()
        return result
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="记录或关联发生冲突。") from exc
    finally:
        db.close()


@router.post("/records/direct", status_code=status.HTTP_201_CREATED)
def create_direct_record(request: Request, body: DirectRecordCreate, user: User) -> dict[str, Any]:
    db = _db(request)
    try:
        _current_project(db)
        if not body.title.strip():
            raise HTTPException(status_code=422, detail="标题不能为空。")
        if body.record_type == "issue" and not body.phenomenon.strip():
            raise HTTPException(status_code=422, detail="事项内容不能为空。")
        # 业务页直接保存仍保留完整录入快照，来源与正式记录在同一事务提交。
        payload = body.model_dump(mode="json", exclude={"source_refs"})
        source = SourceEntry(
            project_id=DEFAULT_PROJECT_ID, input_type="text",
            original_text=body.title + "\n录入字段：\n" + json.dumps(
                payload, ensure_ascii=False, indent=2,
            ),
        )
        db.add(source)
        db.flush()
        log_audit(db, "create", "source_entries", source.id, after={
            "input_type": "text", "original_text": source.original_text,
        })
        # 复用正式记录模型和写入流程，关联有效性及完成状态校验保持一致。
        record_body = RECORD_CREATE_ADAPTER.validate_python({
            **payload, "source_refs": [{"source_id": source.id}],
        })
        record = _create_record_in_session(db, record_body)
        result = _record_json(db, record)
        db.commit()
        return result
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="记录或关联发生冲突。") from exc
    finally:
        db.close()


def _linked_refunds(db: Session, payment_id: str) -> list[Record]:
    return list(db.scalars(
        select(Record).join(LedgerDetail, LedgerDetail.record_id == Record.id)
        .where(LedgerDetail.refund_of_record_id == payment_id)
        .order_by(Record.occurred_date.desc(), Record.created_at.desc(), Record.id)
    ).all())


def _has_linked_refunds(db: Session, payment_id: str) -> bool:
    return db.scalar(select(LedgerDetail.record_id).where(
        LedgerDetail.refund_of_record_id == payment_id,
    ).limit(1)) is not None


def _refund_parent(db: Session, record: Record) -> Record | None:
    if record.record_type != "ledger":
        return None
    detail = db.get(LedgerDetail, record.id)
    if detail is None or detail.refund_of_record_id is None:
        return None
    parent = _get_record(db, detail.refund_of_record_id)
    # 所有关联退款写入先抢父版本，金额检查与提交在同一事务串行。
    bump_record_version(db, parent, parent.version)
    return parent


def _validate_refund_update(
    db: Session, record: Record, before: dict[str, Any], payload: dict[str, Any],
) -> Record | None:
    """通用编辑与退款入口共用额度边界，不能通过改类型或恢复绕过。"""
    parent = _refund_parent(db, record)
    merged = {**before, **payload}
    if parent is not None:
        for field, value in (("ledger_kind", "refund"), ("direction", "refund")):
            if merged.get(field) != value:
                raise HTTPException(status_code=422, detail="关联退款不能修改账目类型或收支方向。")
        if merged.get("status") not in {"posted", "voided"}:
            raise HTTPException(status_code=422, detail="关联退款只能为已入账或已作废。")
        if any(merged.get(field) != before.get(field) for field in ("vendor_id", "currency")):
            raise HTTPException(status_code=422, detail="关联退款不能更换交易对象或币种。")
        if len(str(merged.get("description") or "")) > 10000:
            raise HTTPException(status_code=422, detail="退款备注最多允许10000个字符。")
        # 普通表单使用发生日期；API 使用交易日期时也同步，避免趋势日期分叉。
        if "occurred_date" in payload and "payment_date" in payload:
            if payload["occurred_date"] != payload["payment_date"]:
                raise HTTPException(status_code=422, detail="退款发生日期与交易日期必须一致。")
        when = payload.get("occurred_date", payload.get("payment_date", before["occurred_date"]))
        if when is None:
            raise HTTPException(status_code=422, detail="请填写退款日期。")
        payload["occurred_date"] = payload["payment_date"] = when
        amount = merged.get("amount_minor")
        if amount is None:
            raise HTTPException(status_code=422, detail="资金流水必须填写金额。")
        total = payment_refund_totals(db, [parent.id]).get(parent.id, 0)
        if before["status"] == "posted":
            total -= int(before["amount_minor"])
        if merged["status"] == "posted":
            total += amount
        parent_detail = db.get(LedgerDetail, parent.id)
        if total > int(parent_detail.amount_minor or 0):
            raise HTTPException(status_code=422, detail="退款金额不能超过该付款的剩余可退金额。")
    elif _has_linked_refunds(db, record.id):
        if (merged.get("ledger_kind"), merged.get("direction"), merged.get("status")) != (
            "payment", "expense", "paid",
        ):
            raise HTTPException(
                status_code=422, detail="已有退款的付款不能修改为其他类型或未付款。",
            )
        total = payment_refund_totals(db, [record.id]).get(record.id, 0)
        if merged.get("amount_minor") is None or merged["amount_minor"] < total:
            raise HTTPException(status_code=422, detail="付款金额不能小于累计有效退款金额。")
    return parent


def _payment_for_refund(db: Session, payment_id: str) -> Record:
    payment = _get_record(db, payment_id)
    detail = db.get(LedgerDetail, payment.id) if payment.record_type == "ledger" else None
    if detail is None or detail.ledger_kind != "payment" or detail.direction != "expense":
        raise HTTPException(status_code=422, detail="只能从付款记录登记退款。")
    return payment


def _refund_topics(db: Session, payment_id: str) -> tuple[list[str], list[str]]:
    topics = db.scalars(select(Topic).join(RecordTopic).where(
        RecordTopic.record_id == payment_id,
    ).order_by(Topic.name, Topic.id)).all()
    return ([topic.id for topic in topics if topic.status != "archived"],
            [topic.name for topic in topics if topic.status == "archived"])


@router.get("/records/{payment_id}/refunds")
def list_payment_refunds(payment_id: str, request: Request, user: User) -> dict[str, Any]:
    db = _db(request)
    try:
        payment = _payment_for_refund(db, payment_id)
        refunds = _linked_refunds(db, payment.id)
        projections = serialize_records(db, [payment, *refunds])
        _, excluded = _refund_topics(db, payment.id)
        return {"payment": projections[payment.id],
                "items": [projections[row.id] for row in refunds],
                "excluded_topic_names": excluded}
    finally:
        db.close()


@router.post("/records/{payment_id}/refunds", status_code=status.HTTP_201_CREATED)
def create_payment_refund(
    payment_id: str, request: Request, body: PaymentRefundCreate, user: User,
) -> dict[str, Any]:
    db = _db(request)
    claimed_payment = False
    try:
        payment = _payment_for_refund(db, payment_id)
        # 内容指纹不含版本，响应丢失后的原请求重试不会被新的父版本拒绝。
        request_payload = body.model_dump(mode="json", exclude={"expected_version", "request_id"})
        if request_payload["space_ids"] is not None:
            request_payload["space_ids"] = sorted(set(request_payload["space_ids"]))
        request_key = f"refund:{payment.id}:{body.request_id}:"
        fingerprint = hashlib.sha256(json.dumps(
            request_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
        ).encode("utf-8")).hexdigest()
        origin_key = request_key + fingerprint
        existing = db.scalar(select(Record).where(
            Record.project_id == DEFAULT_PROJECT_ID, Record.origin_key.startswith(request_key),
        ))
        if existing is not None:
            if existing.origin_key != origin_key:
                raise HTTPException(status_code=409, detail="同一退款请求标识不能用于不同内容。")
            projections = serialize_records(db, [payment, existing])
            return {"payment": projections[payment.id], "refund": projections[existing.id]}
        # 删除后的请求仍保留幂等墓碑，防止迟到重试重新创建已删除的退款。
        previous = db.scalar(select(AuditEntry).where(
            AuditEntry.action == "create_refund",
            AuditEntry.after_json["request_key"].as_string() == request_key,
        ).limit(1))
        if previous is not None:
            message = ("该退款已被删除，请刷新后重新登记。"
                       if previous.after_json.get("origin_key") == origin_key
                       else "同一退款请求标识不能用于不同内容。")
            if previous.after_json.get("origin_key") == origin_key:
                raise HTTPException(status_code=409, detail={
                    "code": "refund_request_removed", "message": message,
                    "request_id": str(body.request_id),
                })
            raise HTTPException(status_code=409, detail=message)

        before = _record_json(db, payment)
        bump_record_version(db, payment, body.expected_version)
        claimed_payment = True
        if payment.status != "paid" or payment.archived_at is not None:
            raise HTTPException(status_code=422, detail="仅可为未隐藏的已出账付款登记退款。")
        refunded = payment_refund_totals(db, [payment.id]).get(payment.id, 0)
        if refunded + body.amount_minor > int(before.get("amount_minor") or 0):
            raise HTTPException(status_code=422, detail="退款金额不能超过该付款的剩余可退金额。")
        spaces = before["space_ids"]
        stage_id = before["stage_id"]
        if spaces and body.space_ids is not None and set(spaces) != set(body.space_ids):
            raise HTTPException(status_code=422, detail="退款沿用原付款的空间，仅缺失时可以补充。")
        if stage_id and body.stage_id is not None and stage_id != body.stage_id:
            raise HTTPException(
                status_code=422, detail="退款沿用原付款的装修阶段，仅缺失时可以补充。",
            )
        topics, _ = _refund_topics(db, payment.id)
        payload = {
            "record_type": "ledger", "ledger_kind": "refund", "direction": "refund",
            "status": "posted", "title": payment.title[:296] + "（退款）",
            "description": body.description, "amount_minor": body.amount_minor,
            "occurred_date": body.refund_date.isoformat(),
            "payment_date": body.refund_date.isoformat(), "payment_kind": "refund",
            "currency": before["currency"], "vendor_id": before["vendor_id"],
            "space_ids": spaces or (body.space_ids or []),
            "stage_id": stage_id or body.stage_id, "topic_ids": topics,
            "material_ids": before["material_ids"],
            "participant_ids": before["participant_ids"],
        }
        snapshot = {**payload, "refund_of_record_id": payment.id}
        source = SourceEntry(
            project_id=DEFAULT_PROJECT_ID, input_type="text",
            original_text=payload["title"] + "\n录入字段：\n" + json.dumps(
                snapshot, ensure_ascii=False, indent=2,
            ),
        )
        db.add(source)
        db.flush()
        log_audit(db, "create", "source_entries", source.id,
                  after={"input_type": "text", "original_text": source.original_text})
        parsed = RECORD_CREATE_ADAPTER.validate_python({
            **payload, "source_refs": [{"source_id": source.id}],
        })
        refund = _create_record_in_session(db, parsed, origin_key=origin_key)
        db.get(LedgerDetail, refund.id).refund_of_record_id = payment.id
        db.flush()
        log_audit(db, "create_refund", "records", refund.id, after={
            "request_key": request_key, "origin_key": origin_key,
            "refund_of_record_id": payment.id, "amount_minor": body.amount_minor,
        })
        projections = serialize_records(db, [payment, refund])
        log_audit(db, "update", "records", payment.id,
                  before=before, after=projections[payment.id])
        db.commit()
        return {"payment": projections[payment.id], "refund": projections[refund.id]}
    except HTTPException as exc:
        if claimed_payment and exc.status_code in {400, 422}:
            # 已核对请求标识并抢占付款版本，业务拒绝且回滚后才可明确告诉前端未保存。
            db.rollback()
            raise HTTPException(status_code=exc.status_code, detail={
                "code": "refund_not_saved",
                "message": (
                    exc.detail if isinstance(exc.detail, str) else "退款未保存，请检查填写内容。"
                ),
                "request_id": str(body.request_id),
            }) from exc
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="退款登记发生冲突，请核对最新付款后重试。",
        ) from exc
    finally:
        db.close()


@router.get("/sources/{source_id}/suggestions")
def get_local_suggestions(source_id: str, request: Request, user: User) -> dict[str, Any]:
    db = _db(request)
    try:
        source = db.get(SourceEntry, source_id)
        if source is None or source.project_id != DEFAULT_PROJECT_ID:
            raise _not_found("来源")
        bundle = suggest_from_text(source.id, source.original_text, source.captured_at)
        for suggestion in bundle["suggestions"]:
            origin_key = _source_origin_key("local", source, suggestion["key"])
            record = db.execute(
                select(Record).where(
                    Record.project_id == DEFAULT_PROJECT_ID,
                    Record.origin_key == origin_key,
                )
            ).scalar_one_or_none()
            suggestion["confirmed_record_id"] = record.id if record else None
        return bundle
    finally:
        db.close()


@router.post("/sources/{source_id}/suggestions/confirm")
def confirm_local_suggestions(
    source_id: str,
    request: Request,
    body: SuggestionConfirmRequest,
    user: User,
) -> dict[str, Any]:
    db = _db(request)
    try:
        source = db.get(SourceEntry, source_id)
        if source is None or source.project_id != DEFAULT_PROJECT_ID:
            raise _not_found("来源")
        bundle = suggest_from_text(source.id, source.original_text, source.captured_at)
        suggestion_map = {item["key"]: item for item in bundle["suggestions"]}
        selected_keys = [item.key for item in body.selections]
        if len(selected_keys) != len(set(selected_keys)):
            raise HTTPException(status_code=400, detail="不能重复选择同一条建议。")
        unknown = set(selected_keys) - suggestion_map.keys()
        if unknown:
            raise HTTPException(status_code=400, detail="建议已变化，请重新加载后确认。")

        # 先完成全部请求验证，再开始写入，确保字段错误不会留下半套记录。
        validated: list[tuple[SuggestionSelection, Any, str]] = []
        for selection in body.selections:
            canonical = suggestion_map[selection.key]
            payload = {**selection.payload}
            payload["record_type"] = canonical["record_type"]
            payload["source_refs"] = [
                {
                    "source_id": source.id,
                    "evidence_excerpt": canonical["evidence"],
                }
            ]
            normalize_measurement_role(payload)
            try:
                parsed = RECORD_CREATE_ADAPTER.validate_python(payload)
            except ValidationError as exc:
                raise HTTPException(
                    status_code=422,
                    detail=candidate_validation_message(exc),
                ) from exc
            validated.append(
                (selection, parsed, _source_origin_key("local", source, selection.key))
            )

        key_to_record: dict[str, Record] = {}
        created_keys: set[str] = set()
        for selection, parsed, origin_key in validated:
            existing = db.execute(
                select(Record).where(
                    Record.project_id == DEFAULT_PROJECT_ID,
                    Record.origin_key == origin_key,
                )
            ).scalar_one_or_none()
            if existing is not None:
                key_to_record[selection.key] = existing
                continue
            record = _create_record_in_session(db, parsed, origin_key=origin_key)
            key_to_record[selection.key] = record
            created_keys.add(selection.key)

        relation_results: list[dict[str, Any]] = []
        selected_set = set(selected_keys)
        for hint in bundle["relations"]:
            if hint["from_key"] not in selected_set or hint["to_key"] not in selected_set:
                continue
            from_record = key_to_record[hint["from_key"]]
            to_record = key_to_record[hint["to_key"]]
            from_id, to_id = _canonical_relation_ids(from_record.id, to_record.id)
            relation = db.execute(
                select(RecordRelation).where(
                    RecordRelation.from_record_id == from_id,
                    RecordRelation.to_record_id == to_id,
                    RecordRelation.relation_type == "relates_to",
                )
            ).scalar_one_or_none()
            if relation is None:
                relation = RecordRelation(
                    project_id=DEFAULT_PROJECT_ID,
                    from_record_id=from_id,
                    to_record_id=to_id,
                    relation_type="relates_to",
                )
                db.add(relation)
                bump_record_version(db, from_record)
                bump_record_version(db, to_record)
                db.flush()
                log_audit(
                    db,
                    "create",
                    "record_relations",
                    relation.id,
                    after={
                        "from_record_id": from_id,
                        "to_record_id": to_id,
                        "relation_type": "relates_to",
                    },
                )
            relation_results.append(
                {
                    "id": relation.id,
                    "from_record_id": relation.from_record_id,
                    "to_record_id": relation.to_record_id,
                    "relation_type": relation.relation_type,
                }
            )

        db.flush()
        records_result = [
            {
                "key": key,
                "created": key in created_keys,
                "record": _record_json(db, key_to_record[key]),
            }
            for key in selected_keys
        ]
        db.commit()
        return {"source_id": source.id, "records": records_result, "relations": relation_results}
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="建议确认发生冲突，请重新加载。") from exc
    finally:
        db.close()


@router.get("/records")
def list_records(
    request: Request,
    user: User,
    record_type: str | None = None,
    source_id: str | None = None,
    include_archived: bool = False,
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> list[dict[str, Any]]:
    db = _db(request)
    try:
        stmt = select(Record).where(Record.project_id == DEFAULT_PROJECT_ID)
        if record_type:
            stmt = stmt.where(Record.record_type == record_type)
        if not include_archived:
            stmt = stmt.where(Record.archived_at.is_(None))
        if source_id:
            stmt = stmt.join(record_sources).where(record_sources.c.source_id == source_id)
        rows = db.execute(
            stmt.order_by(Record.created_at.desc()).limit(limit).offset(offset)
        ).scalars()
        return [_record_json(db, row) for row in rows]
    finally:
        db.close()


def _get_record(db: Session, record_id: str) -> Record:
    record = db.get(Record, record_id)
    if record is None or record.project_id != DEFAULT_PROJECT_ID:
        raise _not_found("正式记录")
    return record


@router.get("/records/{record_id}")
def get_record(record_id: str, request: Request, user: User) -> dict[str, Any]:
    db = _db(request)
    try:
        record = _get_record(db, record_id)
        # 详情与核心视图复用同一投影，避免空间、材料名称只在部分页面可见。
        return serialize_records(db, [record])[record.id]
    finally:
        db.close()


@router.patch("/records/{record_id}")
def update_record(
    record_id: str, request: Request, body: RecordUpdate, user: User
) -> dict[str, Any]:
    db = _db(request)
    try:
        record = _get_record(db, record_id)
        if body.record_type != record.record_type:
            raise HTTPException(status_code=409, detail="记录类型创建后不可修改。")
        before = _record_json(db, record)
        payload = body.model_dump(exclude_unset=True)
        bump_record_version(db, record, payload.pop("expected_version"))
        refund_parent = None
        parent_before = None
        if record.record_type == "ledger":
            refund_parent = _validate_refund_update(db, record, before, payload)
            if refund_parent is not None:
                parent_before = _record_json(db, refund_parent)
                parent_before["version"] -= 1
        if record.record_type == "issue":
            previous_status = before.get("status")
            next_status = payload.get("status", previous_status)
            if next_status == "done":
                actual_result = payload.get("actual_result", before.get("actual_result"))
                if not str(actual_result or "").strip():
                    raise HTTPException(status_code=422, detail="问题完成时必须填写实际处理结果。")
                if payload.get("completed_at", before.get("completed_at")) is None:
                    payload["completed_at"] = _today()
            else:
                if payload.get("completed_at") is not None:
                    raise HTTPException(
                        status_code=422,
                        detail="问题只有在已完成状态下才能填写实际完成日期。",
                    )
                if previous_status == "done" and "completed_at" not in payload:
                    payload["completed_at"] = None
        validation_payload = {**before, **payload}
        if record.record_type == "ledger":
            kind = str(validation_payload.get("ledger_kind") or "")
            if kind not in LEDGER_DIRECTION_BY_KIND:
                raise HTTPException(status_code=422, detail="账目类型不合法。")
            if validation_payload.get("direction") != LEDGER_DIRECTION_BY_KIND[kind]:
                raise HTTPException(status_code=422, detail="账目类型与收支方向不一致。")
            if validation_payload.get("status") not in valid_statuses_for_ledger_kind(kind):
                raise HTTPException(status_code=422, detail="账目状态与账目类型不一致。")
            if not validation_payload.get("vendor_id"):
                raise HTTPException(status_code=422, detail="资金流水必须选择交易对象（商家）。")
            # 更新也必须保持流水完整，不能将已有金额或款项性质清空。
            if validation_payload.get("amount_minor") is None:
                raise HTTPException(status_code=422, detail="资金流水必须填写金额。")
            if not str(validation_payload.get("payment_kind") or "").strip():
                raise HTTPException(status_code=422, detail="资金流水必须填写款项性质。")
        if record.record_type == "issue" and validation_payload.get("severity") not in {
            "low", "medium", "high"
        }:
            raise HTTPException(status_code=422, detail="问题必须选择低、中或高严重程度。")
        _validate_record_refs(db, validation_payload)
        for key in COMMON_FIELDS & payload.keys():
            setattr(record, key, payload[key])
        record.updated_at = _now()
        detail = db.get(DETAIL_MODELS[record.record_type], record.id)
        for key, value in _detail_values(record.record_type, payload).items():
            setattr(detail, key, value)
        _replace_associations(db, record.id, payload)
        _replace_record_relations(db, record.id, payload)
        if record.record_type == "measurement" and "values" in payload:
            _replace_measurements(db, record.id, payload["values"])
        if "topic_ids" in payload:
            replace_record_topics(db, record, payload["topic_ids"])
        if record.record_type == "issue":
            log_issue_status(
                db, record, before["status"], before.get("actual_result"),
                before.get("completed_at"),
            )
        db.flush()
        after = _record_json(db, record)
        log_audit(db, "update", "records", record.id, before=before, after=after)
        if refund_parent is not None:
            log_audit(db, "update", "records", refund_parent.id,
                      before=parent_before, after=_record_json(db, refund_parent))
        db.commit()
        return after
    finally:
        db.close()


def _release_candidate_record(db: Session, record_id: str) -> None:
    """删除正式记录后释放候选引用，避免界面继续误报“已确认”。"""
    bundles = db.scalars(select(CandidateBundle)).all()
    for bundle in bundles:
        content = copy.deepcopy(bundle.bundle_json)
        changed = False
        for candidate in content.get("suggestions", []):
            if candidate.get("confirmed_record_id") != record_id:
                continue
            candidate["confirmed_record_id"] = None
            candidate["review_state"] = "active"
            candidate["deferred_at"] = None
            changed = True
        if not changed:
            continue
        if bundle.status != "superseded":
            rows = content.get("suggestions", [])
            confirmed_count = sum(
                item.get("review_state") == "confirmed" for item in rows
            )
            bundle.status = (
                "confirmed"
                if rows and confirmed_count == len(rows)
                else "partially_confirmed" if confirmed_count else "pending"
            )
        bundle.bundle_json = content
        bundle.version += 1
        bundle.updated_at = _now()
        flag_modified(bundle, "bundle_json")
        log_audit(
            db,
            "update",
            "candidate_bundles",
            bundle.id,
            after={"status": bundle.status, "version": bundle.version},
        )


@router.delete("/records/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_record(record_id: str, request: Request, user: User,
                  expected_version: int = Query(ge=1)) -> None:
    db = _db(request)
    try:
        record = _get_record(db, record_id)
        before = _record_json(db, record)
        bump_record_version(db, record, expected_version)
        if _has_linked_refunds(db, record.id):
            raise HTTPException(status_code=409, detail="请先删除关联退款，再删除原付款。")
        refund_parent = _refund_parent(db, record)
        relations = db.scalars(
            select(RecordRelation).where(
                (RecordRelation.from_record_id == record.id)
                | (RecordRelation.to_record_id == record.id)
            )
        ).all()
        for relation in relations:
            other_id = (relation.to_record_id if relation.from_record_id == record.id
                        else relation.from_record_id)
            bump_record_version(db, _get_record(db, other_id))
            log_audit(
                db,
                "delete",
                "record_relations",
                relation.id,
                before={
                    "from_record_id": relation.from_record_id,
                    "to_record_id": relation.to_record_id,
                    "relation_type": relation.relation_type,
                },
            )
            db.delete(relation)
        _release_candidate_record(db, record.id)
        db.delete(record)
        log_audit(db, "delete", "records", record.id, before=before)
        if refund_parent is not None:
            # 先落库删除详情，再读取父投影，保证审计中的额度已经释放。
            db.flush()
            log_audit(db, "update", "records", refund_parent.id,
                      after=_record_json(db, refund_parent))
        db.commit()
    finally:
        db.close()


def _set_archived(record_id: str, request: Request, archived: bool,
                  expected_version: int) -> dict[str, Any]:
    db = _db(request)
    try:
        record = _get_record(db, record_id)
        before = _record_json(db, record)
        bump_record_version(db, record, expected_version)
        detail = db.get(LedgerDetail, record.id) if record.record_type == "ledger" else None
        if archived and ((detail is not None and detail.refund_of_record_id is not None)
                         or _has_linked_refunds(db, record.id)):
            raise HTTPException(
                status_code=409, detail="关联付款与退款不能单独隐藏，请通过作废退款处理。",
            )
        record.archived_at = _now() if archived else None
        record.updated_at = _now()
        after = _record_json(db, record)
        action = "archive" if archived else "restore"
        log_audit(db, action, "records", record.id, before=before, after=after)
        db.commit()
        return after
    finally:
        db.close()


@router.post("/records/{record_id}/archive")
def archive_record(record_id: str, request: Request, user: User,
                   expected_version: int = Query(ge=1)) -> dict[str, Any]:
    return _set_archived(record_id, request, True, expected_version)


@router.post("/records/{record_id}/restore")
def restore_record(record_id: str, request: Request, user: User,
                   expected_version: int = Query(ge=1)) -> dict[str, Any]:
    return _set_archived(record_id, request, False, expected_version)


@router.post("/records/{record_id}/source-reviews/{source_id}")
def review_record_source(
    record_id: str,
    source_id: str,
    request: Request,
    user: User,
) -> dict[str, Any]:
    db = _db(request)
    try:
        record = _get_record(db, record_id)
        source = db.get(SourceEntry, source_id)
        if source is None or source.project_id != DEFAULT_PROJECT_ID:
            raise _not_found("来源")
        row = db.execute(
            select(record_sources.c.source_revision).where(
                record_sources.c.record_id == record.id,
                record_sources.c.source_id == source.id,
            )
        ).one_or_none()
        if row is None:
            raise HTTPException(status_code=404, detail="正式记录未关联该来源。")
        previous_revision = row.source_revision
        if previous_revision < source.revision:
            bump_record_version(db, record)
            db.execute(
                update(record_sources)
                .where(
                    record_sources.c.record_id == record.id,
                    record_sources.c.source_id == source.id,
                )
                .values(source_revision=source.revision)
            )
            log_audit(
                db,
                "review_source",
                "records",
                record.id,
                before={"source_id": source.id, "source_revision": previous_revision},
                after={"source_id": source.id, "source_revision": source.revision},
            )
            db.commit()
        return _record_json(db, record)
    finally:
        db.close()


@router.get("/record-relations")
def list_relations(
    request: Request, user: User, record_id: str | None = None
) -> list[dict[str, Any]]:
    db = _db(request)
    try:
        stmt = select(RecordRelation).where(RecordRelation.project_id == DEFAULT_PROJECT_ID)
        if record_id:
            stmt = stmt.where(
                (RecordRelation.from_record_id == record_id)
                | (RecordRelation.to_record_id == record_id)
            )
        rows = db.execute(stmt.order_by(RecordRelation.created_at)).scalars()
        return [
            {
                "id": row.id,
                "from_record_id": row.from_record_id,
                "to_record_id": row.to_record_id,
                "relation_type": row.relation_type,
            }
            for row in rows
        ]
    finally:
        db.close()


@router.post("/record-relations", status_code=201)
def create_relation(request: Request, body: RelationInput, user: User) -> dict[str, Any]:
    db = _db(request)
    try:
        from_record = _get_record(db, body.from_record_id)
        to_record = _get_record(db, body.to_record_id)
        if from_record.project_id != to_record.project_id:
            raise HTTPException(status_code=400, detail="记录关系不能跨项目。")
        from_id, to_id = _canonical_relation_ids(from_record.id, to_record.id)
        relation = RecordRelation(
            project_id=DEFAULT_PROJECT_ID,
            from_record_id=from_id,
            to_record_id=to_id,
            relation_type="relates_to",
        )
        db.add(relation)
        bump_record_version(db, from_record)
        if from_record.id != to_record.id:
            bump_record_version(db, to_record)
        db.flush()
        result = {
            "id": relation.id,
            "from_record_id": relation.from_record_id,
            "to_record_id": relation.to_record_id,
            "relation_type": "relates_to",
        }
        log_audit(db, "create", "record_relations", relation.id, after=result)
        db.commit()
        return result
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="关系重复或不能关联自身。") from exc
    finally:
        db.close()


@router.delete("/record-relations/{relation_id}", status_code=204)
def delete_relation(relation_id: str, request: Request, user: User) -> None:
    db = _db(request)
    try:
        relation = db.get(RecordRelation, relation_id)
        if relation is None or relation.project_id != DEFAULT_PROJECT_ID:
            raise _not_found("记录关系")
        before = {
            "from_record_id": relation.from_record_id,
            "to_record_id": relation.to_record_id,
            "relation_type": relation.relation_type,
        }
        for record_id in {relation.from_record_id, relation.to_record_id}:
            bump_record_version(db, _get_record(db, record_id))
        db.delete(relation)
        log_audit(db, "delete", "record_relations", relation.id, before=before)
        db.commit()
    finally:
        db.close()
