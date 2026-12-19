import os
import re
from datetime import datetime
from functools import wraps
from flask import (
    Blueprint, current_app, request, make_response,
    send_from_directory, send_file, abort, jsonify
)
from methods.supabase_helper import get_sitemap_urls
from methods.seo_helper import is_resource_indexable

seo_bp = Blueprint('seo', __name__)

BASE_DOMAIN = os.getenv('CANONICAL_HOST', os.getenv('BASE_DOMAIN', 'www.abhihub.edu.eu.org')).strip().lower()
if BASE_DOMAIN == 'abhihub.edu.eu.org':
    BASE_DOMAIN = 'www.abhihub.edu.eu.org'
INDEXNOW_KEY = os.getenv('INDEX_NOW_BING_API_KEY', '').strip()

_SITEMAP_REGISTRY = {}


def sitemap_page(priority="0.80", changefreq="weekly"):
    """Mark a static Flask view as eligible for inclusion in the sitemap."""
    def decorator(view_func):
        _SITEMAP_REGISTRY[view_func.__name__] = {
            "priority": priority,
            "changefreq": changefreq,
        }

        @wraps(view_func)
        def wrapper(*args, **kwargs):
            return view_func(*args, **kwargs)
        return wrapper
    return decorator


def slugify(text):
    """Normalize names into canonical SEO slugs."""
    if not text:
        return ""
    text = text.lower().strip()
    text = re.sub(r'[^a-z0-9\s-]', '', text)
    text = re.sub(r'[\s-]+', '-', text)
    return text.strip('-')


@seo_bp.route('/<key>.txt')
def indexnow_key_file(key):
    """Serve the IndexNow key verification file dynamically based on .env configuration."""
    if INDEXNOW_KEY and key == INDEXNOW_KEY:
        return INDEXNOW_KEY, 200, {'Content-Type': 'text/plain; charset=utf-8'}
    abort(404)


@seo_bp.route('/ads.txt')
def ads_txt():
    return "google.com, pub-8274846157272362, DIRECT, f08c47fec0942fa0", 200, {'Content-Type': 'text/plain'}


@seo_bp.route('/robots.txt')
def robots_txt():
    """Expose crawler directives with a sitemap URL for the canonical host."""
    with open(os.path.join(current_app.root_path, 'robots.txt'), encoding='utf-8') as robots_file:
        robots_content = robots_file.read()
    robots_content = re.sub(
        r'^Sitemap:\s*.*$',
        f"Sitemap: https://{BASE_DOMAIN}/sitemap.xml",
        robots_content,
        flags=re.MULTILINE,
    )
    response = make_response(robots_content)
    response.headers['Content-Type'] = 'text/plain; charset=utf-8'
    return response


@seo_bp.route('/llms.txt')
def llms_txt():
    """GEO signal file for AI model crawlers (GPTBot, PerplexityBot, ClaudeBot, Gemini)."""
    return send_from_directory('static', 'llms.txt', mimetype='text/plain')


@seo_bp.route('/manifest.json')
def premium_manifest():
    return send_file('static/manifest.json', mimetype='application/manifest+json')


@seo_bp.route('/screenshots/<path:filename>')
def serve_screenshot(filename):
    return send_from_directory('static/screenshots', filename)


@seo_bp.route('/favicon.ico')
def favicon():
    return send_file('static/images/favicon.ico', mimetype='image/vnd.microsoft.icon')


@seo_bp.route('/.well-known/appspecific/com.chrome.devtools.json')
def chrome_devtools_json():
    return jsonify({}), 200


# ==============================================================================
# Central OpenGraph Image Generation Endpoints (1200x630 Branded PNGs)
# ==============================================================================

@seo_bp.route('/api/og/home.png')
@seo_bp.route('/api/og/home')
def og_image_home():
    from methods.og_engine import generate_home_og
    img_bytes = generate_home_og()
    resp = make_response(img_bytes)
    resp.headers['Content-Type'] = 'image/png'
    resp.headers['Cache-Control'] = 'public, max-age=86400, stale-while-revalidate=604800'
    return resp


