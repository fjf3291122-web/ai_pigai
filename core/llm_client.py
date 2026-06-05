"""统一 LLM 调用：支持 Moonshot/Kimi 与 DashScope (Qwen)。"""
from __future__ import annotations

import logging
import os
import time
from http import HTTPStatus
from pathlib import Path

logger = logging.getLogger(__name__)

try:
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env", override=True)
except ImportError:
    pass

_DASHSCOPE_LEGACY_FALLBACK = "sk-bd9f8ad136bc435e8414a14478a565f4"
_last_llm_error: str | None = None


def get_last_llm_error() -> str | None:
    return _last_llm_error


def _set_llm_error(message: str) -> None:
    global _last_llm_error
    _last_llm_error = message
    logger.error(message)


def _clear_llm_error() -> None:
    global _last_llm_error
    _last_llm_error = None


def resolve_llm_provider() -> str:
    explicit = (os.getenv("LLM_PROVIDER") or "").strip().lower()
    if explicit in {"moonshot", "kimi"}:
        return "moonshot"
    if explicit in {"dashscope", "qwen", "aliyun"}:
        return "dashscope"
    moon_key = _moonshot_key()
    if moon_key:
        return "moonshot"
    return "dashscope"


def _moonshot_key() -> str:
    return (os.getenv("MOONSHOT_KEY") or os.getenv("MOONSHOT_API_KEY") or "").strip()


def _dashscope_key() -> str:
    return (os.getenv("DASHSCOPE_API_KEY") or _DASHSCOPE_LEGACY_FALLBACK).strip()


def _moonshot_base_url() -> str:
    return (
        os.getenv("MOONSHOT_API_BASE")
        or os.getenv("MOONSHOT_BASE_URL")
        or "https://api.moonshot.cn/v1"
    ).strip().rstrip("/")


def _moonshot_proxy() -> str:
    return (os.getenv("MOONSHOT_HTTPS_PROXY") or os.getenv("HTTPS_PROXY") or "").strip()


def _build_moonshot_openai_client(api_key: str, timeout: int):
    from openai import OpenAI

    proxy = _moonshot_proxy()
    if not proxy:
        return OpenAI(api_key=api_key, base_url=_moonshot_base_url(), timeout=timeout)

    try:
        import httpx

        http_client = httpx.Client(proxy=proxy, timeout=timeout)
        return OpenAI(
            api_key=api_key,
            base_url=_moonshot_base_url(),
            timeout=timeout,
            http_client=http_client,
        )
    except Exception as e:
        logger.warning("Moonshot 代理客户端创建失败，将尝试直连: %s", e)
        return OpenAI(api_key=api_key, base_url=_moonshot_base_url(), timeout=timeout)


def _vision_model(provider: str) -> str:
    if provider == "moonshot":
        return (
            os.getenv("MOONSHOT_VISION_MODEL")
            or os.getenv("MOONSHOT_VL_MODEL")
            or "kimi-k2.6"
        ).strip()
    return (os.getenv("DASHSCOPE_VL_MODEL") or "qwen-vl-max").strip()


def _text_model(provider: str) -> str:
    if provider == "moonshot":
        return (os.getenv("MOONSHOT_TEXT_MODEL") or "kimi-k2.6").strip()
    return (os.getenv("DASHSCOPE_TEXT_MODEL") or "qwen-plus").strip()


def dashscope_messages_to_openai(messages: list) -> list:
    converted: list = []
    for msg in messages:
        role = msg.get("role", "user")
        content = msg.get("content")
        if isinstance(content, str):
            converted.append({"role": role, "content": content})
            continue
        if not isinstance(content, list):
            converted.append(msg)
            continue
        parts: list = []
        for part in content:
            if not isinstance(part, dict):
                continue
            if "image" in part:
                parts.append({"type": "image_url", "image_url": {"url": part["image"]}})
            elif "text" in part:
                parts.append({"type": "text", "text": part["text"]})
        converted.append({"role": role, "content": parts})
    return converted


def _extract_openai_text(content, message=None) -> str:
    if isinstance(content, str) and content.strip():
        return content
    if isinstance(content, list):
        chunks: list[str] = []
        for part in content:
            if isinstance(part, dict):
                text = part.get("text")
                if text:
                    chunks.append(str(text))
        joined = "".join(chunks)
        if joined.strip():
            return joined
    if message is not None:
        reasoning = getattr(message, "reasoning_content", None)
        if reasoning and str(reasoning).strip():
            return str(reasoning)
    return str(content or "")


