"""Bring-your-own-key providers: registry, saved keys, live model lists, chat.

A user's key is only ever sent to the provider it was saved for. Nothing here falls
back to a platform key.
"""
from __future__ import annotations

import ipaddress
import json
import re
import socket
from urllib.parse import urlparse

import certifi
import requests
import urllib3

from methods.ai_provider import (KeyInvalidError, ProviderError, ProviderResponse,
                                 RateLimitError, decrypt_key, encrypt_key)

# id: (label, base URL). All speak the OpenAI API except anthropic.
PROVIDERS = {
    "openai": ("OpenAI", "https://api.openai.com/v1"),
    "anthropic": ("Anthropic (Claude)", "https://api.anthropic.com/v1"),
    "gemini": ("Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai"),
    "openrouter": ("OpenRouter", "https://openrouter.ai/api/v1"),
    "groq": ("Groq", "https://api.groq.com/openai/v1"),
    "mistral": ("Mistral", "https://api.mistral.ai/v1"),
    "deepseek": ("DeepSeek", "https://api.deepseek.com/v1"),
    "xai": ("xAI (Grok)", "https://api.x.ai/v1"),
    "together": ("Together AI", "https://api.together.xyz/v1"),
    "fireworks": ("Fireworks AI", "https://api.fireworks.ai/inference/v1"),
    "cerebras": ("Cerebras", "https://api.cerebras.ai/v1"),
    "sambanova": ("SambaNova", "https://api.sambanova.ai/v1"),
    "deepinfra": ("DeepInfra", "https://api.deepinfra.com/v1/openai"),
    "nvidia": ("NVIDIA NIM", "https://integrate.api.nvidia.com/v1"),
    "huggingface": ("Hugging Face", "https://router.huggingface.co/v1"),
    "moonshot": ("Moonshot (Kimi)", "https://api.moonshot.ai/v1"),
    "inceptionlabs": ("Inception (Mercury)", "https://api.inceptionlabs.ai/v1"),
}
CUSTOM = "custom"
CUSTOM_LABEL = "Custom (OpenAI-compatible)"

_MAX_BYTES = 8 * 1024 * 1024
_NOT_CHAT = re.compile(r"embed|whisper|tts|transcri|dall-e|moderation|rerank|realtime|sora|imagen|veo-", re.I)
_BLOCKED_NETS = (ipaddress.ip_network("64:ff9b::/96"), ipaddress.ip_network("2002::/16"))


def label(provider: str) -> str:
    return PROVIDERS[provider][0] if provider in PROVIDERS else CUSTOM_LABEL


def is_provider(provider: str) -> bool:
    return provider == CUSTOM or provider in PROVIDERS


def _public_address(url: str) -> tuple[str, int, str, str]:
    """Check a user-supplied URL. Returns (host, port, path, ip) or raises ValueError."""
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("The URL must start with https://")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("The URL must not contain a login, ? or #")
    port = parsed.port or 443
    try:
        found = socket.getaddrinfo(parsed.hostname, port, proto=socket.IPPROTO_TCP)
    except (socket.gaierror, UnicodeError):
        raise ValueError("That host name does not resolve")
    for info in found:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        ip = getattr(ip, "ipv4_mapped", None) or ip
        if not ip.is_global or ip.is_multicast or any(ip in net for net in _BLOCKED_NETS):
            raise ValueError("That URL points to a private or local address")
    return parsed.hostname, port, parsed.path.rstrip("/"), found[0][4][0]


def clean_base_url(url: str) -> str:
    url = (url or "").strip().rstrip("/")
    for suffix in ("/chat/completions", "/models"):
        url = url.removesuffix(suffix)
    _public_address(url)
    return url


