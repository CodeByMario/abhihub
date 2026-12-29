"""
ai_ocr.py — Image-to-text OCR, PDF text extraction, and persistent Supabase caching.
"""
from __future__ import annotations

import base64
import logging
import os
import requests

log = logging.getLogger(__name__)


def transcribe_image_bytes(image_bytes: bytes, mime_type: str = "image/jpeg") -> str:
    """Call Gemini Vision on raw image bytes to transcribe & return clean text."""
    gemini_key = os.getenv("GEMINI_API", "").strip().strip("'\"") or os.getenv("GEMINI_API_KEY", "").strip().strip("'\"")
    if not gemini_key or not image_bytes:
        return ""
    try:
        clean_mime = (mime_type or "image/jpeg").lower()
        if ";" in clean_mime:
            clean_mime = clean_mime.split(";")[0]
        if not clean_mime.startswith("image/"):
            clean_mime = "image/jpeg"

        b64 = base64.b64encode(image_bytes).decode("ascii")
        prompt = (
            "Transcribe all text from this study/exam image verbatim. "
            "Correct OCR errors, broken words, missing punctuation, and irregular spacing. "
            "Format mathematical equations and formulas in clean LaTeX ($...$ or $$...$$). "
            "Return ONLY the cleaned transcribed text."
        )

        models = [
            "gemini-2.5-flash",
            "gemini-2.0-flash-lite",
            "gemini-1.5-flash"
        ]

        payload = {
            "contents": [{
                "role": "user",
                "parts": [
                    {"text": prompt},
                    {"inlineData": {"mimeType": clean_mime, "data": b64}}
                ]
            }],
            "generationConfig": {
                "maxOutputTokens": 2048,
                "temperature": 0.1
            }
        }

        for model in models:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
            try:
                res = requests.post(url, json=payload, timeout=25)
                if res.ok:
                    data = res.json()
                    candidates = data.get("candidates") or []
                    if candidates:
                        parts = candidates[0].get("content", {}).get("parts", [])
                        text = "".join(p.get("text", "") for p in parts).strip()
                        if text:
                            return text
            except Exception as model_err:
                log.debug("[ai_ocr] Model %s failed: %s", model, model_err)

    except Exception as e:
        log.warning(f"[ai_ocr] transcribe_image_bytes error: {e}")
    return ""


def transcribe_with_adapter(adapter, image_bytes: bytes, mime_type: str = "image/jpeg") -> str:
    """Use a user/provider AI adapter with vision support to transcribe image bytes."""
    if not adapter or not image_bytes or len(image_bytes) > 6 * 1024 * 1024:
        return ""
    try:
        clean_mime = (mime_type or "image/jpeg").split(";")[0].strip().lower()
        if not clean_mime.startswith("image/"):
            clean_mime = "image/jpeg"
        b64 = base64.b64encode(image_bytes).decode("ascii")
        prompt = (
            "Transcribe all text from this study/exam image verbatim. "
            "Correct OCR errors, broken words, and irregular spacing. "
            "Format math equations in clean LaTeX ($...$ or $$...$$). "
            "Return ONLY the transcribed text."
        )
        resp = adapter.complete(
            [{
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:{clean_mime};base64,{b64}"}}
                ]
            }],
            max_tokens=2048,
            temperature=0.1,
        )
        return (getattr(resp, "text", "") or "").strip()
    except Exception as e:
        log.debug("[ai_ocr] Adapter OCR fallback failed (%s)", type(e).__name__)
        return ""


def convert_image_to_text(file_url: str) -> str:
    """Download image from public HTTP(S) URL and transcribe via Gemini Vision."""
    if not file_url or not file_url.lower().startswith(("http://", "https://")):
        return ""
    try:
        from urllib.parse import urlparse
        import ipaddress
        host = (urlparse(file_url).hostname or "").strip().lower()
        if not host or host in ("localhost", "127.0.0.1", "0.0.0.0", "::1"):
            return ""
        try:
            ip = ipaddress.ip_address(host)
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                return ""
        except ValueError:
            pass
        resp = requests.get(file_url, timeout=15, headers={"User-Agent": "AbhiHub-OCR/1.0"})
        if resp.ok and resp.content:
            mime = resp.headers.get("Content-Type", "image/jpeg")
            return transcribe_image_bytes(resp.content, mime)
    except Exception as e:
        log.warning(f"[ai_ocr] convert_image_to_text download error: {e}")
    return ""


