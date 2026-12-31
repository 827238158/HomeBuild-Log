import datetime as dt
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import case, delete, literal, select, update
from sqlalchemy.orm import Session

from app.api.dependencies import User, open_session
from app.db_types import UTCDateTime
from app.models import WeeklyTodo

router = APIRouter(prefix="/weekly-todos", tags=["weekly-todos"])
TodoText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
BEIJING = ZoneInfo("Asia/Shanghai")


class NewTodo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    date: dt.date
    text: TodoText


class TodoRow(NewTodo):
    id: str
    done: bool
    version: int
    completed_at: dt.datetime | None


class Changes(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(gt=0, strict=True)
    date: dt.date | None = None
    text: TodoText | None = None
    done: bool | None = Field(default=None, strict=True)
    completed_date: dt.date | None = None


@router.get("")
def list_week(request: Request, user: User, start: dt.date) -> list[TodoRow]:
    end = dt.date.fromordinal(min(start.toordinal() + 6, dt.date.max.toordinal()))
    with open_session(request) as db:
        rows = db.scalars(
            select(WeeklyTodo)
            .where(WeeklyTodo.date.between(start, end))
            .order_by(WeeklyTodo.date, WeeklyTodo.created_at, WeeklyTodo.id)
        )
        return [TodoRow.model_validate(row, from_attributes=True) for row in rows]


@router.post("", status_code=201)
def create_todo(request: Request, user: User, body: NewTodo) -> TodoRow:
    with open_session(request) as db, db.begin():
        return insert_todo(db, body)


def insert_todo(db: Session, body: NewTodo, *, completed_at: dt.datetime | None = None) -> TodoRow:
    row = WeeklyTodo(**body.model_dump(), done=completed_at is not None, completed_at=completed_at)
    db.add(row)
    db.flush()
    return TodoRow.model_validate(row, from_attributes=True)


def _failed_write(db: Session, todo_id: str) -> None:
    if db.get(WeeklyTodo, todo_id) is None:
        raise HTTPException(404, "待办已删除。")
    raise HTTPException(409, "待办已在其他页面修改，请刷新后重试。")


@router.patch("/{todo_id}")
def change_todo(request: Request, user: User, todo_id: str, body: Changes) -> TodoRow:
    with open_session(request) as db, db.begin():
        return update_todo(db, todo_id, body)


def update_todo(
    db: Session, todo_id: str, body: Changes, *, now: dt.datetime | None = None,
) -> TodoRow:
    values = body.model_dump(exclude_unset=True, exclude={"version"})
    if not values or None in values.values():
        raise HTTPException(422, "请填写要修改的待办内容、日期或完成状态。")
    completed_date = values.pop("completed_date", None)
    done = values.get("done")
    now = now or dt.datetime.now(dt.UTC)
    if completed_date is not None:
        if completed_date == dt.date.min or completed_date > now.astimezone(BEIJING).date():
            raise HTTPException(422, "请选择有效的完成日期，完成日期不能晚于今天。")
        if done is False:
            raise HTTPException(422, "未完成的待办不能设置完成日期。")
        # 手动只选择日期，按北京时间当天零点保存，供周汇总归档。
        values["completed_at"] = dt.datetime.combine(completed_date, dt.time.min, BEIJING)
    if done is True and completed_date is None:
        # 仅首次勾选记录完成时间，保留旧已完成事项的未知时间。
        completed_now = literal(now, type_=UTCDateTime())
        values["completed_at"] = case(
            (WeeklyTodo.done.is_(False), completed_now),
            else_=WeeklyTodo.completed_at,
        )
    elif done is False:
        values["completed_at"] = None
    # 在同一条写入语句校验版本，避免多设备编辑互相覆盖。
    statement = update(WeeklyTodo).where(
        WeeklyTodo.id == todo_id, WeeklyTodo.version == body.version,
    )
    if completed_date is not None and done is not True:
        statement = statement.where(WeeklyTodo.done.is_(True))
    row = db.scalar(
        statement.values(**values, version=WeeklyTodo.version + 1).returning(WeeklyTodo)
    )
    if row is None:
        if completed_date is not None:
            current = db.get(WeeklyTodo, todo_id)
            if current is not None and current.version == body.version and not current.done:
                raise HTTPException(422, "未完成的待办不能设置完成日期。")
        _failed_write(db, todo_id)
    return TodoRow.model_validate(row, from_attributes=True)


@router.delete("/{todo_id}", status_code=204)
def remove_todo(request: Request, user: User, todo_id: str, version: Annotated[int, Query(gt=0)]):
    with open_session(request) as db, db.begin():
        result = db.execute(
            delete(WeeklyTodo).where(WeeklyTodo.id == todo_id, WeeklyTodo.version == version)
        )
        if result.rowcount == 0:
            _failed_write(db, todo_id)