def _vision_retries() -> int:
    try:
        return max(1, min(5, int(os.getenv("LLM_VISION_RETRIES", "3"))))
    except ValueError:
        return 3


def _is_retryable_llm_error(err: str) -> bool:
    markers = (
        "429",
        "500",
        "502",
        "503",
        "504",
        "rate limit",
        "Rate limit",
        "timeout",
        "Timeout",
        "Connection error",
        "ConnectError",
        "temporarily unavailable",
        "empty",
        "空内容",
    )
    return any(m in err for m in markers)


def call_vision_chat(
    messages: list,
    *,
    model: str | None = None,
    timeout: int = 120,
    max_tokens: int = 32768,
    temperature: float | None = None,
    top_p: float | None = None,
) -> str | None:
    provider = resolve_llm_provider()
    chosen_model = model or _vision_model(provider)
    retries = _vision_retries()
    last_text: str | None = None

    for attempt in range(retries):
        if attempt > 0:
            delay = min(8.0, 1.5 * attempt)
            logger.warning("视觉 API 第 %s/%s 次重试，等待 %.1fs", attempt + 1, retries, delay)
            time.sleep(delay)

        if provider == "moonshot":
            last_text = _call_moonshot_chat(
                messages,
                model=chosen_model,
                timeout=timeout,
                max_tokens=max_tokens,
                temperature=temperature,
                top_p=top_p,
            )
        else:
            last_text = _call_dashscope_vision(
                messages,
                model=chosen_model,
                timeout=timeout,
                max_tokens=max_tokens,
                temperature=temperature,
                top_p=top_p,
            )

        if last_text and last_text.strip():
            _clear_llm_error()
            return last_text

        err = get_last_llm_error() or "API 返回空内容"
        if attempt >= retries - 1 or not _is_retryable_llm_error(err):
            if not get_last_llm_error():
                if provider == "moonshot":
                    _set_llm_error(
                        f"Kimi 视觉 API 返回空内容（已重试 {retries} 次），请稍后重试或换更清晰的图片。"
                    )
                else:
                    _set_llm_error(
                        f"通义千问视觉 API 返回空内容（已重试 {retries} 次）。"
                        "若未配置 MOONSHOT_API_KEY，请在 .env 中填写 Kimi Key，"
                        "或在百炼控制台关闭「仅免费额度」并配置有效的 DASHSCOPE_API_KEY。"
                    )
            return None

    return None


def call_text_chat(
    prompt: str,
    *,
    model: str | None = None,
    timeout: int = 120,
    max_tokens: int = 4096,
) -> str | None:
    provider = resolve_llm_provider()
    chosen_model = model or _text_model(provider)
    messages = [{"role": "user", "content": prompt}]
    if provider == "moonshot":
        return _call_moonshot_chat(
            messages,
            model=chosen_model,
            timeout=timeout,
            max_tokens=max_tokens,
            temperature=0.3,
        )
    return _call_dashscope_text(messages, model=chosen_model, timeout=timeout)


def _moonshot_sampling_kwargs(
    model: str,
    temperature: float | None,
    top_p: float | None,
) -> dict:
    """kimi-k2.6 等模型仅允许 temperature=0.6，忽略 DashScope 时代的低 temperature。"""
    model_l = (model or "").lower()
    if "kimi-k2" in model_l or model_l.startswith("kimi-"):
        out: dict = {"temperature": 0.6}
        return out
    out = {}
    if temperature is not None:
        out["temperature"] = temperature
    if top_p is not None:
        out["top_p"] = top_p
    return out