def get_or_extract_document_text(
    doc_id: str | None,
    file_url: str = "",
    doc_meta: dict | None = None,
    ocr_adapter=None,
) -> tuple[str, str | None]:
    """
    1. Check doc_meta, Redis cache, and Supabase for cached OCR/extracted text.
    2. If missing, extract text from PDF or transcribe image via Gemini Vision (or ocr_adapter fallback).
    3. Persist extracted text to Supabase `documents.image_alt` and Redis for instant reuse.
    Returns (extracted_text, fallback_image_url).
    """
    from methods.supabase_helper import init_supabase

    meta = doc_meta or {}
    cached_alt = (meta.get("image_alt") or "").strip()
    if cached_alt and len(cached_alt) > 10:
        return cached_alt, None

    if doc_id:
        try:
            from methods.redis_client import get_redis_client
            r_cached = get_redis_client().get(f"cache:ocr:{doc_id}")
            if isinstance(r_cached, bytes):
                r_cached = r_cached.decode("utf-8", errors="ignore")
            r_cached = (r_cached or "").strip()
            if len(r_cached) > 10:
                if meta is not None:
                    meta["image_alt"] = r_cached
                return r_cached, None
        except Exception:
            pass

    def _warm_redis_ocr(txt: str):
        if txt and doc_id:
            try:
                from methods.redis_client import get_redis_client
                get_redis_client().setex(f"cache:ocr:{doc_id}", 86400 * 30, txt)
            except Exception:
                pass

    client = init_supabase()
    if client and doc_id:
        try:
            ocr_res = (
                client.table("document_ocr")
                .select("extracted_text")
                .eq("file_id", str(doc_id))
                .eq("status", "done")
                .limit(1)
                .execute()
            )
            if ocr_res.data:
                ocr_text = (ocr_res.data[0].get("extracted_text") or "").strip()
                if ocr_text and len(ocr_text) > 10:
                    if meta is not None:
                        meta["image_alt"] = ocr_text
                    _warm_redis_ocr(ocr_text)
                    return ocr_text, None
        except Exception as ocr_err:
            log.debug(f"[ai_ocr] document_ocr lookup error for {doc_id}: {ocr_err}")

        try:
            r = client.table("documents").select("image_alt, file_url").eq("id", str(doc_id)).limit(1).execute()
            if r.data:
                row = r.data[0]
                text = (row.get("image_alt") or "").strip()
                if text and len(text) > 10:
                    if meta is not None:
                        meta["image_alt"] = text
                    _warm_redis_ocr(text)
                    return text, None
                if not file_url and row.get("file_url"):
                    file_url = str(row["file_url"])
        except Exception as q_err:
            log.warning(f"[ai_ocr] Supabase lookup error for {doc_id}: {q_err}")

    if not file_url:
        return "", None

    extracted_text = ""
    fallback_image_url = None

    try:
        from routes.ai import _resolve_signed_url, extract_pdf_info, _looks_like_pdf
        resolved_url = _resolve_signed_url(file_url, log_tag="AI_OCR") if file_url.startswith(('http', '/', 'gs:')) else file_url
        if not resolved_url:
            resolved_url = file_url

        resp = requests.get(resolved_url, timeout=20, headers={"User-Agent": "AbhiHub-AI/1.0"})
        if not resp.ok or not resp.content:
            return "", None

        content_bytes = resp.content
        content_type = resp.headers.get("Content-Type", "").split(";")[0].lower()
        is_pdf = _looks_like_pdf(content_type, resolved_url, content_bytes) or resolved_url.lower().endswith(".pdf") or content_bytes.startswith(b"%PDF")

        if is_pdf:
            pdf_text, pdf_img_bytes, pdf_img_mime = extract_pdf_info(content_bytes)
            if pdf_text and len(pdf_text.strip()) > 30:
                extracted_text = pdf_text.strip()
            elif pdf_img_bytes:
                img_mime = pdf_img_mime or "image/png"
                extracted_text = transcribe_image_bytes(pdf_img_bytes, img_mime)
                if not extracted_text and ocr_adapter:
                    extracted_text = transcribe_with_adapter(ocr_adapter, pdf_img_bytes, img_mime)
                if not extracted_text:
                    b64 = base64.b64encode(pdf_img_bytes).decode("ascii")
                    fallback_image_url = f"data:{img_mime};base64,{b64}"
        elif content_type.startswith("image/") or any(resolved_url.lower().endswith(ext) for ext in (".jpg", ".jpeg", ".png", ".webp")):
            img_mime = content_type or "image/jpeg"
            extracted_text = transcribe_image_bytes(content_bytes, img_mime)
            if not extracted_text and ocr_adapter:
                extracted_text = transcribe_with_adapter(ocr_adapter, content_bytes, img_mime)
            if not extracted_text:
                fallback_image_url = resolved_url
        elif "text/" in content_type or resolved_url.lower().endswith((".txt", ".csv", ".json", ".md")):
            extracted_text = content_bytes.decode("utf-8", errors="ignore").strip()

        # Save to Supabase for permanent instant reuse
        if extracted_text and client and doc_id:
            try:
                client.table("documents").update({"image_alt": extracted_text}).eq("id", str(doc_id)).execute()
                log.info(f"[ai_ocr] Persisted extracted text ({len(extracted_text)} chars) for doc {doc_id} to Supabase")
            except Exception as upd_err:
                log.warning(f"[ai_ocr] Failed updating image_alt in Supabase: {upd_err}")

        if meta is not None and extracted_text:
            meta["image_alt"] = extracted_text

        # Update Redis cache
        if extracted_text and doc_id:
            try:
                from methods.redis_client import get_redis_client
                get_redis_client().setex(f"cache:ocr:{doc_id}", 86400 * 30, extracted_text)
            except Exception:
                pass

    except Exception as e:
        log.warning(f"[ai_ocr] Text extraction failed for doc {doc_id}: {e}")

    return extracted_text, fallback_image_url
