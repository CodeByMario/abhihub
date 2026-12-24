"""Normalize upload form metadata."""

import re


def parse_upload_units(values):
    """Accept repeated fields, comma-separated units, and the All Units label."""
    parts = [part.strip() for value in values for part in value.split(',') if part.strip()]
    if any(part.lower() in ('all', 'all units') for part in parts):
        return list(range(1, 6))
    return sorted({int(match.group(1)) for part in parts
                   if (match := re.fullmatch(r'(?:unit\s*)?([1-5])', part, re.I))})
