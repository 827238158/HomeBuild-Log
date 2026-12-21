import datetime as dt
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import case, delete, literal, select, update
from sqlalchemy.orm import Session

from app.api.domain import User, _db
from app.db_types import UTCDateTime
from app.models import WeeklyTodo

router = APIRouter(prefix="/weekly-todos", tags=["weekly-todos"])
TodoText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class NewTodo(BaseModel):
    model_config = ConfigDict(extra="forbid")
    date: dt.date
    text: TodoText


class TodoRow(NewTodo):
    id: str
    done: bool
    version: int


class Changes(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(gt=0, strict=True)
    date: dt.date | None = None
    text: TodoText | None = None
    done: bool | None = Field(default=None, strict=True)


@router.get("")
def list_week(request: Request, user: User, start: dt.date) -> list[TodoRow]:
    end = dt.date.fromordinal(min(start.toordinal() + 6, dt.date.max.toordinal()))
    with _db(request) as db:
        rows = db.scalars(
            select(WeeklyTodo)
            .where(WeeklyTodo.date.between(start, end))
            .order_by(WeeklyTodo.date, WeeklyTodo.created_at, WeeklyTodo.id)
        )
        return [TodoRow.model_validate(row, from_attributes=True) for row in rows]


@router.post("", status_code=201)
def create_todo(request: Request, user: User, body: NewTodo) -> TodoRow:
    with _db(request) as db, db.begin():
        row = WeeklyTodo(**body.model_dump())
        db.add(row)
        db.flush()
        return TodoRow.model_validate(row, from_attributes=True)


def _failed_write(db: Session, todo_id: str) -> None:
    if db.get(WeeklyTodo, todo_id) is None:
        raise HTTPException(404, "待办已删除。")
    raise HTTPException(409, "待办已在其他页面修改，请刷新后重试。")


@router.patch("/{todo_id}")
def change_todo(request: Request, user: User, todo_id: str, body: Changes) -> TodoRow:
    values = body.model_dump(exclude_unset=True, exclude={"version"})
    if not values or None in values.values():
        raise HTTPException(422, "请填写要修改的待办内容、日期或完成状态。")
    with _db(request) as db, db.begin():
        if values.get("done") is True:
            # 仅首次勾选记录完成时间，保留旧已完成事项的未知时间。
            completed_now = literal(dt.datetime.now(dt.UTC), type_=UTCDateTime())
            values["completed_at"] = case(
                (WeeklyTodo.done.is_(False), completed_now),
                else_=WeeklyTodo.completed_at,
            )
        elif values.get("done") is False:
            values["completed_at"] = None
        # 在同一条写入语句校验版本，避免多设备编辑互相覆盖。
        row = db.scalar(
            update(WeeklyTodo)
            .where(WeeklyTodo.id == todo_id, WeeklyTodo.version == body.version)
            .values(**values, version=WeeklyTodo.version + 1)
            .returning(WeeklyTodo)
        )
        if row is None:
            _failed_write(db, todo_id)
        return TodoRow.model_validate(row, from_attributes=True)


@router.delete("/{todo_id}", status_code=204)
def remove_todo(request: Request, user: User, todo_id: str, version: Annotated[int, Query(gt=0)]):
    with _db(request) as db, db.begin():
        result = db.execute(
            delete(WeeklyTodo).where(WeeklyTodo.id == todo_id, WeeklyTodo.version == version)
        )
        if result.rowcount == 0:
            _failed_write(db, todo_id)