@seo_bp.route('/api/og/college/<college_slug>.png')
@seo_bp.route('/api/og/college/<college_slug>')
def og_image_college(college_slug):
    import app
    from methods.og_engine import generate_college_og
    clean_slug = college_slug.strip().lower()
    college_data = {'name': clean_slug.upper(), 'abbreviation': clean_slug.upper(), 'city': 'India'}
    try:
        getter = getattr(app, 'get_college_by_slug', None)
        if getter:
            c_obj = getter(clean_slug)
            if c_obj:
                college_data = c_obj
    except Exception:
        pass
    img_bytes = generate_college_og(college_data)
    resp = make_response(img_bytes)
    resp.headers['Content-Type'] = 'image/png'
    resp.headers['Cache-Control'] = 'public, max-age=86400, stale-while-revalidate=604800'
    return resp


@seo_bp.route('/api/og/profile/<username>.png')
@seo_bp.route('/api/og/profile/<username>')
def og_image_profile(username):
    from methods.og_engine import generate_profile_og
    clean_user = username.strip().lstrip('@').lower()
    user_data = {'username': clean_user, 'full_name': clean_user.capitalize(), 'college': 'AbhiHub Contributor'}
    img_bytes = generate_profile_og(user_data)
    resp = make_response(img_bytes)
    resp.headers['Content-Type'] = 'image/png'
    resp.headers['Cache-Control'] = 'public, max-age=86400, stale-while-revalidate=604800'
    return resp


@seo_bp.route('/api/og/leaderboard.png')
@seo_bp.route('/api/og/leaderboard')
def og_image_leaderboard():
    from methods.og_engine import generate_leaderboard_og
    img_bytes = generate_leaderboard_og()
    resp = make_response(img_bytes)
    resp.headers['Content-Type'] = 'image/png'
    resp.headers['Cache-Control'] = 'public, max-age=86400, stale-while-revalidate=604800'
    return resp


@seo_bp.route('/api/og/ambassador.png')
@seo_bp.route('/api/og/ambassador')
def og_image_ambassador():
    from methods.og_engine import generate_ambassador_og
    img_bytes = generate_ambassador_og()
    resp = make_response(img_bytes)
    resp.headers['Content-Type'] = 'image/png'
    resp.headers['Cache-Control'] = 'public, max-age=86400, stale-while-revalidate=604800'
    return resp


@seo_bp.route('/api/og/page/<page_name>.png')
@seo_bp.route('/api/og/page/<page_name>')
def og_image_page(page_name):
    from methods.og_engine import generate_static_page_og
    clean = page_name.replace('-', ' ').title()
    img_bytes = generate_static_page_og(clean, f'AbhiHub Academic Platform - {clean}')
    resp = make_response(img_bytes)
    resp.headers['Content-Type'] = 'image/png'
    resp.headers['Cache-Control'] = 'public, max-age=86400, stale-while-revalidate=604800'
    return resp


@seo_bp.route('/api/og/default.png')
@seo_bp.route('/api/og/default')
def og_image_default():
    from methods.og_engine import generate_default_og
    img_bytes = generate_default_og()
    resp = make_response(img_bytes)
    resp.headers['Content-Type'] = 'image/png'
    resp.headers['Cache-Control'] = 'public, max-age=86400, stale-while-revalidate=604800'
    return resp


import xml.etree.ElementTree as ET


