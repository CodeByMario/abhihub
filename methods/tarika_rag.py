"""Tarika retrieval: chunk notes once, embed once, search in Supabase."""
from __future__ import annotations

import hashlib
import logging
import os
import time

import requests

from methods.supabase_helper import init_supabase_admin

log = logging.getLogger(__name__)
MODEL = "models/gemini-embedding-001"
URL = f"https://generativelanguage.googleapis.com/v1beta/{MODEL}:batchEmbedContents"
DIMS = 768


def enabled() -> bool:
    return os.getenv("TARIKA_RAG", "0") == "1"


def chunk_text(text: str, size: int = 900, overlap: int = 150) -> list[str]:
    """Split on whitespace into overlapping pieces of at most `size` characters."""
    text = (text or "").strip()
    chunks, start = [], 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            cut = max(text.rfind("\n", start + size // 2, end), text.rfind(" ", start + size // 2, end))
            end = cut if cut > 0 else end
        chunks.append(text[start:end].strip())
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return [c for c in chunks if c]


def _post(body: dict, key: str, attempts: int) -> dict:
    """POST to Gemini. Waits and retries on rate limits, server errors and timeouts."""
    for attempt in range(1, attempts + 1):
        wait = min(5 * 2 ** (attempt - 1), 60)
        try:
            resp = requests.post(URL, json=body, headers={"x-goog-api-key": key},
                                 timeout=20 if attempts == 1 else 60)
        except (requests.Timeout, requests.ConnectionError):
            if attempt == attempts:
                raise
        else:
            if resp.ok:
                return resp.json()
            if attempt == attempts or (resp.status_code != 429 and resp.status_code < 500):
                raise RuntimeError(f"Gemini HTTP {resp.status_code}: {' '.join(resp.text.split())[:400]}")
        log.warning("[tarika_rag] embedding busy, retrying in %ss", wait)
        time.sleep(wait)
    raise RuntimeError("attempts must be at least 1")


def embed(texts: list[str], task: str, attempts: int = 1) -> list[list[float]]:
    key = (os.getenv("GEMINI_API") or os.getenv("GEMINI_API_KEY") or "").strip().strip("'\"")
    if not key:
        raise RuntimeError("Gemini key is not configured")
    out: list[list[float]] = []
    for i in range(0, len(texts), 20):
        body = {"requests": [{"model": MODEL, "content": {"parts": [{"text": t}]},
                              "taskType": task, "outputDimensionality": DIMS}
                             for t in texts[i:i + 20]]}
        out.extend(e["values"] for e in _post(body, key, attempts)["embeddings"])
    return out


def _vec(values: list[float]) -> str:
    return "[" + ",".join(f"{v:.6f}" for v in values) + "]"


def index_document(document_id: str, text: str) -> int:
    """Embed a document's text. Unchanged documents cost nothing. Returns chunks written."""
    db = init_supabase_admin()
    chunks = chunk_text(text)
    if not db or not chunks:
        return 0
    digest = hashlib.sha256(text.encode()).hexdigest()
    table = db.table("tarika_chunks")
    have = table.select("content_hash").eq("document_id", document_id).limit(1).execute().data
    if have and have[0]["content_hash"] == digest:
        return 0
    rows = [{"document_id": document_id, "chunk_no": n, "content": c,
             "content_hash": digest, "embedding": _vec(v)}
            for n, (c, v) in enumerate(zip(chunks, embed(chunks, "RETRIEVAL_DOCUMENT", attempts=6)))]
    db.table("tarika_chunks").delete().eq("document_id", document_id).execute()
    db.table("tarika_chunks").insert(rows).execute()
    return len(rows)


def retrieve(question: str, document_ids: list[str], count: int = 6) -> list[dict]:
    """Best chunks from the given files. Pass only files the user may read.

    Returns [] on any problem so the caller can fall back to the old path.
    """
    if not enabled() or not document_ids:
        return []
    try:
        db = init_supabase_admin()
        if not db:
            return []
        vector = _vec(embed([question[:2000]], "RETRIEVAL_QUERY")[0])
        res = db.rpc("tarika_hybrid_search", {
            "query_text": question[:500], "query_embedding": vector,
            "doc_ids": document_ids, "match_count": count,
        }).execute()
        return res.data or []
    except Exception as exc:
        log.warning("[tarika_rag] retrieve failed (error_type=%s)", type(exc).__name__)
        return []