def _send(provider: str, base: str, method: str, path: str, headers: dict, body=None, timeout=30):
    """Return (status, parsed_json). Never follows redirects."""
    data = None if body is None else json.dumps(body).encode()
    if data is not None:
        headers = {**headers, "Content-Type": "application/json"}
    try:
        if provider == CUSTOM:
            # Connect to the address that was just checked, so DNS cannot change in between.
            host, port, prefix, ip = _public_address(base)
            pool = urllib3.HTTPSConnectionPool(
                ip, port, server_hostname=host, assert_hostname=host,
                cert_reqs="CERT_REQUIRED", ca_certs=certifi.where(), timeout=timeout)
            with pool:
                resp = pool.urlopen(method, prefix + path, body=data,
                                    headers={**headers, "Host": urlparse(base).netloc},
                                    redirect=False, retries=False, preload_content=False)
                raw = resp.read(_MAX_BYTES + 1, decode_content=True)
                status = resp.status
        else:
            resp = requests.request(method, base + path, headers=headers, data=data,
                                    timeout=timeout, allow_redirects=False)
            raw, status = resp.content, resp.status_code
    except ValueError as exc:
        raise ProviderError(str(exc))
    except (requests.RequestException, urllib3.exceptions.HTTPError, OSError):
        raise ProviderError(f"Could not reach {label(provider)}")
    if len(raw) > _MAX_BYTES:
        raise ProviderError(f"{label(provider)} sent too large a response")
    try:
        return status, json.loads(raw or b"{}")
    except (ValueError, UnicodeDecodeError):
        return status, {}


def _auth(provider: str, key: str) -> dict:
    if provider == "anthropic":
        return {"x-api-key": key, "anthropic-version": "2023-06-01"}
    return {"Authorization": f"Bearer {key}"}


def _error_text(payload) -> str:
    if isinstance(payload, list) and payload:
        payload = payload[0]
    if not isinstance(payload, dict):
        return ""
    error = payload.get("error") or payload.get("message") or payload.get("detail") or ""
    if isinstance(error, dict):
        error = error.get("message") or ""
    return str(error)


def _check(provider: str, status: int, payload, key: str) -> None:
    if 200 <= status < 300:
        return
    detail = _error_text(payload).replace(key, "[key]")[:200]
    if status in (401, 403) or "API key not valid" in detail:
        raise KeyInvalidError(f"{label(provider)} rejected the API key")
    if status == 429:
        raise RateLimitError(f"{label(provider)} rate limit or quota reached")
    raise ProviderError(f"{label(provider)} returned HTTP {status}" + (f": {detail}" if detail else ""))


def list_models(provider: str, key: str, base_url: str | None = None) -> list[dict]:
    """The chat models this key can use, straight from the provider. Raises if the key fails."""
    base = base_url if provider == CUSTOM else PROVIDERS[provider][1]
    if provider == "openrouter":  # its model list is public, so check the key separately
        _check(provider, *_send(provider, base, "GET", "/key", _auth(provider, key), timeout=10), key)
    path = "/models?limit=1000" if provider == "anthropic" else "/models"
    status, payload = _send(provider, base, "GET", path, _auth(provider, key), timeout=15)
    _check(provider, status, payload, key)
    rows = payload if isinstance(payload, list) else payload.get("data") or payload.get("models") or []
    models = {}
    for row in rows:
        if not isinstance(row, dict) or not (row.get("id") or row.get("name")):
            continue
        model_id = str(row.get("id") or row.get("name")).removeprefix("models/")
        if _NOT_CHAT.search(model_id) or row.get("type") in ("embedding", "audio", "image", "rerank"):
            continue
        models[model_id] = str(row.get("display_name") or model_id)
    if not models:
        raise ProviderError(f"{label(provider)} returned no chat models")
    return [{"id": i, "name": n} for i, n in sorted(models.items(), key=lambda kv: (0 if ":free" in kv[0] else 1, kv[0]))]


