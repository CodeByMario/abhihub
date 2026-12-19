"""
methods/queue_manager.py — Load-Aware Serverless Queue System
=============================================================
Manages free AI pool token bucket (<=15 req/min, 900/1000 daily pool cap),
Redis sorted set queue, heartbeat tab eviction, and single-use atomic tickets.
"""
import os
import time
import uuid
import logging
from datetime import datetime, timezone
from typing import Optional, Dict, Any, Tuple
from methods.redis_client import get_redis_client
from methods.load_governor import get_user_tier, get_load_state, is_free_cpu_exceeded

logger = logging.getLogger("queue.manager")

# Free AI Pool limits
MAX_REQS_PER_MIN = int(os.getenv("MAX_FREE_AI_PER_MIN", 15))
DAILY_FREE_POOL_CAP = int(os.getenv("DAILY_FREE_AI_POOL", 900))
TICKET_TTL_SECONDS = 90
HEARTBEAT_TTL_SECONDS = 30
VIP_SCORE_BONUS_SECONDS = 60.0  # Moves VIP up by ~1 minute in line for heavy jobs


def _get_utc_date() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def _get_minute_key() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d-%H-%M")


def get_daily_free_pool_used() -> int:
    """Returns total free AI queries used today."""
    try:
        r = get_redis_client()
        raw = r.get(f"pool:free_ai:{_get_utc_date()}")
        return int(raw or 0)
    except Exception:
        return 0


def get_minute_reqs_used() -> int:
    """Returns free AI queries admitted in the current minute."""
    try:
        r = get_redis_client()
        raw = r.get(f"rate:free_ai:{_get_minute_key()}")
        return int(raw or 0)
    except Exception:
        return 0


