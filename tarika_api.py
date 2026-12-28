"""Tarika chat blueprint. app.register_blueprint(tarika_bp)"""
import os, requests
from datetime import datetime, timedelta, timezone
from flask import Blueprint, request, jsonify, session, render_template
from supabase import create_client

tarika_bp = Blueprint("tarika", __name__)
db = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_ROLE_KEY"]).schema("abhihub")

LIMIT = int(os.getenv("TARIKA_TOKEN_LIMIT", 50000))   # tokens per window
HOURS = int(os.getenv("TARIKA_WINDOW_HOURS", 5))
RPM = int(os.getenv("TARIKA_RPM", 8))                 # requests per minute
MAX_OUT = int(os.getenv("TARIKA_MAX_OUTPUT", 1500))

CHOICES_RULE = """
When you need the student to pick something, end your reply with exactly:
```choices
{"question": "...", "options": ["...", "..."]}
```
Use 2 to 4 short options. Otherwise never output this block."""

def uid():
    return str(session.get("user_id") or "")          # match your login code

def system_prompt():
    # Plug in your Tarika prompt + this student's notes / PYQs here.
    return os.getenv("TARIKA_SYSTEM_PROMPT", "You are Tarika, a friendly classmate.") + CHOICES_RULE

def call_model(messages, max_out):
    """OpenAI-compatible format. Adjust for other providers."""
    r = requests.post(os.environ["TARIKA_API_URL"], timeout=55,
        headers={"Authorization": f"Bearer {os.environ['TARIKA_API_KEY']}"},
        json={"model": os.environ["TARIKA_MODEL"], "messages": messages, "max_tokens": max_out})
    r.raise_for_status()
    d = r.json(); c = d["choices"][0]; u = d.get("usage") or {}
    return (c["message"]["content"] or "", u.get("prompt_tokens"), u.get("completion_tokens"),
            c.get("finish_reason") == "length")

@tarika_bp.get("/tarika")
def page():
    return render_template("tarika.html") if uid() else ("Log in first", 401)

@tarika_bp.get("/api/tarika/usage")
def usage():
    if not uid(): return jsonify(error="Log in first"), 401
    q = db.table("tarika_quota").select("*").eq("user_id", uid()).execute().data
    used, resets = 0, None
    if q:
        end = datetime.fromisoformat(q[0]["window_start"]) + timedelta(hours=HOURS)
        if end > datetime.now(timezone.utc):
            used, resets = q[0]["used"], end.isoformat()
    history = (db.table("tarika_usage").select("created_at,input_tokens,output_tokens")
               .eq("user_id", uid()).order("created_at", desc=True).limit(20).execute().data)
    return jsonify(limit=LIMIT, used=used, remaining=max(0, LIMIT - used),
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

    res = db.rpc("tarika_reserve", {"p_user": uid(), "p_in": est_in, "p_max_out": MAX_OUT,
                 "p_limit": LIMIT, "p_hours": HOURS, "p_rpm": RPM}).execute().data
    if not res["ok"]: return jsonify(res), 429

    tin = tout = 0
    try:
        text, pin, pout, cut = call_model(msgs, res["max_out"])
        tin = pin if pin is not None else est_in
        tout = pout if pout is not None else len(text) // 3
    except Exception:
        return jsonify(error="Tarika couldn't answer. Try again."), 502
    finally:
        db.rpc("tarika_settle", {"p_user": uid(), "p_window": res["window_start"],
               "p_reserved": res["reserved"], "p_usage": res["usage_id"],
               "p_in": tin, "p_out": tout}).execute()
    return jsonify(reply=text, truncated=cut)
