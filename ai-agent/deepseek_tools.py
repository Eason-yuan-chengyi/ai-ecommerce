import json
import requests
from typing import Dict, Any, List, Generator
from config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL, DEEPSEEK_MODEL


def _auth_headers() -> Dict[str, str]:
    return {"Authorization": f"Bearer {DEEPSEEK_API_KEY}"}


def deepseek_chat(messages: List[Dict[str, Any]], tools: List[Dict[str, Any]] = None,
                  temperature: float = 0.5, max_tokens: int = 1200) -> Dict[str, Any]:
    """调用 DeepSeek Chat Completions（非流式，用于画像刷新等）"""
    payload: Dict[str, Any] = {
        "model": DEEPSEEK_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"

    resp = requests.post(
        f"{DEEPSEEK_BASE_URL}/chat/completions",
        headers={**_auth_headers(), "Content-Type": "application/json"},
        json=payload,
        timeout=60,
    )
    resp.raise_for_status()
    return resp.json()


def deepseek_chat_stream(messages: List[Dict[str, Any]], tools: List[Dict[str, Any]] = None,
                         temperature: float = 0.5, max_tokens: int = 1200) -> Generator[Dict[str, Any], None, None]:
    """流式调用 DeepSeek Chat Completions（支持边生成边输出文本，同时支持流式解析 tool_calls）"""
    payload: Dict[str, Any] = {
        "model": DEEPSEEK_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "stream": True,
    }
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"

    with requests.post(
        f"{DEEPSEEK_BASE_URL}/chat/completions",
        headers={**_auth_headers(), "Content-Type": "application/json"},
        json=payload,
        stream=True,
        timeout=90,
    ) as resp:
        resp.raise_for_status()
        for raw_line in resp.iter_lines(decode_unicode=True):
            if not raw_line:
                continue
            line = raw_line.strip()
            if not line.startswith("data:"):
                continue
            data_str = line[5:].strip()
            if data_str == "[DONE]":
                break
            try:
                yield json.loads(data_str)
            except Exception:
                continue


def deepseek_web_search(query: str, count: int = 5) -> Dict[str, Any]:
    """调用 DeepSeek 官方网页搜索工具 API: POST /v1/tools/search"""
    resp = requests.post(
        f"{DEEPSEEK_BASE_URL}/v1/tools/search",
        headers={**_auth_headers(), "Content-Type": "application/json"},
        json={"query": query[:120], "count": min(max(count, 1), 10), "need_content": False},
        timeout=30,
    )
    resp.raise_for_status()
    data = resp.json()
    results = []
    for item in data.get("results", [])[:count]:
        results.append({
            "title": item.get("title", ""),
            "site_name": item.get("site_name", ""),
            "url": item.get("url", ""),
            "snippet": (item.get("snippet") or item.get("summary") or "")[:240],
        })
    return {"query": query, "count": len(results), "results": results}


def deepseek_ocr(file_bytes: bytes, filename: str, content_type: str = "image/png") -> Dict[str, Any]:
    """调用 DeepSeek 官方 OCR 工具 API: POST /v1/tools/ocr"""
    resp = requests.post(
        f"{DEEPSEEK_BASE_URL}/v1/tools/ocr",
        headers=_auth_headers(),
        data={"purpose": "text_recognition"},
        files={"file": (filename or "image.png", file_bytes, content_type or "image/png")},
        timeout=45,
    )
    resp.raise_for_status()
    data = resp.json()
    text_parts = []
    if isinstance(data.get("text"), str):
        text_parts.append(data["text"])
    for page in data.get("pages", []) or []:
        if isinstance(page, dict):
            t = page.get("text") or page.get("content") or page.get("markdown") or ""
            if t:
                text_parts.append(t)
    if not text_parts and isinstance(data.get("content"), str):
        text_parts.append(data["content"])
    extracted = "\n".join(text_parts).strip() or str(data)[:800]
    return {"text": extracted, "raw": data}


def deepseek_tts(text: str, voice_id: str = "stella") -> bytes:
    """调用 DeepSeek 官方语音合成 API: POST /v1/tools/tts，返回 WAV 音频字节"""
    clean_text = (text or "").strip()[:1500]
    resp = requests.post(
        f"{DEEPSEEK_BASE_URL}/v1/tools/tts",
        headers={**_auth_headers(), "Content-Type": "application/json"},
        json={
            "text": clean_text,
            "voice_id": voice_id or "stella",
            "format": "wav",
            "filter_markdown": True,
        },
        timeout=45,
    )
    resp.raise_for_status()
    return resp.content


def deepseek_asr(file_bytes: bytes, filename: str = "voice.wav", content_type: str = "audio/wav") -> Dict[str, Any]:
    """调用 DeepSeek 官方语音识别 API: POST /v1/tools/asr"""
    resp = requests.post(
        f"{DEEPSEEK_BASE_URL}/v1/tools/asr",
        headers=_auth_headers(),
        files={"file": (filename or "voice.wav", file_bytes, content_type or "audio/wav")},
        timeout=45,
    )
    resp.raise_for_status()
    data = resp.json()
    text = data.get("text") or data.get("transcript") or ""
    if not text and isinstance(data.get("segments"), list):
        text = "".join(s.get("text", "") for s in data["segments"] if isinstance(s, dict))
    return {"text": text.strip(), "raw": data}
