"""Tarika chat blueprint. app.register_blueprint(tarika_bp)"""
import os, requests
from datetime import datetime, timedelta, timezone
from flask import Blueprint, request, jsonify, session, render_template
from supabase import create_client
from routes.auth import auth_required, admin_required, log_admin_action

tarika_bp = Blueprint("tarika", __name__)
_db = None

def get_db():
    global _db
    if _db is None:
        url = os.environ.get("SUPABASE_URL")
        key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
        if url and key:
            _db = create_client(url, key).schema("abhihub")
        else:
            from methods.supabase_helper import init_supabase
            _db = init_supabase().schema("abhihub")
    return _db

LIMIT = int(os.getenv("TARIKA_TOKEN_LIMIT", 50000))   # tokens per window
HOURS = int(os.getenv("TARIKA_WINDOW_HOURS", 5))
RPM = int(os.getenv("TARIKA_RPM", 8))                 # requests per minute
MAX_OUT = int(os.getenv("TARIKA_MAX_OUTPUT", 1500))

PLATFORM_KEY_NAMES = (
    "OPENROUTER_API_KEY",
    "INCEPTION_API_KEY",
    "GEMINI_API_KEY",
    "NVIDIA_API_KEY",
    "TARIKA_API_KEY",
    "TARIKA_API_URL",
    "TARIKA_MODEL",
)

def get_platform_key(name: str, default: str = "") -> str:
    try:
        rows = get_db().table("tarika_settings").select("value").eq("key", name).execute().data
        if rows and rows[0].get("value"):
            val = str(rows[0]["value"])
            os.environ[name] = val
            return val
    except Exception:
        pass
    return os.environ.get(name, default)


def sync_platform_keys_to_env() -> None:
    try:
        rows = get_db().table("tarika_settings").select("key,value").execute().data or []
        for r in rows:
            if r.get("key") in PLATFORM_KEY_NAMES and r.get("value"):
                os.environ[r["key"]] = str(r["value"])
    except Exception:
        pass

def record_tarika_event(
    user_id: str,
    message: str,
    reply: str = "",
    tokens_in: int = 0,
    tokens_out: int = 0,
    status: str = "ok",
    error_message: str | None = None,
    provider: str | None = None,
    model: str | None = None,
    endpoint: str = "/api/ai/chat",
) -> None:
    try:
        now = datetime.now(timezone.utc).isoformat()
        get_db().table("tarika_usage").insert({
            "user_id": str(user_id or "anon"),
            "window_start": now,
            "input_tokens": max(0, int(tokens_in or 0)),
            "output_tokens": max(0, int(tokens_out or 0)),
            "messages": [{"role": "user", "content": str(message or "")[:8000]}],
            "reply": (reply or None),
            "status": status,
            "error_message": (str(error_message)[:500] if error_message else None),
            "provider": provider,
            "model": model,
            "endpoint": endpoint,
        }).execute()
    except Exception:
        pass

CHOICES_RULE = """
When you need the student to pick something, end your reply with exactly:
```choices
{"question": "...", "options": ["...", "..."]}
```
Use 2 to 4 short options. Otherwise never output this block."""

def uid():
    u = session.get("user") or {}
    return str(session.get("user_id") or u.get("uid") or u.get("email") or "")

def system_prompt():
    # Plug in your Tarika prompt + this student's notes / PYQs here.
    return os.getenv("TARIKA_SYSTEM_PROMPT", "You are Tarika, a friendly classmate.") + CHOICES_RULE

def call_model(messages, max_out):
    """Use TARIKA_API_URL/KEY if set, otherwise fall back to all deployment keys & live free models."""
    sync_platform_keys_to_env()
    api_url = get_platform_key("TARIKA_API_URL")
    api_key = get_platform_key("TARIKA_API_KEY")
    model_name = get_platform_key("TARIKA_MODEL")
    if api_url and api_key and model_name:
        try:
            r = requests.post(api_url, timeout=55,
                headers={"Authorization": f"Bearer {api_key}"},
                json={"model": model_name, "messages": messages, "max_tokens": max_out})
            r.raise_for_status()
            d = r.json(); c = d["choices"][0]; u = d.get("usage") or {}
            return (c["message"]["content"] or "", u.get("prompt_tokens"), u.get("completion_tokens"),
                    c.get("finish_reason") == "length")
        except Exception:
            pass
    from methods.ai_provider import resolve_provider
    adapter, _ = resolve_provider({"ai_provider": "openrouter"})
    resp = adapter.complete(messages, max_tokens=max_out, temperature=0.4)
    return (resp.text, resp.tokens_in, resp.tokens_out, resp.finish_reason == "length")

