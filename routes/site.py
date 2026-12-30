import os
import logging
from flask import Blueprint, render_template, session, redirect, url_for, request, abort, jsonify
from routes.seo import sitemap_page
from routes.auth import auth_required
from methods.turnstile import require_turnstile

site_bp = Blueprint('site', __name__)


def _render_premium_offer(slug=None):
    from services import premium_offer_service

    try:
        offer = premium_offer_service.get_offer(slug=slug)
    except Exception:
        logging.exception("[PremiumOffer] Could not load the offer page")
        abort(503)
    if not offer:
        abort(404 if slug else 503)

    user = session.get('user') or {}
    user_id = user.get('uid') or user.get('id')
    try:
        claim = premium_offer_service.get_user_claim(user_id) if user_id else None
        referral_progress = premium_offer_service.get_referral_progress(user_id)
        six_month_max = int(offer.get('max_claims') or premium_offer_service.MAX_CLAIMS)
        raw_claim_count = premium_offer_service.get_claim_count()
        claims_remaining = max(0, min(19, six_month_max - raw_claim_count))
        claim_count = six_month_max - claims_remaining
        offer_url = url_for('site.premium_offer_by_slug', slug=offer['slug'], _external=True)
        outcome = request.args.get('outcome', '')
        messages = {
            'success': ('success', f'Premium is active. Your {premium_offer_service.OFFER_DAYS} days of free Premium have been added to your account.'),
            'already_claimed': ('info', 'This account has already claimed this offer.'),
            'sold_out': ('info', f'All {six_month_max} free Premium passes have been claimed.'),
            'referrals_required': ('info', 'Invite at least 1 friend. They must verify their email and complete their profile before you can claim.'),
            'ineligible': ('error', 'This account is not eligible for this offer.'),
            'offer_unavailable': ('info', 'This offer is not accepting claims right now.'),
            'already_lifetime_premium': ('info', 'Your account already has lifetime Premium access.'),
            'account_not_found': ('error', 'We could not verify this account. Please sign in again and retry.'),
        }
        feedback = messages.get(outcome)
        return render_template(
            'premium_offer.html',
            offer=offer,
            offer_days=premium_offer_service.OFFER_DAYS,
            offer_available=premium_offer_service.offer_is_available(offer) and claims_remaining > 0,
            claim_count=claim_count,
            claims_remaining=claims_remaining,
            six_month_max=six_month_max,
            qualified_referrals=min(1, referral_progress['qualified_referrals']),
            total_referrals=referral_progress['total_referrals'],
            is_claimed=bool(claim),
            claim=claim,
            user_signed_in=bool(user_id),
            feedback=feedback,
            eligibility_cutoff=premium_offer_service.ELIGIBILITY_CUTOFF_LABEL,
            offer_url=offer_url,
            seo_title=f"{premium_offer_service.OFFER_DAYS} Days of Free Premium | AbhiHub",
            seo_description=f"Claim {premium_offer_service.OFFER_DAYS} days of free AbhiHub Premium once per account with at least 1 referral.",
            canonical_url=offer_url,
            noindex=(slug is None),
            disable_ads=True,
        )
    except Exception:
        logging.exception("[PremiumOffer] Could not render the offer page")
        abort(503)


@site_bp.route('/premium-offer')
def premium_offer():
    return _render_premium_offer()


@site_bp.route('/offers/<slug>')
def premium_offer_by_slug(slug):
    return _render_premium_offer(slug=slug)


@site_bp.route('/premium-offer/claim', methods=['POST'])
@auth_required
def claim_premium_offer():
    from services.premium_offer_service import claim_offer

    user = session.get('user') or {}
    user_id = user.get('uid') or user.get('id')
    try:
        result = claim_offer(user_id)
    except ValueError:
        abort(401)
    except Exception:
        logging.exception("[PremiumOffer] Claim transaction failed")
        abort(503)

    return redirect(url_for('site.premium_offer', outcome=result['status']))


@site_bp.route('/about')
@sitemap_page(priority="0.85")
def about():
    """About page"""
    return render_template('about.html', og_image=url_for('seo.og_image_page', page_name='about', _external=True))