def _build_sitemap_index_xml(sitemaps):
    """Generate well-formed XML sitemap index using ElementTree."""
    root = ET.Element('sitemapindex', xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for sm in sitemaps:
        sm_elem = ET.SubElement(root, 'sitemap')
        ET.SubElement(sm_elem, 'loc').text = sm['loc']
        if sm.get('lastmod'):
            ET.SubElement(sm_elem, 'lastmod').text = str(sm['lastmod'])[:10]
    xml_body = ET.tostring(root, encoding='utf-8')
    return b'<?xml version="1.0" encoding="UTF-8"?>\n' + xml_body


def _build_urlset_xml(urls):
    """Generate well-formed XML urlset sitemap using ElementTree."""
    root = ET.Element('urlset', xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for u in urls:
        u_elem = ET.SubElement(root, 'url')
        ET.SubElement(u_elem, 'loc').text = u['loc']
        if u.get('lastmod'):
            ET.SubElement(u_elem, 'lastmod').text = str(u['lastmod'])[:10]
        if u.get('priority'):
            ET.SubElement(u_elem, 'priority').text = str(u['priority'])
        if u.get('changefreq'):
            ET.SubElement(u_elem, 'changefreq').text = str(u['changefreq'])
    xml_body = ET.tostring(root, encoding='utf-8')
    return b'<?xml version="1.0" encoding="UTF-8"?>\n' + xml_body


@seo_bp.route('/sitemap.xml')
def sitemap():
    """Return Sitemap Index pointing to modular sub-sitemaps for search engines."""
    base_url = f"https://{BASE_DOMAIN}"
    sitemaps = [
        {'loc': f"{base_url}/sitemap-pages.xml"},
        {'loc': f"{base_url}/sitemap-colleges.xml"},
        {'loc': f"{base_url}/sitemap-documents.xml"},
        {'loc': f"{base_url}/sitemap-channels.xml"},
        {'loc': f"{base_url}/sitemap-offers.xml"},
    ]
    xml_content = _build_sitemap_index_xml(sitemaps)
    response = make_response(xml_content)
    response.headers['Content-Type'] = 'application/xml; charset=utf-8'
    response.headers['Cache-Control'] = 'public, max-age=3600'
    return response


@seo_bp.route('/sitemap-pages.xml')
def sitemap_pages():
    """Sitemap module for core static public routes."""
    urls = []
    seen = set()
    base_url = f"https://{BASE_DOMAIN}"
    for rule in current_app.url_map.iter_rules():
        # Match endpoint either as bare name or prefixed by blueprint (e.g. 'site.about')
        ep_name = rule.endpoint.split('.')[-1]
        if ep_name not in _SITEMAP_REGISTRY and rule.endpoint not in _SITEMAP_REGISTRY:
            continue
        if 'GET' not in rule.methods or rule.arguments:
            continue
        loc = f"{base_url}{rule}"
        if loc not in seen:
            seen.add(loc)
            metadata = _SITEMAP_REGISTRY.get(ep_name) or _SITEMAP_REGISTRY.get(rule.endpoint)
            urls.append({'loc': loc, 'priority': metadata['priority'], 'changefreq': metadata['changefreq']})
    for slug in ('students', 'coaching', 'college', 'developers'):
        loc = f"{base_url}/for/{slug}"
        if loc not in seen:
            seen.add(loc)
            urls.append({'loc': loc, 'priority': '0.90', 'changefreq': 'weekly'})
    xml_content = _build_urlset_xml(urls)
    response = make_response(xml_content)
    response.headers['Content-Type'] = 'application/xml; charset=utf-8'
    response.headers['Cache-Control'] = 'public, max-age=3600'
    return response


@seo_bp.route('/sitemap-colleges.xml')
def sitemap_colleges():
    """Sitemap module for colleges, departments, and subjects."""
    urls = []
    seen = set()
    base_url = f"https://{BASE_DOMAIN}"

    def add_u(path, lastmod=None, priority="0.85", changefreq="weekly"):
        loc = f"{base_url}{path}"
        if loc not in seen:
            seen.add(loc)
            entry = {'loc': loc, 'priority': priority, 'changefreq': changefreq}
            if lastmod:
                entry['lastmod'] = str(lastmod)[:10]
            urls.append(entry)

    sitemap_res = get_sitemap_urls()
    data = sitemap_res.get('data', {}) if sitemap_res.get('success') else {}
    colleges = data.get('colleges', [])
    departments = data.get('departments', [])
    subjects = data.get('subjects', [])
    documents = data.get('documents', [])

    populated_college_ids = {doc.get('college_id') for doc in documents if doc.get('college_id')}
    populated_department_ids = {doc.get('department_id') for doc in documents if doc.get('department_id')}
    populated_subject_ids = {doc.get('subject_id') for doc in documents if doc.get('subject_id')}

    college_slugs = {}
    for c in colleges:
        if c.get('id') not in populated_college_ids:
            continue
        c_slug = slugify(c.get('abbreviation') or c.get('name'))
        if not c_slug:
            continue
        college_slugs[c.get('id')] = c_slug
        add_u(f"/college/{c_slug}", c.get('created_at'), "0.90", "weekly")
        add_u(f"/college/{c_slug}/files", c.get('created_at'), "0.85", "weekly")

    # Parameter-free canonical URLs only; ?branch= URLs canonicalize to /college/<slug>/files
    dept_slugs = {
        d.get('id'): slugify(d.get('abbreviation') or d.get('name'))
        for d in departments
        if d.get('id')
    }

    seen_subjects = set()
    for s in subjects:
        if s.get('id') not in populated_subject_ids:
            continue
        s_slug = slugify(s.get('name'))
        if s_slug and s_slug not in seen_subjects:
            seen_subjects.add(s_slug)
            add_u(f"/subject/{s_slug}", s.get('created_at'), "0.90", "weekly")

    xml_content = _build_urlset_xml(urls)
    response = make_response(xml_content)
    response.headers['Content-Type'] = 'application/xml; charset=utf-8'
    response.headers['Cache-Control'] = 'public, max-age=3600'
    return response


@seo_bp.route('/sitemap-documents.xml')
def sitemap_documents():
    """Sitemap module for approved documents and PYQs."""
    urls = []
    seen = set()
    base_url = f"https://{BASE_DOMAIN}"

    sitemap_res = get_sitemap_urls()
    data = sitemap_res.get('data', {}) if sitemap_res.get('success') else {}
    documents = data.get('documents', [])
    for doc in documents:
        if not is_resource_indexable(doc):
            continue
        college_data = doc.get('college') or {}
        dept_data = doc.get('department') or {}
        subj_data = doc.get('subject') or {}

        c_slug = slugify(college_data.get('abbreviation') or college_data.get('name') or 'college')
        d_slug = slugify(dept_data.get('abbreviation') or dept_data.get('name') or 'dept')
        s_slug = slugify(subj_data.get('name') or 'subject')
        t_slug = slugify(doc.get('title') or 'file')

        canonical_slug = f"{c_slug}-{d_slug}-{s_slug}-{t_slug}-{doc.get('id')}"
        loc = f"{base_url}/resources/{canonical_slug}"
        if loc not in seen:
            seen.add(loc)
            entry = {'loc': loc, 'priority': "0.75", 'changefreq': "monthly"}
            lastmod = doc.get('updated_at') or doc.get('created_at')
            if lastmod:
                entry['lastmod'] = str(lastmod)[:10]
            urls.append(entry)

    xml_content = _build_urlset_xml(urls)
    response = make_response(xml_content)
    response.headers['Content-Type'] = 'application/xml; charset=utf-8'
    response.headers['Cache-Control'] = 'public, max-age=3600'
    return response


@seo_bp.route('/sitemap-channels.xml')
def sitemap_channels():
    """Sitemap module for creator channels (/c/<handle>) for Google indexing."""
    urls = []
    seen = set()
    base_url = f"https://{BASE_DOMAIN}"

    try:
        from methods.channel_service import get_all_channel_handles
        channels = get_all_channel_handles()
        for ch in channels:
            h = ch.get('handle')
            if not h:
                continue
            loc = f"{base_url}/c/{h}"
            if loc not in seen:
                seen.add(loc)
                entry = {'loc': loc, 'priority': '0.85', 'changefreq': 'weekly'}
                lastmod = ch.get('updated_at')
                if lastmod and isinstance(lastmod, str):
                    entry['lastmod'] = str(lastmod)[:10]
                urls.append(entry)
    except Exception as e:
        logger.error(f"[SEO] sitemap_channels generation error: {e}")

    xml_content = _build_urlset_xml(urls)
    response = make_response(xml_content)
    response.headers['Content-Type'] = 'application/xml; charset=utf-8'
    response.headers['Cache-Control'] = 'public, max-age=3600'
    return response


@seo_bp.route('/sitemap-offers.xml')
def sitemap_offers():
    """Sitemap module for active offers (/offers/<slug>) and non-thin promotions (/promotions/<slug>)."""
    urls = []
    seen = set()
    base_url = f"https://{BASE_DOMAIN}"

    try:
        from methods.supabase_helper import init_supabase, init_supabase_admin
        from services.premium_offer_service import offer_is_available
        client = init_supabase_admin() or init_supabase()
        if client:
            res = client.table('premium_offer_campaigns').select(
                'slug, is_active, starts_at, ends_at, updated_at, max_claims'
            ).execute()
            for offer in (res.data or []):
                slug = (offer.get('slug') or '').strip()
                if not slug or not offer_is_available(offer):
                    continue
                loc = f"{base_url}/offers/{slug}"
                if loc not in seen:
                    seen.add(loc)
                    entry = {'loc': loc}
                    lastmod = offer.get('updated_at') or offer.get('starts_at')
                    if lastmod:
                        entry['lastmod'] = str(lastmod)[:10]
                    urls.append(entry)
    except Exception as e:
        current_app.logger.warning(f"[SEO] sitemap_offers campaigns error: {e}")

    try:
        from data.feature_promotions import get_feature_promotions
        for promo in get_feature_promotions(enabled_only=True):
            slug = (promo.get('slug') or '').strip()
            story = (promo.get('story') or '').strip()
            if not slug or promo.get('state') == 'maintenance' or len(story) < 50:
                continue
            loc = f"{base_url}/promotions/{slug}"
            if loc not in seen:
                seen.add(loc)
                entry = {'loc': loc}
                raw_date = (promo.get('date') or '').strip()
                if raw_date:
                    try:
                        entry['lastmod'] = datetime.strptime(raw_date, '%d %b %Y').strftime('%Y-%m-%d')
                    except ValueError:
                        pass
                urls.append(entry)
    except Exception as e:
        current_app.logger.warning(f"[SEO] sitemap_offers promotions error: {e}")

    xml_content = _build_urlset_xml(urls)
    response = make_response(xml_content)
    response.headers['Content-Type'] = 'application/xml; charset=utf-8'
    response.headers['Cache-Control'] = 'public, max-age=3600'
    return response


@seo_bp.route('/sitemap-audit')
def sitemap_audit():
    """List unclassified static GET routes while running in debug mode."""
    if not current_app.debug:
        abort(404)
    missing = []
    for rule in current_app.url_map.iter_rules():
        ep_name = rule.endpoint.split('.')[-1]
        if ep_name in _SITEMAP_REGISTRY or rule.endpoint in _SITEMAP_REGISTRY:
            continue
        if 'GET' not in rule.methods or rule.arguments or rule.endpoint == 'static':
            continue
        missing.append(str(rule))
    return {'unclassified_get_routes': sorted(missing)}


@seo_bp.route('/app-assets-manifest.json')
def app_assets_manifest():
    """List local app CSS/JS for one-time per-release offline precaching."""
    static_root = current_app.static_folder
    assets = []
    max_bytes = 500_000
    for root, dirs, files in os.walk(static_root):
        dirs[:] = [name for name in dirs if not name.startswith('pdfjs-') and name not in ('settings_preview', 'node_modules', 'uploads', 'screenshots')]
        for filename in files:
            if not filename.lower().endswith(('.css', '.js', '.mjs')) or filename.lower().endswith('.map'):
                continue
            if filename in ('sw.js', 'service-worker.js') or filename.startswith('admin'):
                continue
            full_path = os.path.join(root, filename)
            if os.path.getsize(full_path) > max_bytes:
                continue
            relative_path = os.path.relpath(full_path, static_root).replace(os.sep, '/')
            if 'settings_preview' in relative_path:
                continue
            if relative_path.startswith('js/bundles/') and not re.search(r'\.[0-9a-f]{12}\.min\.js$', relative_path, re.IGNORECASE):
                continue
            assets.append('/static/' + relative_path)

    payload = jsonify({'assets': sorted(set(assets))})
    response = make_response(payload)
    manifest_hash = __import__('hashlib').sha256(payload.get_data()).hexdigest()
    response.set_etag(manifest_hash)
    response.last_modified = max((os.path.getmtime(os.path.join(static_root, *asset[len('/static/'):].split('/'))) for asset in assets), default=os.path.getmtime(static_root))
    response.headers['Cache-Control'] = 'no-cache, must-revalidate'
    response.make_conditional(request)
    return response


@seo_bp.route('/api/og/pyq.png')
@seo_bp.route('/api/og/pyq')
def og_image_pyq():
    """Dynamic 1200x630 OG image for /pyq hub."""
    from methods.og_engine import generate_pyq_hub_og
    img_bytes = generate_pyq_hub_og()
    resp = make_response(img_bytes)
    resp.headers['Content-Type'] = 'image/png'
    resp.headers['Cache-Control'] = 'public, max-age=86400, stale-while-revalidate=604800'
    return resp


@seo_bp.route('/api/og/subject/<path:subject_slug>.png')
@seo_bp.route('/api/og/subject/<path:subject_slug>')
def og_image_subject(subject_slug):
    """Dynamic 1200x630 OG image for subject landing pages."""
    import app
    from methods.og_engine import generate_subject_og
    try:
        from methods.library_service import get_subjects_by_slug, get_subject_stats
    except ImportError:
        get_subjects_by_slug = get_subject_stats = lambda *a, **k: None

    clean_slug = subject_slug.strip().lower()
    subject_data = {'name': clean_slug.replace('-', ' ').title(), 'code': '', 'semester': '', 'department_code': 'Engineering'}

    try:
        s_res = get_subjects_by_slug(clean_slug)
        if s_res and s_res.get('success'):
            sd = s_res.get('data', {})
            s_ids = sd.get('ids', [])
            stats = get_subject_stats(s_ids).get('data', {}) if s_ids else {}
            subject_data['name'] = sd.get('name') or subject_data['name']
            subject_data['documents_count'] = stats.get('total_documents', 'Dozens of')
            # Extract code or semester from details if available
            subject_data['code'] = sd.get('subject_code') or ''
            subject_data['semester'] = str(sd.get('semester') or '')
    except Exception as e:
        logger.warning(f"[SEO] og_image_subject lookup error: {e}")

    img_bytes = generate_subject_og(subject_data)
    resp = make_response(img_bytes)
    resp.headers['Content-Type'] = 'image/png'
    resp.headers['Cache-Control'] = 'public, max-age=86400, stale-while-revalidate=604800'
    return resp


@seo_bp.route('/api/og/department/<college_slug>/<dept_code>.png')
@seo_bp.route('/api/og/department/<college_slug>/<dept_code>')
def og_image_department(college_slug, dept_code):
    """Dynamic 1200x630 OG image for college department pages."""
    import app
    from methods.og_engine import generate_department_og
    try:
        from methods.library_service import get_college_by_slug, get_department_by_slug
    except ImportError:
        get_college_by_slug = get_department_by_slug = lambda *a, **k: None

    c_slug = college_slug.strip().lower()
    d_code = dept_code.strip().lower()

    dept_data = {
        'college_name': c_slug.upper(),
        'college_abbr': c_slug.upper(),
        'department_name': f"Department of {d_code.upper()}",
        'department_code': d_code.upper()
    }

    try:
        c_res = get_college_by_slug(c_slug)
        if c_res and c_res.get('success'):
            coll = c_res.get('data', {})
            dept_data['college_name'] = coll.get('name') or dept_data['college_name']
            dept_data['college_abbr'] = coll.get('abbreviation') or coll.get('name') or dept_data['college_abbr']
            coll_id = coll.get('id')
            d_res = get_department_by_slug(d_code, college_id=coll_id)
            if d_res and d_res.get('success'):
                d_obj = d_res.get('data', {})
                dept_data['department_name'] = d_obj.get('name') or dept_data['department_name']
                dept_data['department_code'] = d_obj.get('abbreviation') or d_code.upper()
    except Exception as e:
        logger.warning(f"[SEO] og_image_department lookup error: {e}")

    img_bytes = generate_department_og(dept_data)
    resp = make_response(img_bytes)
    resp.headers['Content-Type'] = 'image/png'
    resp.headers['Cache-Control'] = 'public, max-age=86400, stale-while-revalidate=604800'
    return resp


@seo_bp.route('/api/og/semester/<college_slug>/<dept_code>/<semester>.png')
@seo_bp.route('/api/og/semester/<college_slug>/<dept_code>/<semester>')
def og_image_semester(college_slug, dept_code, semester):
    """Dynamic 1200x630 OG image for college semester pages."""
    import app
    from methods.og_engine import generate_semester_og
    try:
        from methods.library_service import get_college_by_slug, get_department_by_slug
    except ImportError:
        get_college_by_slug = get_department_by_slug = lambda *a, **k: None

    c_slug = college_slug.strip().lower()
    d_code = dept_code.strip().lower()
    sem_val = str(semester).strip()

    sem_data = {
        'college_abbr': c_slug.upper(),
        'department_code': d_code.upper(),
        'semester': sem_val
    }

    try:
        c_res = get_college_by_slug(c_slug)
        if c_res and c_res.get('success'):
            coll = c_res.get('data', {})
            sem_data['college_abbr'] = coll.get('abbreviation') or coll.get('name') or sem_data['college_abbr']
    except Exception as e:
        logger.warning(f"[SEO] og_image_semester lookup error: {e}")

    img_bytes = generate_semester_og(sem_data)
    resp = make_response(img_bytes)
    resp.headers['Content-Type'] = 'image/png'
    resp.headers['Cache-Control'] = 'public, max-age=86400, stale-while-revalidate=604800'
    return resp