@tarika_bp.get("/tarika")
def page():
    return render_template("tarika.html") if uid() else ("Log in first", 401)

@tarika_bp.get("/api/tarika/usage")
def usage():
    if not uid(): return jsonify(error="Log in first"), 401
    db = get_db()
    q = db.table("tarika_quota").select("*").eq("user_id", uid()).execute().data
    used, resets, eff_limit = 0, None, LIMIT
    if q:
        if q[0].get("token_limit") is not None:
            eff_limit = int(q[0]["token_limit"])
        end = datetime.fromisoformat(q[0]["window_start"]) + timedelta(hours=HOURS)
        if end > datetime.now(timezone.utc):
            used, resets = q[0]["used"], end.isoformat()
    history = (db.table("tarika_usage").select("created_at,input_tokens,output_tokens")
               .eq("user_id", uid()).order("created_at", desc=True).limit(20).execute().data)
    return jsonify(limit=eff_limit, used=used, remaining=max(0, eff_limit - used),
                   resets_at=resets, window_hours=HOURS, history=history)

@tarika_bp.post("/api/tarika/chat")
def chat():
    if not uid(): return jsonify(error="Log in first"), 401
    body = request.get_json(silent=True) or {}
    msgs = [{"role": m["role"], "content": str(m.get("content", ""))[:8000]}
            for m in body.get("messages", [])[-12:]
            if isinstance(m, dict) and m.get("role") in ("user", "assistant")]
    if not msgs: return jsonify(error="Type a message"), 400
    if body.get("continue"):
        msgs.append({"role": "user", "content": "Continue exactly where you stopped. Do not repeat anything."})
    msgs.insert(0, {"role": "system", "content": system_prompt()})
    est_in = sum(len(m["content"]) for m in msgs) // 3

    db = get_db()
    res = db.rpc("tarika_reserve", {"p_user": uid(), "p_in": est_in, "p_max_out": MAX_OUT,
                 "p_limit": LIMIT, "p_hours": HOURS, "p_rpm": RPM, "p_messages": msgs[1:]}).execute().data
    if isinstance(res, list):
        res = res[0] if res else {"ok": False, "error": "Quota check failed"}
    if not res["ok"]: return jsonify(res), 429

    tin = tout = 0
    text, status, err_msg = "", "ok", None
    try:
        text, pin, pout, cut = call_model(msgs, res["max_out"])
        tin = pin if pin is not None else est_in
        tout = pout if pout is not None else len(text) // 3
    except Exception as exc:
        status, err_msg = "error", f"{type(exc).__name__}: {exc}"[:500]
        return jsonify(error="Tarika couldn't answer. Try again."), 502
    finally:
        db.rpc("tarika_settle", {"p_user": uid(), "p_window": res["window_start"],
               "p_reserved": res["reserved"], "p_usage": res["usage_id"],
               "p_in": tin, "p_out": tout, "p_reply": text or None, "p_status": status}).execute()
        if err_msg:
            try:
                db.table("tarika_usage").update({"error_message": err_msg}).eq("id", res["usage_id"]).execute()
            except Exception:
                pass
    return jsonify(reply=text, truncated=cut)


@tarika_bp.get("/admin/tarika")
@auth_required
@admin_required
def admin_tarika_page():
    return render_template("admin/tarika_monitor.html", default_limit=LIMIT, window_hours=HOURS)


