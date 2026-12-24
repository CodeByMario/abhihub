"""Short-lived upload progress shared through the existing Redis client."""

from methods.redis_client import cache_get_json, cache_set_json


def _key(user_id, upload_id):
    return f"upload:progress:{user_id}:{upload_id}"


def set_upload_stage(user_id, upload_id, stage):
    if user_id and upload_id:
        cache_set_json(_key(user_id, upload_id), {"stage": stage}, ttl_seconds=900)


def get_upload_stage(user_id, upload_id):
    if not user_id:
        return None
    return cache_get_json(_key(user_id, upload_id))
