from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.auth import CurrentUser, require_user
from app.db import create_session_factory

User = Annotated[CurrentUser, Depends(require_user)]


def open_session(request: Request) -> Session:
    """调用方管理事务并在请求结束时关闭会话。"""
    return create_session_factory(request.app.state.engine)()
