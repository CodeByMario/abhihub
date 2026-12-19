"""SEO Sitemap & Indexability Validator for AbhiHub.

Fetches /sitemap.xml and every sub-sitemap URL, then verifies:
1. HTTP 200 with no redirect.
2. No 'noindex' in X-Robots-Tag header or <meta name="robots">.
3. <link rel="canonical"> equals the URL itself.

Usage:
    python scripts/seo_check.py
    python scripts/seo_check.py --base-url https://www.abhihub.edu.eu.org
"""

import argparse
import os
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import urlparse

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

SM_NS = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}


class _HeadMetaParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.canonicals = []
        self.robots_meta = []

    def handle_starttag(self, tag, attrs):
        tag_l = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        if tag_l == "link":
            rel = attr_map.get("rel", "").lower().split()
            if "canonical" in rel and attr_map.get("href"):
                self.canonicals.append(attr_map["href"].strip())
        elif tag_l == "meta":
            name = attr_map.get("name", "").lower().strip()
            if name in ("robots", "googlebot") and attr_map.get("content"):
                self.robots_meta.append(attr_map["content"].strip().lower())


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _fetch_http(url):
    opener = urllib.request.build_opener(_NoRedirectHandler)
    req = urllib.request.Request(url, headers={"User-Agent": "AbhiHub-SEO-Check/1.0"})
    try:
        with opener.open(req, timeout=15) as resp:
            return resp.status, dict(resp.headers), resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode("utf-8", errors="replace")


def _parse_sitemap_locs(xml_text):
    root = ET.fromstring(xml_text)
    tag = root.tag.split("}")[-1]
    if tag == "sitemapindex":
        return "index", [el.text.strip() for el in root.findall("sm:sitemap/sm:loc", SM_NS) if el.text]
    return "urlset", [el.text.strip() for el in root.findall("sm:url/sm:loc", SM_NS) if el.text]


def run_check(base_url=None, max_urls=None):
    if base_url:
        base_url = base_url.rstrip("/")

        def fetch(url):
            return _fetch_http(url)

        index_url = f"{base_url}/sitemap.xml"
    else:
        import app as app_module

        flask_app = app_module.app
        flask_app.config["TESTING"] = True
        client = flask_app.test_client()
        canonical_base = f"https://{app_module.BASE_DOMAIN}"

        def fetch(url):
            parsed = urlparse(url)
            path = parsed.path or "/"
            if parsed.query:
                path = f"{path}?{parsed.query}"
            resp = client.get(path, base_url=canonical_base, follow_redirects=False)
            return resp.status_code, dict(resp.headers), resp.get_data(as_text=True)

        index_url = f"{canonical_base}/sitemap.xml"

    status, _, body = fetch(index_url)
    if status != 200:
        return [f"Sitemap index {index_url} returned {status}"], 0

    kind, sub_sitemaps = _parse_sitemap_locs(body)
    if kind != "index":
        sub_sitemaps = [index_url]

    all_urls = []
    violations = []

    for sm_url in sub_sitemaps:
        sm_status, _, sm_body = fetch(sm_url)
        if sm_status != 200:
            violations.append(f"[SITEMAP] {sm_url} returned HTTP {sm_status}")
            continue
        _, locs = _parse_sitemap_locs(sm_body)
        for loc in locs:
            if loc not in all_urls:
                all_urls.append(loc)

    if max_urls:
        all_urls = all_urls[:max_urls]

    for url in all_urls:
        st, headers, html = fetch(url)
        if st != 200:
            loc_hdr = headers.get("Location") or headers.get("location")
            extra = f" -> {loc_hdr}" if loc_hdr else ""
            violations.append(f"[STATUS {st}] {url}{extra}")
            continue

        x_robots = (headers.get("X-Robots-Tag") or headers.get("x-robots-tag") or "").lower()
        if "noindex" in x_robots:
            violations.append(f"[X-ROBOTS-TAG noindex] {url} ({x_robots})")

        parser = _HeadMetaParser()
        parser.feed(html)

        for meta_robots in parser.robots_meta:
            if "noindex" in meta_robots:
                violations.append(f"[META noindex] {url} ({meta_robots})")

        if not parser.canonicals:
            violations.append(f"[MISSING CANONICAL] {url}")
        elif parser.canonicals[0] != url:
            violations.append(f"[CANONICAL MISMATCH] {url} != {parser.canonicals[0]}")

    return violations, len(all_urls)


def main():
    parser = argparse.ArgumentParser(description="Validate AbhiHub sitemaps and SEO tags.")
    parser.add_argument("--base-url", default=None, help="Optional live base URL; defaults to Flask test_client.")
    parser.add_argument("--max-urls", type=int, default=None, help="Optional cap on URLs checked.")
    args = parser.parse_args()

    violations, checked = run_check(base_url=args.base_url, max_urls=args.max_urls)
    if violations:
        print(f"FAIL: {len(violations)} SEO violation(s) across {checked} URL(s):")
        for v in violations:
            print(f"  - {v}")
        sys.exit(1)
    print(f"PASS: All {checked} sitemap URL(s) returned 200, indexable, with self-referencing canonical.")


if __name__ == "__main__":
    main()