@tarika_bp.get("/api/admin/tarika/chats")
@auth_required
@admin_required
def admin_tarika_chats():
    db = get_db()
    user_filter = (request.args.get("user_id") or "").strip()
    status_filter = (request.args.get("status") or "").strip()
    row_limit = min(200, max(1, int(request.args.get("limit") or 50)))

    cq = db.table("tarika_usage").select(
        "id,user_id,window_start,input_tokens,output_tokens,messages,reply,status,error_message,provider,model,endpoint,created_at"
    ).order("created_at", desc=True).limit(row_limit)
    if user_filter:
        cq = cq.eq("user_id", user_filter)
    if status_filter:
        cq = cq.eq("status", status_filter)
    chats = cq.execute().data or []

    qq = db.table("tarika_quota").select("user_id,window_start,used,token_limit").order("used", desc=True)
    if user_filter:
        qq = qq.eq("user_id", user_filter)
    now = datetime.now(timezone.utc)
    quotas = []
    for row in (qq.execute().data or []):
        eff = int(row["token_limit"]) if row.get("token_limit") is not None else LIMIT
        end = datetime.fromisoformat(row["window_start"]) + timedelta(hours=HOURS)
        active = end > now
        quotas.append({
            "user_id": row["user_id"],
            "used": row["used"] if active else 0,
            "token_limit": row.get("token_limit"),
            "effective_limit": eff,
            "resets_at": end.isoformat() if active else None,
        })
    return jsonify(success=True, default_limit=LIMIT, window_hours=HOURS, chats=chats, quotas=quotas)


@tarika_bp.post("/api/admin/tarika/limit")
@auth_required
@admin_required
def admin_tarika_set_limit():
    body = request.get_json(silent=True) or {}
    target_user = str(body.get("user_id") or "").strip()
    if not target_user:
        return jsonify(error="user_id is required"), 400
    raw_limit = body.get("token_limit")
    if raw_limit in (None, ""):
        token_limit = None
    else:
        try:
            token_limit = int(raw_limit)
            if token_limit < 0:
                raise ValueError
        except (TypeError, ValueError):
            return jsonify(error="token_limit must be a non-negative integer or null"), 400

    db = get_db()
    existing = db.table("tarika_quota").select("user_id").eq("user_id", target_user).execute().data
    if existing:
        db.table("tarika_quota").update({"token_limit": token_limit}).eq("user_id", target_user).execute()
    else:
        db.table("tarika_quota").insert({
            "user_id": target_user,
            "window_start": datetime.now(timezone.utc).isoformat(),
            "used": 0,
            "token_limit": token_limit,
        }).execute()
    try:
        log_admin_action("tarika_set_limit", target_user=target_user, details={"token_limit": token_limit})
    except Exception:
        pass
    return jsonify(success=True, user_id=target_user, token_limit=token_limit)


@tarika_bp.get("/api/admin/tarika/keys")
@auth_required
@admin_required
def admin_tarika_get_keys():
    db = get_db()
    rows = db.table("tarika_settings").select("key,value,updated_at,updated_by").execute().data or []
    overrides = {r["key"]: r for r in rows}
    keys = []
    for name in PLATFORM_KEY_NAMES:
        ov = overrides.get(name)
        val = (ov.get("value") if ov and ov.get("value") else os.environ.get(name, ""))
        keys.append({
            "key": name,
            "value": val,
            "source": "db" if (ov and ov.get("value")) else ("env" if os.environ.get(name) else "unset"),
            "updated_at": ov.get("updated_at") if ov else None,
            "updated_by": ov.get("updated_by") if ov else None,
        })
    return jsonify(success=True, keys=keys)


@tarika_bp.post("/api/admin/tarika/keys")
@auth_required
@admin_required
def admin_tarika_set_key():
    body = request.get_json(silent=True) or {}
    key_name = str(body.get("key") or "").strip()
    if key_name not in PLATFORM_KEY_NAMES:
        return jsonify(error="Unsupported key"), 400
    val = body.get("value")
    val_str = str(val).strip() if val is not None else ""
    u = session.get("user") or {}
    admin_id = str(u.get("email") or u.get("uid") or session.get("user_id") or "admin")
    db = get_db()
    if val_str:
        db.table("tarika_settings").upsert({
            "key": key_name,
            "value": val_str,
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "updated_by": admin_id,
        }, on_conflict="key").execute()
        os.environ[key_name] = val_str
    else:
        db.table("tarika_settings").delete().eq("key", key_name).execute()
    try:
        log_admin_action("tarika_set_key", target_user=key_name, details={"cleared": not bool(val_str)})
    except Exception:
        pass
    return jsonify(success=True, key=key_name, cleared=not bool(val_str))