@site_bp.route('/open-source')
@sitemap_page(priority="0.85")
def open_source():
    """Open source page"""
    return render_template('open_source.html')


@site_bp.route('/ads')
def ads_showcase():
    """Show the advertising formats configured for the site."""
    return render_template('ads_page.html', disable_ads=True, noindex=True)


@site_bp.route('/features-tour')
@sitemap_page(priority="0.85")
def features_tour():
    return render_template('features.html')


@site_bp.route('/promotions')
@sitemap_page(priority="0.85")
def feature_promotions():
    from data.feature_promotions import get_feature_promotions, FEATURE_STATES
    return render_template('promotions.html', features=get_feature_promotions(enabled_only=True), states=FEATURE_STATES)


@site_bp.route('/api/feature-promotions/feed')
def feature_promotions_feed():
    from data.feature_promotions import get_feature_promotions, FEATURE_STATES
    return jsonify({
        'success': True,
        'features': get_feature_promotions(enabled_only=True),
        'states': FEATURE_STATES,
    })


@site_bp.route('/promotions/<slug>')
def feature_promotion_detail(slug):
    from data.feature_promotions import FEATURE_STATES, get_promotion_by_slug
    feature = get_promotion_by_slug(slug)
    if not feature:
        abort(404)
    return render_template(
        'promotion_detail.html',
        feature=feature,
        state_meta=FEATURE_STATES[feature['state']],
    )


@site_bp.route('/bugs')
def public_bug_list():
    from data.feature_bugs import list_feature_bugs, OPEN_SOURCE_REPO_URL
    bugs = list_feature_bugs(published_only=True)
    return render_template('bugs.html', bugs=bugs, repo_url=OPEN_SOURCE_REPO_URL, noindex=True)


@site_bp.route('/api/feature-bugs', methods=['POST'])
@require_turnstile
def submit_feature_bug():
    from data.feature_bugs import create_feature_bug
    payload = request.get_json(silent=True) or {}
    title = (payload.get('title') or '').strip()
    description = (payload.get('description') or '').strip()
    if not title or not description:
        return jsonify({'success': False, 'error': 'Title and description are required.'}), 400
    user = session.get('user') or {}
    reporter = user.get('name') or user.get('email') or 'Guest'
    bug = create_feature_bug(
        feature_slug=payload.get('feature_slug'),
        feature_title=payload.get('feature_title'),
        title=title,
        description=description,
        error_details=payload.get('error_details', ''),
        reporter=reporter,
    )
    return jsonify({'success': True, 'bug': bug}), 201


@site_bp.route('/terms')
@sitemap_page(priority="0.80", changefreq="monthly")
def terms():
    return render_template('terms.html', og_image=url_for('seo.og_image_page', page_name='terms', _external=True))


@site_bp.route('/privacy')
@sitemap_page(priority="0.80", changefreq="monthly")
def privacy():
    return render_template('privacy.html', og_image=url_for('seo.og_image_page', page_name='privacy', _external=True))


@site_bp.route('/contribute')
@sitemap_page(priority="0.95", changefreq="weekly")
def contribute_page():
    """Public SEO-optimized contributor guide, rank progression & perks page."""
    return render_template('contribute.html')


@site_bp.route('/earn-with-abhihub')
def earn_with_abhihub_legacy_redirect():
    """301 permanent redirect from deprecated /earn-with-abhihub to /contribute."""
    return redirect(url_for('site.contribute_page'), code=301)


@site_bp.route('/dmca')
@sitemap_page(priority="0.70", changefreq="monthly")
def dmca():
    """DMCA and Academic Copyright Policy page."""
    return render_template('dmca.html')


@site_bp.route('/help')
@sitemap_page()
def help_center():
    return render_template('help.html', og_image=url_for('seo.og_image_page', page_name='help-center', _external=True))


@site_bp.route('/join')
@sitemap_page()
def join_team():
    """Collaborator recruitment landing page"""
    return render_template('join.html')


@site_bp.route('/team')
def team():
    """Team page"""
    return render_template('team.html')


@site_bp.route('/careers')
@sitemap_page(priority="0.80", changefreq="weekly")
def careers():
    """Careers and Open Positions page"""
    return render_template('careers.html', og_image=url_for('seo.og_image_page', page_name='careers', _external=True))