def _anthropic_content(content):
    if not isinstance(content, list):
        return content
    blocks = []
    for part in content:
        if part.get("type") == "image_url":
            url = part["image_url"]["url"]
            if url.startswith("data:"):
                head, data = url.split(",", 1)
                source = {"type": "base64", "media_type": head[5:].split(";")[0], "data": data}
            else:
                source = {"type": "url", "url": url}
            blocks.append({"type": "image", "source": source})
        else:
            blocks.append({"type": "text", "text": part.get("text", "")})
    return blocks


class UserKeyAdapter:
    """Chat through the user's own key."""

    def __init__(self, provider: str, key: str, model: str, base_url: str | None = None):
        self.provider_name, self.model_name, self._key = provider, model, key
        self._base = base_url if provider == CUSTOM else PROVIDERS[provider][1]

    def complete(self, messages: list[dict], max_tokens: int = 600, temperature: float = 0.3) -> ProviderResponse:
        p = self.provider_name
        if p == "anthropic":
            path = "/messages"
            body = {"model": self.model_name, "max_tokens": max_tokens,
                    "system": "\n".join(m["content"] for m in messages if m["role"] == "system"),
                    "messages": [{"role": m["role"], "content": _anthropic_content(m["content"])}
                                 for m in messages if m["role"] != "system"]}
        else:
            path = "/chat/completions"
            body = {"model": self.model_name, "messages": messages,
                    "max_tokens": max_tokens, "temperature": temperature}
        for _ in range(3):
            status, payload = _send(p, self._base, "POST", path, _auth(p, self._key), body, timeout=60)
            detail = _error_text(payload) if status == 400 else ""
            # Some newer models reject these two parameters.
            if "max_tokens" in body and "max_completion_tokens" in detail:
                body["max_completion_tokens"] = body.pop("max_tokens")
            elif "temperature" in body and "temperature" in detail:
                del body["temperature"]
            else:
                break
        _check(p, status, payload, self._key)
        try:
            usage = payload.get("usage") or {}
            if p == "anthropic":
                text = "".join(c.get("text", "") for c in payload["content"] if c.get("type") == "text")
                finish = "length" if payload.get("stop_reason") == "max_tokens" else "stop"
                tokens = usage.get("input_tokens"), usage.get("output_tokens")
            else:
                choice = payload["choices"][0]
                text = choice["message"].get("content") or ""
                finish = choice.get("finish_reason") or "stop"
                tokens = usage.get("prompt_tokens"), usage.get("completion_tokens")
        except (KeyError, IndexError, TypeError, AttributeError):
            raise ProviderError(f"{label(p)} sent a reply in an unexpected format")
        if not text.strip():
            raise ProviderError(f"{self.model_name} returned an empty reply. Try another model.")
        return ProviderResponse(text=text.strip(), tokens_in=int(tokens[0] or 0),
                                tokens_out=int(tokens[1] or 0), cost_usd=0.0,
                                model_used=self.model_name, finish_reason=finish)


def seal(provider: str, key: str, base_url: str | None) -> str:
    """Encrypt for storage. A custom endpoint's URL is sealed with its key."""
    return encrypt_key(json.dumps({"k": key, "u": base_url}) if provider == CUSTOM else key)


def saved_credentials(user_id: str, provider: str) -> tuple[str, str | None] | None:
    """(key, base_url) the user saved for this provider, or None."""
    from methods.supabase_helper import get_ai_profile, get_user_ai_key
    record = get_user_ai_key(user_id, provider)
    sealed = (record or {}).get("key_ciphertext")
    if not sealed:  # keys saved before there was one row per provider
        profile = get_ai_profile(user_id)
        if profile.get("ai_provider") == provider:
            sealed = profile.get("ai_key_enc")
    if not sealed:
        return None
    try:
        plain = decrypt_key(sealed)
        if provider == CUSTOM:
            data = json.loads(plain)
            return data["k"], data["u"]
    except Exception:
        raise KeyInvalidError("Could not read your saved key. Please add it again.")
    return None if plain == "browser_webgpu" else (plain, None)