def _call_moonshot_chat(
    messages: list,
    *,
    model: str,
    timeout: int,
    max_tokens: int,
    temperature: float | None = None,
    top_p: float | None = None,
) -> str | None:
    api_key = _moonshot_key()
    if not api_key:
        _set_llm_error("未配置 MOONSHOT_KEY / MOONSHOT_API_KEY，无法调用 Kimi")
        return None
    try:
        from openai import OpenAI
    except ImportError:
        _set_llm_error("缺少 openai 依赖，请执行: pip install openai")
        return None

    _clear_llm_error()
    openai_messages = dashscope_messages_to_openai(messages)
    kwargs: dict = {
        "model": model,
        "messages": openai_messages,
        "max_tokens": max_tokens,
        # kimi-k2.6 默认思考模式会占满 max_tokens，导致 content 为空；批改须关闭
        "extra_body": {"thinking": {"type": "disabled"}},
    }
    kwargs.update(_moonshot_sampling_kwargs(model, temperature, top_p))

    try:
        client = _build_moonshot_openai_client(api_key, timeout)
        resp = client.chat.completions.create(**kwargs)
        msg = resp.choices[0].message
        text = _extract_openai_text(msg.content, msg)
        if not text.strip():
            finish = getattr(resp.choices[0], "finish_reason", None)
            _set_llm_error(
                f"Kimi API 返回空内容（finish_reason={finish!r}）。"
                "可能是图片过大或模型输出被截断，请重试。"
            )
            return None
        _clear_llm_error()
        return text
    except Exception as e:
        hint = ""
        err = str(e)
        if "429" in err or "rate limit" in err.lower():
            hint = " 请求过于频繁，系统将自动重试。"
        elif "401" in err or "Invalid Authentication" in err or "invalid_authentication" in err:
            hint = (
                " Key 无效、已过期，或与 API 地址平台不一致。"
                "国际 Key：https://platform.kimi.ai + https://api.moonshot.ai/v1；"
                "国内 Key：https://platform.moonshot.cn + https://api.moonshot.cn/v1。"
                "请在对应平台重新创建 Key。"
            )
        elif "Connection error" in err or "ConnectError" in err or "SSL" in err:
            hint = (
                " 网络无法连接 Kimi 接口。"
                "若已开 VPN，请注释 .env 里的 MOONSHOT_HTTPS_PROXY（代理可能导致 SSL 失败）；"
                "或改用国内 Key + api.moonshot.cn。"
            )
        _set_llm_error(f"Kimi API 调用失败: {e}.{hint}")
        return None


def _call_dashscope_vision(
    messages: list,
    *,
    model: str,
    timeout: int,
    max_tokens: int,
    temperature: float | None = None,
    top_p: float | None = None,
) -> str | None:
    try:
        import dashscope
    except ImportError:
        logger.error("dashscope 未安装，无法调用视觉批改 API")
        return None

    dashscope.api_key = _dashscope_key()
    kwargs: dict = {
        "model": model,
        "messages": messages,
        "timeout": timeout,
        "max_length": max_tokens,
    }
    if temperature is not None:
        kwargs["temperature"] = temperature
    if top_p is not None:
        kwargs["top_p"] = top_p

    try:
        resp = dashscope.MultiModalConversation.call(**kwargs)
        if resp.status_code != HTTPStatus.OK:
            msg = str(getattr(resp, "message", "") or "")
            if resp.status_code == 403 and "free tier" in msg.lower():
                detail = (
                    "通义千问免费额度已用尽。"
                    "请在 .env 中配置 MOONSHOT_API_KEY（Kimi，推荐），"
                    "或在阿里云百炼控制台关闭「仅免费额度」并开通按量计费。"
                )
            elif resp.status_code in {401, 403}:
                detail = f"通义千问 API 鉴权/权限失败（{resp.status_code}）：{msg or '请检查 DASHSCOPE_API_KEY'}"
            else:
                detail = f"通义千问视觉 API 失败（{resp.status_code}）：{msg or '未知错误'}"
            _set_llm_error(detail)
            logger.error("DashScope 视觉 API 失败: %s | %s", resp.status_code, msg)
            return None
        content = resp.output.choices[0].message.content
        if isinstance(content, list):
            text = content[0].get("text", "") if content else ""
        else:
            text = str(content or "")
        if not text.strip():
            _set_llm_error("通义千问视觉 API 返回空内容，请换更清晰的图片后重试。")
            return None
        _clear_llm_error()
        return text
    except Exception as e:
        _set_llm_error(f"通义千问视觉 API 异常：{e}")
        logger.error("DashScope 视觉 API 异常: %s", e, exc_info=True)
        return None


def _call_dashscope_text(messages: list, *, model: str, timeout: int) -> str | None:
    try:
        import dashscope
    except ImportError:
        logger.error("dashscope 未安装，无法调用文本 API")
        return None

    dashscope.api_key = _dashscope_key()
    try:
        resp = dashscope.Generation.call(
            model=model,
            messages=messages,
            result_format="message",
            timeout=timeout,
        )
        if getattr(resp, "status_code", None) != HTTPStatus.OK:
            logger.error("DashScope 文本 API 失败: %s | %s", resp.status_code, resp.message)
            return None
        content = resp.output.choices[0].message.content
        if isinstance(content, list):
            return content[0].get("text", "") if content else ""
        return str(content or "")
    except Exception as e:
        logger.error("DashScope 文本 API 异常: %s", e, exc_info=True)
        return None