@site_bp.route('/contact')
@sitemap_page()
def contact():
    """Contact page"""
    return render_template(
        'contact.html',
        TURNSTILE_SITEKEY=os.getenv('TURNSTILE_SITEKEY', ''),
        og_image=url_for('seo.og_image_page', page_name='contact', _external=True),
    )


@site_bp.route('/support')
def support():
    """Public support page with direct phone, WhatsApp, and email help."""
    return render_template(
        'support.html',
        og_image=url_for('seo.og_image_page', page_name='contact', _external=True),
    )



_AUDIENCE_TEMPLATES = {
    'student': 'site/landing_student.html',
    'students': 'site/landing_student.html',
    'coaching': 'site/landing_coaching.html',
    'college': 'site/landing_college.html',
    'colleges': 'site/landing_college.html',
    'developer': 'site/landing_developer.html',
    'developers': 'site/landing_developer.html',
}


_AUDIENCE_CANONICAL = {
    'student': 'students',
    'students': 'students',
    'coaching': 'coaching',
    'college': 'college',
    'colleges': 'college',
    'developer': 'developers',
    'developers': 'developers',
}


@site_bp.route('/for/<audience>')
def audience_landing(audience):
    slug = (audience or '').strip().lower()
    tpl = _AUDIENCE_TEMPLATES.get(slug)
    if not tpl:
        return redirect(url_for('site.features'))
    canonical_slug = _AUDIENCE_CANONICAL[slug]
    if slug != canonical_slug:
        return redirect(url_for('site.audience_landing', audience=canonical_slug), code=301)
    return render_template(
        tpl,
        canonical_url=url_for('site.audience_landing', audience=canonical_slug, _external=True),
        og_image=url_for('seo.og_image_home', _external=True),
    )


@site_bp.route('/')
@sitemap_page(priority="1.00", changefreq="daily")
def features():
    """Root route - public landing page with crawlable university, subject, and resource hubs"""
    audience = (request.args.get('audience') or '').strip().lower()
    if audience in _AUDIENCE_TEMPLATES:
        canonical_slug = _AUDIENCE_CANONICAL[audience]
        return render_template(
            _AUDIENCE_TEMPLATES[audience],
            canonical_url=url_for('site.audience_landing', audience=canonical_slug, _external=True),
            og_image=url_for('seo.og_image_home', _external=True),
        )
    import logging
    from methods.supabase_helper import get_colleges_with_document_counts, get_all_branches, get_departments_by_college, init_supabase
    from routes.seo import slugify
    from data.pricing import extract_document_pricing
    from cache_manager import get_cache

    cache = get_cache()
    def _fetch_colleges_with_docs():
        colleges_res = get_colleges_with_document_counts()
        raw_colleges = colleges_res.get('data', []) if colleges_res.get('success') else []
        populated = []
        for c in raw_colleges:
            doc_count = int(c.get('doc_count') or c.get('document_count') or 0)
            if doc_count > 0:
                c_copy = dict(c)
                c_copy['slug'] = slugify(c.get('abbreviation') or c.get('name'))
                populated.append(c_copy)
        return populated

    colleges = cache.get_cached('landing:colleges_with_docs', ttl=600, fetcher=_fetch_colleges_with_docs) or []
    top_colleges = colleges[:10]
    for c in top_colleges:
        cid = c.get('id')
        if cid and 'departments' not in c:
            depts_res = get_departments_by_college(str(cid))
            c['departments'] = depts_res.get('data', []) if depts_res.get('success') else []
        
    branches_res = get_all_branches()
    branches = branches_res.get('data', []) if branches_res.get('success') else []
    for b in branches:
        b['slug'] = slugify(b.get('abbreviation') or b.get('name'))

    recent_docs = []
    try:
        client = init_supabase()
        if client:
            res = client.table('documents')\
                .select('id, title, document_category, created_at, view_count, description, college:colleges(name, abbreviation), department:departments(name, abbreviation), subject:subjects(name, subject_code)')\
                .eq('status', 'approved')\
                .order('created_at', desc=True)\
                .limit(12)\
                .execute()
            for doc in (res.data or []):
                c_data = doc.get('college') or {}
                d_data = doc.get('department') or {}
                s_data = doc.get('subject') or {}
                c_slug = slugify(c_data.get('abbreviation') or c_data.get('name') or 'college')
                d_slug = slugify(d_data.get('abbreviation') or d_data.get('name') or 'dept')
                s_slug = slugify(s_data.get('name') or 'subject')
                t_slug = slugify(doc.get('title') or 'file')
                doc['canonical_slug'] = f"{c_slug}-{d_slug}-{s_slug}-{t_slug}-{doc.get('id')}"
                doc['pricing'] = extract_document_pricing(doc)
                recent_docs.append(doc)
    except Exception as e:
        logging.warning(f"Error fetching landing page docs: {e}")

    youtube_videos = []
    try:
        from methods.channel_service import fetch_youtube_channel_videos
        youtube_videos = cache.get_cached(
            'landing:youtube_videos:v1',
            ttl=3600,
            fetcher=lambda: fetch_youtube_channel_videos('@abhihub_edu_eu_org')
        ) or []
    except Exception as e:
        logging.warning(f"Error fetching landing YouTube videos: {e}")

    return render_template(
        'site/landing.html',
        colleges=top_colleges,
        branches=branches[:8],
        recent_docs=recent_docs,
        youtube_videos=youtube_videos,
        seo_title="AbhiHub — PYQs, Notes & Study Platform for Students, Colleges & Coaching",
        seo_description="AbhiHub is an academic platform for students, colleges, coaching institutes, and developers. Access verified engineering PYQs, handwritten notes, practicals, and protected study material.",
        seo_keywords="AbhiHub, engineering PYQs, previous year question papers, college notes, engineering practicals, coaching study material, protected PDF notes, semester exam preparation, student developer platform",
        og_title="AbhiHub — PYQs, Notes & Study Platform for Students, Colleges & Coaching",
        og_description="Verified engineering PYQs, handwritten notes, lab practicals, and protected study material for students, colleges, coaching institutes, and developers.",
        og_image=url_for('seo.og_image_home', _external=True)
    )


