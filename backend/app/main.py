from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response
from starlette.staticfiles import StaticFiles

from app.api.analytics import router as analytics_router
from app.api.audit import router as audit_router
from app.api.auth import router as auth_router
from app.api.domain import router as domain_router
from app.api.extractions import router as extractions_router
from app.api.health import router as health_router
from app.api.pitfalls import router as pitfalls_router
from app.api.qq_bot import BotService
from app.api.qq_bot import router as qq_bot_router
from app.api.research import router as research_router
from app.api.reviews import router as reviews_router
from app.api.sources import router as sources_router
from app.api.topics import router as topics_router
from app.api.transcriptions import router as transcriptions_router
from app.api.views import router as views_router
from app.api.weekly_todos import router as weekly_todos_router
from app.core.config import SecretsConfig
from app.core.paths import PROJECT_ROOT, StoragePaths, ensure_storage_directories, get_storage_paths
from app.db import create_database_engine, create_session_factory
from app.health import HealthChecker, RuntimeHealthChecker
from app.qq_bot_store import STATE_FILENAME, BotStore
from app.qq_conversation import History, QuestionRoute, route_question
from app.qq_ledger import conversational_ledger_reply
from app.qq_todos import TodoChangePlan, TodoClarification, todo_reply

# 无需认证即可访问的路径前缀
_PUBLIC_PREFIXES = ("/api/v1/health", "/api/v1/auth", "/openapi.json", "/docs", "/redoc")


class _SinglePageApplicationFiles(StaticFiles):
    """提供 Vite 产物，并为前端页面路由回退到 index.html。"""

    async def get_response(self, path: str, scope: dict) -> Response:
        try:
            response = await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            if exc.status_code != 404:
                raise
            response = Response(status_code=404)
        if response.status_code != 404:
            return response

        # 未知 API 和缺失的带扩展名资源必须保持 404，避免返回 HTML 干扰调用方。
        # 挂载后的 path 可能不含 api/ 前缀，完整请求路径仍必须按 API 处理。
        if scope.get("path", "").startswith("/api/") or Path(path).suffix:
            return response
        return await super().get_response("index.html", scope)


class _AuthMiddleware(BaseHTTPMiddleware):
    """全局认证中间件：拦截 API 请求，验证 Bearer Token。"""

    async def dispatch(self, request: Request, call_next):
        # 跳过公开路径
        path = request.url.path
        if any(path.startswith(prefix) for prefix in _PUBLIC_PREFIXES):
            return await call_next(request)

        # 只拦截 API 路径；静态文件、根路径等放行
        if not path.startswith("/api/"):
            return await call_next(request)

        from app.auth import InvalidTokenError, TokenExpiredError, decode_token

        secrets: SecretsConfig = request.app.state.secrets
        auth_header = request.headers.get("Authorization", "")

        if not auth_header.startswith("Bearer "):
            return JSONResponse(
                status_code=401,
                content={"detail": "请先登录。", "code": "UNAUTHORIZED", "retryable": False},
            )

        token = auth_header[7:]
        try:
            decode_token(token, secrets)
        except TokenExpiredError as exc:
            return JSONResponse(
                status_code=401,
                content={"detail": str(exc), "code": "TOKEN_EXPIRED", "retryable": False},
            )
        except InvalidTokenError as exc:
            return JSONResponse(
                status_code=401,
                content={"detail": str(exc), "code": "INVALID_TOKEN", "retryable": False},
            )

        return await call_next(request)


def create_app(
    *,
    storage_paths: StoragePaths | None = None,
    health_checker: HealthChecker | None = None,
    secrets: SecretsConfig | None = None,
    static_directory: Path | None = None,
) -> FastAPI:
    paths = storage_paths or get_storage_paths()
    secrets_config = secrets or SecretsConfig(paths.config)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # 启动时只初始化基础目录；数据库结构始终由 Alembic 管理。
        ensure_storage_directories(paths)
        secrets_config.ensure_initialized()
        engine = create_database_engine(paths.database_file)
        app.state.secrets = secrets_config
        app.state.health_checker = health_checker or RuntimeHealthChecker(engine, paths)
        app.state.engine = engine
        app.state.storage_paths = paths
        # 共享连接池由应用生命周期统一释放；测试可替换 transport/client。
        # 不继承系统代理，避免缺少可选 SOCKS 依赖时阻断本地服务启动。
        app.state.ai_http_client = httpx.Client(trust_env=False)
        bot_store = BotStore(paths.config / STATE_FILENAME)
        bot_store.initialize()
        session_factory = create_session_factory(engine)

        def route_qq_question(question: str, history: History) -> QuestionRoute:
            return route_question(
                secrets_config.get_ai_config(), app.state.ai_http_client, question, history,
            )

        def lookup_ledger(question: str, history: History) -> str:
            return conversational_ledger_reply(
                session_factory, secrets_config.get_ai_config(), app.state.ai_http_client, question,
                history=history,
            )

        def change_weekly_todo(
            command: str, request_key: str, active: Callable[[], bool], history: History,
            pending: TodoChangePlan | None, clarification_only: bool,
        ) -> list[str] | TodoClarification:
            return todo_reply(
                session_factory, secrets_config.get_ai_config(), app.state.ai_http_client,
                command, request_key, active, history=history, pending=pending,
                clarification_only=clarification_only,
            )

        bot = BotService(
            bot_store, paths.database_file,
            ledger_reply=lookup_ledger,
            todo_reply=change_weekly_todo,
            route_question=route_qq_question,
        )
        app.state.qq_bot = bot
        bot.commands.refresh()
        push_task = asyncio.create_task(bot.run_schedule())
        try:
            yield
        finally:
            bot.cancel_binding()
            bot.commands.stop()
            push_task.cancel()
            tasks = [push_task]
            if bot.commands.task:
                tasks.append(bot.commands.task)
            if bot.task:
                tasks.append(bot.task)
            await asyncio.gather(*tasks, return_exceptions=True)
            app.state.ai_http_client.close()
            engine.dispose()

    application = FastAPI(title="HomeBuild Log API", version="0.1.0", lifespan=lifespan)
    application.add_middleware(_AuthMiddleware)
    application.include_router(health_router, prefix="/api/v1")
    application.include_router(auth_router, prefix="/api/v1")
    application.include_router(sources_router, prefix="/api/v1")
    application.include_router(audit_router, prefix="/api/v1")
    # 固定路径的分析接口必须先于 /records/{record_id} 注册。
    application.include_router(analytics_router, prefix="/api/v1")
    application.include_router(pitfalls_router, prefix="/api/v1")
    application.include_router(research_router, prefix="/api/v1")
    application.include_router(reviews_router, prefix="/api/v1")
    application.include_router(domain_router, prefix="/api/v1")
    application.include_router(topics_router, prefix="/api/v1")
    application.include_router(extractions_router, prefix="/api/v1")
    application.include_router(transcriptions_router, prefix="/api/v1")
    application.include_router(views_router, prefix="/api/v1")
    application.include_router(weekly_todos_router, prefix="/api/v1")
    application.include_router(qq_bot_router, prefix="/api/v1")
    frontend_directory = static_directory or PROJECT_ROOT / "frontend" / "dist"
    if frontend_directory.is_dir():
        # 所有 API 路由均已注册，根挂载仅接管页面和静态资源。
        application.mount(
            "/",
            _SinglePageApplicationFiles(directory=frontend_directory, html=True),
            name="frontend",
        )
    return application


app = create_app()
