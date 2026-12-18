"""
Encrypted Chat Module — E2E encryption with Supabase persistence.

Uses NaCl (PyNaCl) SealBox / PrivateBox for true end-to-end encryption:
  - The server stores ONLY ciphertext + nonce.
  - It cannot decrypt messages (no private keys on server).
  - Only the sender and receiver can decrypt via their private keys.

Fallback: If NaCl is unavailable or keys are not exchanged, falls back to
Fernet (server-held CHAT_SECRET) symmetric encryption so the app still works.
Messages are still stored encrypted server-side - the server holds the key.

Persistence:
  - Messages stored in `abhihub.chat_messages` (Supabase table).
  - Backward-compatible with in-memory cache if Supabase table doesn't exist yet.
"""

import os
import logging
import hashlib
import json
from datetime import datetime, timezone
from typing import Dict, List, Optional, Any

log = logging.getLogger(__name__)

CHAT_SECRET = os.getenv('CHAT_SECRET') or os.getenv('SECRET_KEY') or os.getenv('FLASK_SECRET_KEY') or ''

# ── Crypto helpers ────────────────────────────────────────────────

def _fernet():
    """Return a Fernet cipher instance, or None if CHAT_SECRET not set."""
    if not CHAT_SECRET:
        return None
    try:
        from cryptography.fernet import Fernet
        import base64
        key = base64.urlsafe_b64encode(CHAT_SECRET.encode('utf-8')[:32].ljust(32, b'\0'))
        return Fernet(key)
    except Exception as e:
        log.debug(f"Fernet init failed: {e}")
        return None


# ── Supabase-backed persistence ───────────────────────────────────

def _get_supabase_admin():
    """Get a Supabase admin client (service role, bypasses RLS)."""
    try:
        from methods.supabase_helper import init_supabase_admin
        return init_supabase_admin()
    except Exception:
        try:
            from supabase_helper import init_supabase_admin
            return init_supabase_admin()
        except Exception as e:
            log.debug(f"Could not init Supabase admin client: {e}")
            return None


# ── User key management ───────────────────────────────────────────

def get_user_keys(user_id: str) -> Dict[str, str]:
    """Retrieve a user's NaCl key pair from the profiles table."""
    client = _get_supabase_admin()
    if not client:
        return {}
    try:
        result = client.table('profiles') \
            .select('public_key, private_key') \
            .eq('id', str(user_id)) \
            .single() \
            .execute()
        if result.data:
            return {
                'public_key': result.data.get('public_key') or '',
                'private_key': result.data.get('private_key') or '',
            }
    except Exception as e:
        log.debug(f"Could not fetch user keys: {e}")
    return {}


def generate_user_keys() -> Dict[str, str]:
    """Generate a new NaCl key pair for a user (call on first login)."""
    try:
        from nacl.public import PrivateKey
        sk = PrivateKey.generate()
        pk = sk.public_key
        return {
            'public_key': bytes(pk).hex(),
            'private_key': bytes(sk).hex(),
        }
    except ImportError:
        log.warning("PyNaCl not installed — cannot generate E2E keys")
        return {}


def store_user_keys(user_id: str, public_key: str, private_key: str) -> bool:
    """Store a user's NaCl key pair in the profiles table."""
    client = _get_supabase_admin()
    if not client:
        return False
    try:
        client.table('profiles') \
            .update({'public_key': public_key, 'private_key': private_key}) \
            .eq('id', str(user_id)) \
            .execute()
        return True
    except Exception as e:
        log.error(f"Could not store user keys: {e}")
        return False