@site_bp.route('/creator-calculator')
@site_bp.route('/earnings-calculator')
def creator_calculator_redirect():
    """Direct URL to the creator earnings calculator on the landing page."""
    return redirect(url_for('site.features', _anchor='creator-calculator'))


@site_bp.route("/logo")
def logo():
    from flask import send_file
    return send_file('static/images/logo.png', mimetype='image/png')


@site_bp.route('/game')
@sitemap_page(priority="0.75", changefreq="monthly")
def game_page():
    """5-minute student study break game (desktop & mobile responsive)."""
    return render_template('game.html')


@site_bp.route('/payment')
@auth_required
def payment_page():
    import time
    import secrets
    from datetime import datetime
    from flask import request
    from methods.supabase_helper import init_supabase

    user = session.get('user', {})
    user_id = user.get('uid') or user.get('id')
    user_email = (user.get('email') or '').strip()
    user_name = (user.get('name') or user.get('display_name') or '').strip()
    user_phone = ''

    if user_id:
        try:
            client = init_supabase()
            if client:
                p_res = client.table('profiles').select('full_name, email, phone_number').eq('id', user_id).limit(1).execute()
                if p_res.data:
                    prof = p_res.data[0]
                    user_name = prof.get('full_name') or user_name
                    user_email = prof.get('email') or user_email
                    user_phone = prof.get('phone_number') or ''
        except Exception:
            pass
    if not user_phone:
        user_phone = (user.get('user_metadata') or {}).get('phone') or ''

    raw_amount = request.args.get('amount', '49')
    purpose = request.args.get('purpose', 'AbhiHub Support / Credits')
    doc_id = request.args.get('doc_id', '').strip()
    plan_id = request.args.get('plan_id', '').strip()
    plan_info = None

    # Legacy plan_id URLs redirect to the universal /premium page.
    if plan_id:
        return redirect(url_for('premium.premium_page'))

    if 'Credits-' in purpose:
        doc_id = ''
    elif not doc_id and 'Document-' in purpose:
        doc_id = purpose.split('Document-')[-1].strip()

    try:
        amount = f"{float(raw_amount):.2f}"
        if float(amount) <= 0 or float(amount) > 50000:
            amount = "49.00"
    except (ValueError, TypeError):
        amount = "49.00"

    order_id = request.args.get('order_id', '').strip() or f"AH{int(time.time())}{secrets.token_hex(2).upper()}"
    invoice_id = f"INV-{order_id.replace('AH', '')}" if order_id.startswith('AH') else f"INV-{order_id}"
    app_name = os.getenv('APP_NAME', 'AbhiHub')
    app_id = os.getenv('APP_ID', 'com.abhihub.app')
    purchase_date = datetime.now().strftime("%d %b %Y, %I:%M %p")

    doc_info = None
    if doc_id:
        try:
            from methods.supabase_helper import get_document_by_id_rich
            doc_res = get_document_by_id_rich(doc_id)
            if doc_res.get('success'):
                doc_info = doc_res.get('data')
        except Exception:
            pass

    return render_template(
        'payment.html',
        app_name=app_name,
        app_id=app_id,
        invoice_id=invoice_id,
        amount=amount,
        purpose=purpose,
        plan_id=plan_id,
        plan_info=plan_info,
        order_id=order_id,
        doc_id=doc_id,
        doc_info=doc_info,
        purchase_date=purchase_date,
        user_email=user_email,
        user_name=user_name,
        user_phone=user_phone
    )


