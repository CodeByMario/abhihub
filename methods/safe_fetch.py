"""requests.get that validates every redirect target, so an allowed host cannot bounce us inward."""
from urllib.parse import urljoin, urlparse

import requests

STORAGE_SUFFIXES = ('.cloudinary.com', '.googleapis.com', '.supabase.co', '.firebasestorage.app', '.appspot.com')


def is_storage_url(url):
    parsed = urlparse(url)
    host = parsed.hostname or ''
    return parsed.scheme == 'https' and host.endswith(STORAGE_SUFFIXES)


def safe_get(url, max_redirects=3, **kwargs):
    kwargs['allow_redirects'] = False
    for _ in range(max_redirects + 1):
        response = requests.get(url, **kwargs)
        if response.status_code not in (301, 302, 303, 307, 308):
            return response
        url = urljoin(url, response.headers.get('Location', ''))
        response.close()
        if not is_storage_url(url):
            raise ValueError('Blocked redirect to a host that is not trusted storage')
    raise ValueError('Too many redirects')
