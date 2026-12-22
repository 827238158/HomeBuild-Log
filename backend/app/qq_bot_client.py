from __future__ import annotations

import json
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

QQ_API = "https://api.bot.qq.com"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def post(path: str, payload: dict, stage: str, headers: dict | None = None) -> dict:
    request = Request(
        QQ_API + path,
        data=json.dumps(payload, ensure_ascii=False).encode(),
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    try:
        with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=15) as response:
            result = json.load(response)
    except HTTPError as exc:
        try:
            code = json.load(exc).get("code")
        except (OSError, ValueError, AttributeError):
            code = None
        suffix = f" QQ {code}" if type(code) is int else ""
        raise RuntimeError(f"{stage} HTTP {exc.code}{suffix}") from None
    except (URLError, TimeoutError, OSError, ValueError):
        raise RuntimeError(f"{stage}响应未确认") from None
    if not isinstance(result, dict):
        raise RuntimeError(f"{stage}响应未确认")
    return result


def access_headers(app_id: str, app_secret: str, *, request=post) -> dict[str, str]:
    auth = request(
        "/app/getAppAccessToken", {"appId": app_id, "clientSecret": app_secret}, "QQ 鉴权"
    )
    token = auth.get("access_token")
    if not isinstance(token, str) or not token:
        code = auth.get("code")
        suffix = f" QQ {code}" if type(code) is int else ""
        raise RuntimeError(f"QQ 鉴权未取得令牌{suffix}")
    return {"Authorization": f"QQBot {token}", "X-Union-Appid": app_id}


def send_messages(
    pages: list[str], app_id: str, app_secret: str, kind: str, recipient: str, *, request=post,
) -> None:
    if kind not in {"private", "group"}:
        raise ValueError("无效的 QQ 接收类型。")
    endpoint = "groups" if kind == "group" else "users"
    target = quote(recipient, safe="")
    headers = access_headers(app_id, app_secret, request=request)
    for index, page in enumerate(pages, 1):
        # 主动消息独立发送，不借用绑定事件或入站消息的标识。
        stage = f"QQ 第 {index}/{len(pages)} 页"
        result = request(
            f"/v2/{endpoint}/{target}/messages", {"msg_type": 0, "content": page}, stage, headers
        )
        if not result.get("id"):
            raise RuntimeError(f"{stage}受理未确认")