@site_bp.route('/payment/receipt', methods=['GET'])
def payment_receipt_page():
    """Valid feedback and receipt page for completed or failed payments."""
    from flask import request
    from datetime import datetime
    order_id = request.args.get('order_id', '').strip()
    status = request.args.get('status', 'success')
    doc_id = request.args.get('doc_id', '').strip()
    raw_amount = request.args.get('amount', '49.00')
    error_msg = request.args.get('error', '').strip()

    invoice_id = f"INV-{order_id.replace('AH', '').replace('order_', '')}" if order_id else f"INV-{int(datetime.now().timestamp())}"
    app_name = os.getenv('APP_NAME', 'AbhiHub')
    app_id = os.getenv('APP_ID', 'com.abhihub.app')
    purchase_date = datetime.now().strftime("%d %b %Y, %I:%M %p")

    from data.transactions import get_transaction_record
    rec = get_transaction_record(order_id)
    if rec and rec.get('amount'):
        amount = f"{float(rec['amount']):.2f}"
    else:
        amount = raw_amount

    doc_info = None
    if doc_id:
        try:
            from methods.supabase_helper import get_document_by_id_rich
            doc_res = get_document_by_id_rich(doc_id)
            if doc_res.get('success'):
                doc_info = doc_res.get('data')
        except Exception:
            pass

    is_paid = (status == 'success')
    admin_notes = (rec.get('admin_notes', '') if rec else '')
    is_credits = (request.args.get('is_credits') == '1' or 'Credits-' in admin_notes or 'pack=' in admin_notes or 'credits' in admin_notes.lower())
    pack_size = request.args.get('pack') or 0
    if not pack_size and is_credits:
        for part in admin_notes.split(';'):
            if part.startswith('pack='):
                try: pack_size = int(part.replace('pack=', '').strip())
                except: pass
            elif part.startswith('purpose=Credits-'):
                try: pack_size = int(part.replace('purpose=Credits-', '').split('-')[0].strip())
                except: pass
        if not pack_size:
            try: pack_size = int(float(amount) / 2)
            except: pack_size = 50

    if is_credits:
        purpose = f"Study View Credits ({pack_size} Views)"
    elif doc_id:
        purpose = "Document Access"
    else:
        purpose = "Community Support Contribution"

    return render_template(
        'payment_receipt.html',
        app_name=app_name,
        app_id=app_id,
        invoice_id=invoice_id,
        purchase_date=purchase_date,
        order_id=order_id,
        amount=amount,
        doc_id=doc_id,
        doc_info=doc_info,
        purpose=purpose,
        is_paid=is_paid,
        is_credits=is_credits,
        pack_size=pack_size,
        error_msg=error_msg
    )

