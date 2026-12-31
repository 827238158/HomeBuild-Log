from __future__ import annotations

import json
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import httpx
from pydantic import BaseModel, Field

from app.core.config import AIProviderConfig

PROMPT_VERSION = "text-extraction-v3"

_PROMPT_PATH = Path(__file__).resolve().parent / "prompts" / "extraction.txt"
SYSTEM_PROMPT = _PROMPT_PATH.read_text(encoding="utf-8")


def model_json(content: str) -> str:
    if not isinstance(content, str):
        raise ValueError("缺少文本响应")
    cleaned = content.strip()
    if cleaned.startswith("```") and cleaned.endswith("```"):
        cleaned = cleaned[3:-3].strip()
        if cleaned[:4].lower() == "json":
            cleaned = cleaned[4:].lstrip()
    # MiMo 偶尔在完整对象后多写一个冒号。只移除这一处，仍由模型严格校验全文。
    if cleaned.endswith(":") and cleaned[:-1].rstrip().endswith("}"):
        return cleaned[:-1].rstrip()
    return cleaned


def request_mimo_json(
    provider: AIProviderConfig,
    client: httpx.Client,
    messages: list[dict[str, str]],
    *,
    timeout: float,
    max_completion_tokens: int = 1024,
) -> str:
    headers = (
        {"api-key": provider.api_key}
        if provider.auth_style == "api-key"
        else {"Authorization": f"Bearer {provider.api_key}"}
    )
    response = client.post(
        f"{provider.base_url}/chat/completions",
        headers=headers,
        json={
            "model": provider.model,
            "messages": messages,
            "stream": False,
            "temperature": 0,
            "thinking": {"type": "disabled"},
            "max_completion_tokens": max_completion_tokens,
            "response_format": {"type": "json_object"},
        },
        timeout=httpx.Timeout(timeout),
    )
    response.raise_for_status()
    return model_json(response.json()["choices"][0]["message"]["content"])


def ai_failure(exc: Exception) -> tuple[str, str]:
    # 不透传供应商正文、请求地址及异常字符串，避免泄露凭据或原始记录。
    if isinstance(exc, httpx.TimeoutException):
        return "AI_TIMEOUT", "模型响应超时，请稍后重试或缩短输入。"
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        message = {
            400: "请求参数被拒绝，请检查模型配置和输入长度。",
            401: "身份验证失败，请检查 API Key 是否有效。",
            402: "计费请求被拒绝，请检查账户余额和可用额度。",
            403: "访问被拒绝，请检查账户和模型调用权限。",
            404: "接口或模型不存在，请检查服务地址和模型名称。",
            413: "输入过长，请缩短内容后重试。",
            422: "输入或模型参数不符合要求，请检查后重试。",
            429: "请求受限，请稍后重试并检查调用额度。",
        }.get(status, "服务暂时异常，请稍后重试。" if status >= 500 else "请求被拒绝，请检查配置。")
        return f"AI_HTTP_{status}", f"{message}（HTTP {status}）"
    if isinstance(exc, httpx.RequestError):
        return "AI_NETWORK_ERROR", "无法连接模型服务或连接中断，请检查服务器网络。"
    return "AI_INVALID_RESPONSE", "模型返回内容不完整或格式不符合要求，请重试或切换模型。"


class AICandidate(BaseModel):
    ref: str = Field(min_length=1, max_length=80)
    record_type: Literal[
        "event",
        "ledger",
        "issue",
        "measurement",
        "decision",
        "research",
    ]
    summary: str = Field(min_length=1, max_length=500)
    # 兼容旧模型响应；新候选只需关联来源，不再要求生成摘录。
    evidence: str = ""
    certainty: Literal["explicit", "inferred", "calculated", "uncertain", "missing"]
    payload: dict[str, Any]
    missing_fields: list[str] = []


class AIRelation(BaseModel):
    from_ref: str
    to_ref: str
    relation_type: Literal["relates_to"] = "relates_to"


class AIExtractionDraft(BaseModel):
    suggestions: list[AICandidate] = []
    relations: list[AIRelation] = []
    warnings: list[str] = []


@dataclass(frozen=True)
class AIAdapterResult:
    draft: AIExtractionDraft
    prompt_text: str
    raw_response: str
    duration_ms: int
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None


class AIAdapterFailure(Exception):
    """携带可安全落库的供应商失败上下文，不包含 API Key。"""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        prompt_text: str,
        raw_response: str | None = None,
        duration_ms: int = 0,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.prompt_text = prompt_text
        self.raw_response = raw_response
        self.duration_ms = duration_ms


class AIAdapter(ABC):
    @abstractmethod
    def extract_from_text(
        self,
        text: str,
        timeout_seconds: float,
        *,
        reference_date: str | None = None,
        timezone: str = "Asia/Shanghai",
    ) -> AIAdapterResult:
        """从单条原始文字生成统一候选草稿。"""


class OpenAICompatibleAdapter(AIAdapter):
    def __init__(
        self,
        provider: AIProviderConfig,
        *,
        temperature: float,
        client: httpx.Client,
    ) -> None:
        self.provider = provider
        self.temperature = temperature
        self.client = client

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.provider.auth_style == "api-key":
            headers["api-key"] = self.provider.api_key
        else:
            headers["Authorization"] = f"Bearer {self.provider.api_key}"
        return headers

    def extract_from_text(
        self,
        text: str,
        timeout_seconds: float,
        *,
        reference_date: str | None = None,
        timezone: str = "Asia/Shanghai",
    ) -> AIAdapterResult:
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"参考日期：{reference_date or '未知'}\n时区：{timezone}\n原始文字：{text}"
                ),
            },
        ]
        prompt_text = json.dumps(
            {"prompt_version": PROMPT_VERSION, "messages": messages},
            ensure_ascii=False,
        )
        payload: dict[str, Any] = {
            "model": self.provider.model,
            "messages": messages,
            "temperature": self.temperature,
            "stream": False,
            "response_format": {"type": "json_object"},
        }
        if self.provider.name == "deepseek":
            # 结构化提取不需要思考链，关闭后可减少延迟和不必要输出。
            payload["thinking"] = {"type": "disabled"}

        started = time.monotonic()
        raw_response: str | None = None
        try:
            remaining = max(0.1, timeout_seconds)
            timeout = httpx.Timeout(
                remaining,
                connect=min(5.0, remaining),
                pool=min(5.0, remaining),
            )
            response = self.client.post(
                f"{self.provider.base_url}/chat/completions",
                headers=self._headers(),
                json=payload,
                timeout=timeout,
            )
            raw_response = response.text
            response.raise_for_status()
            response_json = response.json()
            content = response_json["choices"][0]["message"]["content"]
            draft = AIExtractionDraft.model_validate_json(model_json(content))
            usage = response_json.get("usage") or {}
            if not isinstance(usage, dict):
                raise ValueError("用量格式无效")
            duration_ms = round((time.monotonic() - started) * 1000)
            return AIAdapterResult(
                draft=draft,
                prompt_text=prompt_text,
                raw_response=raw_response,
                duration_ms=duration_ms,
                prompt_tokens=usage.get("prompt_tokens"),
                completion_tokens=usage.get("completion_tokens"),
                total_tokens=usage.get("total_tokens"),
            )
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
            code, message = ai_failure(exc)
            raise AIAdapterFailure(
                code,
                message,
                prompt_text=prompt_text,
                raw_response=raw_response,
                duration_ms=round((time.monotonic() - started) * 1000),
            ) from exc