def _effective_per_min_limit(load_state: Optional[str] = None) -> int:
    """Scale free-tier per-minute admission rate by CPU load state."""
    state = load_state or get_load_state()
    if state == "red":
        return max(1, MAX_REQS_PER_MIN // 7)   # 2/min at default 15
    if state == "yellow":
        return max(1, MAX_REQS_PER_MIN // 3)   # 5/min at default 15
    return MAX_REQS_PER_MIN


def _try_admit_capacity() -> bool:
    """
    Atomically attempts to consume 1 slot from both minute bucket and daily pool.
    Rolls back if either limit is breached.
    """
    r = get_redis_client()
    min_key = f"rate:free_ai:{_get_minute_key()}"
    pool_key = f"pool:free_ai:{_get_utc_date()}"
    per_min_cap = _effective_per_min_limit()

    # Check daily pool first
    curr_pool = int(r.get(pool_key) or 0)
    if curr_pool >= DAILY_FREE_POOL_CAP:
        return False

    # Check minute bucket
    curr_min = int(r.get(min_key) or 0)
    if curr_min >= per_min_cap:
        return False

    # Atomically increment minute counter
    new_min = r.incr(min_key)
    r.expire(min_key, 120)  # expire after 2 minutes
    if new_min > per_min_cap:
        # Exceeded: roll back
        r.incrby(min_key, -1)
        return False

    # Atomically increment daily counter
    new_pool = r.incr(pool_key)
    r.expire(pool_key, 172800)  # 48h
    if new_pool > DAILY_FREE_POOL_CAP:
        # Exceeded: roll back both
        r.incrby(pool_key, -1)
        r.incrby(min_key, -1)
        return False

    return True


def create_single_use_ticket(uid: Optional[str] = None, qid: Optional[str] = None, op: str = "ai") -> str:
    """Generate a single-use ticket bound to uid and op with 90s TTL."""
    r = get_redis_client()
    ticket_id = f"tkt_{uuid.uuid4().hex}"
    payload = f"{uid or 'anon'}:{op}:{qid or 'direct'}:{time.time()}"
    r.setex(f"ticket:ai:{ticket_id}", TICKET_TTL_SECONDS, payload)
    return ticket_id


def consume_ticket(ticket_id: str, uid: Optional[str] = None, op: str = "ai") -> bool:
    """
    Atomically consumes a single-use ticket using GETDEL.
    Verifies uid and op binding when uid is provided.
    """
    if not ticket_id:
        return False
    try:
        r = get_redis_client()
        val = r.getdel(f"ticket:ai:{ticket_id}")
        if val is None:
            return False
        parts = str(val).split(":", 3)
        if len(parts) >= 2:
            ticket_uid, ticket_op = parts[0], parts[1]
            if ticket_op != op:
                return False
            if uid is not None and ticket_uid != "anon" and ticket_uid != str(uid):
                return False
        return True
    except Exception as e:
        logger.warning("[QUEUE] Ticket consumption error: %s", e)
        return False


def prune_ghost_users(queue_key: str = "queue:ai", limit: int = 100):
    """Prune queue entries whose heartbeat has expired (>30s inactive)."""
    try:
        r = get_redis_client()
        top_candidates = r.zrange(queue_key, 0, limit - 1)
        for cand in top_candidates:
            if not r.get(f"queue:hb:{cand}"):
                r.zrem(queue_key, cand)
                r.delete(f"queue:meta:{cand}")
                logger.info("[QUEUE] Dropped abandoned queue entry: %s", cand)
    except Exception as e:
        logger.debug("[QUEUE] Ghost pruning skipped: %s", e)


def _extract_uid(user: Any) -> Optional[str]:
    if isinstance(user, dict):
        return user.get('uid') or user.get('id') or user.get('email')
    if hasattr(user, 'uid'):
        return getattr(user, 'uid')
    return None


def _waiting_payload(rank: int, qid: Optional[str] = None) -> Dict[str, Any]:
    position = rank + 1
    load_state = get_load_state()
    per_min_cap = _effective_per_min_limit(load_state)
    sec_per_slot = max(4, 60 // per_min_cap)
    eta_s = position * sec_per_slot
    poll_in = 2 if (position <= 2 and load_state == "green") else min(15, max(3, position * 2))
    res: Dict[str, Any] = {
        "status": "waiting",
        "position": position,
        "eta_s": eta_s,
        "poll_in": poll_in,
        "load_state": load_state
    }
    if qid is not None:
        res["qid"] = qid
    return res


def join_queue(user: Any, op: str = "ai") -> Dict[str, Any]:
    """
    Join the queue for an operation.
    Returns:
      {"status": "ready", "ticket": tkt, "expires_in": 90}
      {"status": "waiting", "qid": qid, "position": pos, "eta_s": eta, "poll_in": sec}
      {"status": "exhausted", "options": ["webllm", "byok", "premium"]}
    """
    tier = get_user_tier(user)
    uid = _extract_uid(user)

    # Premium users skip queue entirely
    if tier == 'premium':
        ticket = create_single_use_ticket(uid=uid, qid='vip', op=op)
        return {
            "status": "ready",
            "ticket": ticket,
            "expires_in": TICKET_TTL_SECONDS,
            "tier": "premium"
        }

    # Check if daily pool is exhausted
    if get_daily_free_pool_used() >= DAILY_FREE_POOL_CAP:
        return {
            "status": "exhausted",
            "message": "Daily free AI capacity is fully exhausted.",
            "options": ["webllm", "byok", "premium"]
        }

    r = get_redis_client()
    queue_key = f"queue:{op}"

    # Prune expired ghosts before checking fast-path or reusing session
    prune_ghost_users(queue_key)

    # Reuse existing active queue entry for this user to prevent duplicate-qid flooding
    if uid:
        existing_qid = r.get(f"queue:user:{op}:{uid}")
        if existing_qid:
            existing_rank = r.zrank(queue_key, existing_qid)
            if existing_rank is not None and r.get(f"queue:hb:{existing_qid}"):
                r.setex(f"queue:hb:{existing_qid}", HEARTBEAT_TTL_SECONDS, str(time.time()))
                return _waiting_payload(existing_rank, qid=existing_qid)
            r.delete(f"queue:user:{op}:{uid}")

    # If CPU < 30% free cap, queue is empty, and rate capacity is available -> admit immediately
    if not is_free_cpu_exceeded() and r.zcard(queue_key) == 0 and _try_admit_capacity():
        ticket = create_single_use_ticket(uid=uid, qid='direct', op=op)
        return {
            "status": "ready",
            "ticket": ticket,
            "expires_in": TICKET_TTL_SECONDS
        }

    # Otherwise, join the queue
    qid = f"q_{uuid.uuid4().hex[:12]}"
    score = time.time()
    if tier in ('pro', 'vip'):
        score -= VIP_SCORE_BONUS_SECONDS

    r.zadd(queue_key, {qid: score})
    r.setex(f"queue:hb:{qid}", HEARTBEAT_TTL_SECONDS, str(time.time()))
    r.setex(f"queue:meta:{qid}", 3600, str(uid or 'anon'))
    if uid:
        r.setex(f"queue:user:{op}:{uid}", 3600, qid)

    rank = r.zrank(queue_key, qid) or 0
    return _waiting_payload(rank, qid=qid)


def check_queue_status(qid: str, op: str = "ai", uid: Optional[str] = None) -> Dict[str, Any]:
    """
    Check status of a queued request.
    Refreshes heartbeat and admits when at the front of queue.
    """
    r = get_redis_client()
    queue_key = f"queue:{op}"

    owner_uid = r.get(f"queue:meta:{qid}")
    if uid is not None and owner_uid and owner_uid != "anon" and owner_uid != str(uid):
        return {"status": "expired", "message": "Queue session does not match user."}

    rank = r.zrank(queue_key, qid)
    if rank is None:
        return {"status": "expired", "message": "Queue session expired or was dropped."}

    # Refresh heartbeat
    r.setex(f"queue:hb:{qid}", HEARTBEAT_TTL_SECONDS, str(time.time()))

    # Prune ghost entries ahead of this qid and re-evaluate rank
    prune_ghost_users(queue_key)
    rank = r.zrank(queue_key, qid)
    if rank is None:
        return {"status": "expired", "message": "Queue session expired."}

    if rank == 0 and not is_free_cpu_exceeded() and _try_admit_capacity():
        r.zrem(queue_key, qid)
        r.delete(f"queue:hb:{qid}", f"queue:meta:{qid}")
        if owner_uid and owner_uid != "anon":
            r.delete(f"queue:user:{op}:{owner_uid}")
        ticket_uid = owner_uid if (owner_uid and owner_uid != "anon") else uid
        ticket = create_single_use_ticket(uid=ticket_uid, qid=qid, op=op)
        return {
            "status": "ready",
            "ticket": ticket,
            "expires_in": TICKET_TTL_SECONDS
        }

    return _waiting_payload(rank)


def leave_queue(qid: str, op: str = "ai", uid: Optional[str] = None) -> bool:
    """Explicitly remove a user's queue entry on cancel or tab unload."""
    if not qid:
        return False
    try:
        r = get_redis_client()
        owner_uid = r.get(f"queue:meta:{qid}")
        if uid is not None and owner_uid and owner_uid != "anon" and owner_uid != str(uid):
            return False
        r.zrem(f"queue:{op}", qid)
        r.delete(f"queue:hb:{qid}", f"queue:meta:{qid}")
        target_uid = owner_uid if (owner_uid and owner_uid != "anon") else uid
        if target_uid:
            r.delete(f"queue:user:{op}:{target_uid}")
        return True
    except Exception as e:
        logger.debug("[QUEUE] leave_queue error: %s", e)
        return False
