from __future__ import annotations

import base64
import io
import struct
import time
import wave
from pathlib import Path
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, UploadFile, status

from app.ai_adapter import ai_failure
from app.auth import CurrentUser, require_user

router = APIRouter(tags=["transcriptions"])
User = Annotated[CurrentUser, Depends(require_user)]

MAX_AUDIO_BYTES = 8 * 1024 * 1024
MAX_AUDIO_SECONDS = 180
TRANSCRIPTION_TIMEOUT_SECONDS = 120.0
TRANSCRIPTION_MODEL = "mimo-v2.6-pro"
MIN_AUDIO_RMS = 0.001
MIN_ACTIVE_SAMPLES = 1_920
NO_AUDIO_MESSAGE = "未检测到有效声音，请靠近麦克风重新录制。"
TRANSCRIPTION_PROMPT = (
    Path(__file__).resolve().parent.parent / "prompts" / "transcription.txt"
).read_text(encoding="utf-8").strip()


def _validate_audio(content: bytes) -> bytes:
    if not content or len(content) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="录音不能为空，且不能超过 8 MB。")
    try:
        with wave.open(io.BytesIO(content), "rb") as audio:
            # 浏览器录音统一编码为单声道 16 kHz、16 位 PCM WAV。
            if (
                audio.getnchannels() != 1
                or audio.getsampwidth() != 2
                or audio.getframerate() != 16_000
                or audio.getcomptype() != "NONE"
            ):
                raise ValueError("不支持的 WAV 参数")
            frames = audio.getnframes()
            if frames == 0:
                raise ValueError("空音频")
            if frames > MAX_AUDIO_SECONDS * audio.getframerate():
                raise HTTPException(status_code=413, detail="录音不能超过 3 分钟。")
            pcm = audio.readframes(frames)
            if len(pcm) != frames * audio.getsampwidth():
                raise ValueError("音频数据不完整")
    except (wave.Error, EOFError, ValueError) as exc:
        raise HTTPException(status_code=415, detail="录音格式无效，请重新录制。") from exc
    return pcm


def _has_effective_audio(pcm: bytes) -> bool:
    active_samples = 0
    # 按 20ms 分窗去除直流偏移，累计至少 120ms 的有效能量；这不是人声识别。
    for offset in range(0, len(pcm), 640):
        window = pcm[offset:offset + 640]
        samples = [sample[0] / 32768 for sample in struct.iter_unpack("<h", window)]
        mean = sum(samples) / len(samples)
        variance = sum((sample - mean) ** 2 for sample in samples) / len(samples)
        if variance >= MIN_AUDIO_RMS ** 2:
            active_samples += len(samples)
            if active_samples >= MIN_ACTIVE_SAMPLES:
                return True
    return False


@router.post("/transcriptions")
def transcribe_audio(request: Request, file: UploadFile, user: User) -> dict[str, str | int]:
    if file.content_type not in {"audio/wav", "audio/wave", "audio/x-wav"}:
        raise HTTPException(status_code=415, detail="仅支持 WAV 录音。")

    # 限量读取，避免不受控的上传占用内存；不将音频写入持久化目录。
    content = file.file.read(MAX_AUDIO_BYTES + 1)
    pcm = _validate_audio(content)

    config = request.app.state.secrets.get_ai_config()
    provider = config.providers.get("mimo")
    if (
        not config.enabled
        or provider is None
        or not provider.api_key
        or provider.model != TRANSCRIPTION_MODEL
    ):
        raise HTTPException(status_code=503, detail="小米 MiMo V2.6 Pro 转写尚未配置。")

    if not _has_effective_audio(pcm):
        raise HTTPException(status_code=422, detail=NO_AUDIO_MESSAGE)

    started = time.monotonic()
    headers = (
        {"api-key": provider.api_key}
        if provider.auth_style == "api-key"
        else {"Authorization": f"Bearer {provider.api_key}"}
    )
    payload = {
        "model": TRANSCRIPTION_MODEL,
        "messages": [
            {"role": "system", "content": TRANSCRIPTION_PROMPT},
            {
                "role": "user",
                "content": [
                    {
                        "type": "input_audio",
                        "input_audio": {
                            "data": (
                                "data:audio/wav;base64,"
                                + base64.b64encode(content).decode("ascii")
                            )
                        },
                    },
                    {"type": "text", "text": TRANSCRIPTION_PROMPT},
                ],
            },
        ],
        "stream": False,
        # 转写不需要推理过程；避免默认深度思考耗尽输出预算后返回空正文。
        "thinking": {"type": "disabled"},
        "max_completion_tokens": 2048,
    }
    try:
        response = request.app.state.ai_http_client.post(
            f"{provider.base_url}/chat/completions",
            headers=headers,
            json=payload,
            timeout=httpx.Timeout(TRANSCRIPTION_TIMEOUT_SECONDS, connect=5.0, pool=5.0),
        )
        response.raise_for_status()
        text = response.json()["choices"][0]["message"]["content"]
        if not isinstance(text, str):
            raise ValueError("invalid transcription")
    except httpx.TimeoutException as exc:
        raise HTTPException(status_code=504, detail="语音转写超时，请重试。") from exc
    except httpx.HTTPStatusError as exc:
        code = status.HTTP_503_SERVICE_UNAVAILABLE if exc.response.status_code == 429 else 502
        raise HTTPException(code, "小米语音转写失败：" + ai_failure(exc)[1]) from exc
    except httpx.RequestError as exc:
        raise HTTPException(status_code=502, detail=ai_failure(exc)[1]) from exc
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise HTTPException(status_code=502, detail="语音转写没有返回有效文字，请重试。") from exc

    if not text.strip():
        raise HTTPException(status_code=422, detail="未识别到可转写的语音，请重新录制。")
    return {"text": text.strip(), "duration_ms": round((time.monotonic() - started) * 1000)}
