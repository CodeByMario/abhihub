"""Catalog of AbhiHub feature promotions & release lifecycle."""

import json
import os
import threading

_LOCK = threading.Lock()
_OVERRIDES_PATH = os.path.join(os.path.dirname(__file__), 'feature_promotions_overrides.json')

FEATURE_STATES = {
    'under_development': {'label': 'Under Development', 'color': '#7c3aed', 'bg': '#f3e8ff'},
    'coming_soon': {'label': 'Coming Soon', 'color': '#0071e3', 'bg': '#e8f1fd'},
    'beta_testing': {'label': 'Beta Testing', 'color': '#b45309', 'bg': '#fef3c7'},
    'final_rollout': {'label': 'Final Rollout', 'color': '#15803d', 'bg': '#dcfce7'},
    'maintenance': {'label': 'Maintenance', 'color': '#b91c1c', 'bg': '#fee2e2'},
}

FEATURE_PROMOTIONS = [
    {
        'slug': 'study-kit',
        'title': 'Study Kits',
        'state': 'final_rollout',
        'date': '17 Dec 2026',
        'version': 'v2.4',
        'preview_kind': 'study_kit',
        'launch_url': '/study-kit',
        'short_desc': 'One-click subject workspace bundling PYQs, Handwritten Notes, Practicals, Syllabus, Toppers, Faculty & YouTube Playlists.',
        'story': 'Students used to open 8+ tabs before every exam to hunt for syllabus PDFs, previous year papers, lab manuals, and YouTube lectures. Study Kits was built to auto-assemble a complete subject kit matched to your college, branch, and semester—with custom save & rename support.',
        'tech_used': ['Flask + Jinja2', 'Supabase study_kits & Profiles Match', 'Save & Rename Kit API (/api/study-kit/save)', 'YouTube Playlist & Topper/Faculty Indexer'],
        'intent': 'Serve as every student’s personalized exam command center—auto-curating all verified study resources, peer toppers, and video playlists for each subject in one place.',
        'guide_steps': [
            {'selector': 'select, [data-subject-select], .sk-subject-picker, input[type="search"]', 'title': 'Pick your subject', 'text': 'Choose your college, branch, semester, and subject.'},
            {'selector': '.sk-tabs, .tab-bar, [data-tab]', 'title': 'Everything bundled', 'text': 'Switch between PYQs, notes, practicals, and syllabus.'},
            {'selector': '.sk-playlist, [data-playlist], .sk-save-btn', 'title': 'Save & watch', 'text': 'Open curated playlists or save this kit for exams.'},
        ],
    },
    {
        'slug': 'creator-studio',
        'title': 'Creator Studio 2.0',
        'state': 'final_rollout',
        'date': '17 Dec 2026',
        'version': 'v2.0',
        'preview_kind': 'creator_studio',
        'launch_url': '/creator-hub',
        'short_desc': 'Sidebar-driven monetization studio with 90% royalties, T+9 payout tracking, and supporter CRM.',
        'story': 'Top note creators needed a clear view of available vs. pending payouts, material pricing, and KYC readiness without digging through multiple pages.',
        'tech_used': ['Inter & Apple-inspired Design Tokens', 'Wallet & T+9 Hold Engine', 'Razorpay Payouts & KYC API'],
        'intent': 'Empower student creators to earn sustainably from their notes with transparent 90% revenue sharing.',
        'guide_steps': [
            {'selector': '.cs-sidebar, nav, .tab-bar', 'title': 'Your studio workspace', 'text': 'Switch between uploads, payouts, and supporter insights.'},
            {'selector': '.cs-kpi, .kpi-card, .earnings-card', 'title': 'Track 90% royalties', 'text': 'See available balance and T+9 payout status.'},
            {'selector': '.cs-kyc, [href*="kyc"], .payout-btn', 'title': 'Stay payout ready', 'text': 'Complete KYC once to receive automatic bank payouts.'},
        ],
    },
    {
        'slug': 'timetables-peer-sync',
        'title': 'Smart Timetables',
        'state': 'beta_testing',
        'date': '10 Dec 2026',
        'version': 'v0.9-beta',
        'preview_kind': 'timetable',
        'launch_url': '/timetables',
        'short_desc': 'Peer-verified class & practical schedules with automatic study material recommendations.',
        'story': 'College timetables change every semester and PDFs get buried in WhatsApp groups. We built a structured timetable engine verified by peers.',
        'tech_used': ['JSON Schedule Parser', 'Peer Verification Queue', 'Subject-to-Library Matcher'],
        'intent': 'Automatically surface tomorrow’s lab manual or PYQ right from your daily class schedule.',
        'guide_steps': [
            {'selector': '.tt-grid, table, .schedule-grid', 'title': 'Check today’s classes', 'text': 'See peer-verified lecture and lab slots at a glance.'},
            {'selector': '.tt-verify, .verify-btn, .tt-rec', 'title': 'Open matched notes', 'text': 'Tap any slot to open recommended lab manuals or PYQs.'},
            {'selector': '.tt-add, [href*="contribute"]', 'title': 'Keep it accurate', 'text': 'Suggest a quick edit if your batch schedule changes.'},
        ],
    },
    {
        'slug': 'notes-in-demand',
        'title': 'Notes in Demand',
        'state': 'coming_soon',
        'date': '28 Dec 2026',
        'version': 'v1.0-rc',
        'preview_kind': 'demand',
        'launch_url': '/notes-in-demand',
        'short_desc': 'Request missing subject notes, upvote peer requests, and let creators fulfill them for bounties.',
        'story': 'Many niche electives lack good notes online. Instead of searching in vain, students can signal demand and creators know exactly what to upload next.',
        'tech_used': ['Demand Forecast Engine', 'Upvote Ledger', 'Creator Fulfillment Notifications'],
        'intent': 'Close the content gap across every autonomous college by connecting student demand directly to creators.',
        'guide_steps': [
            {'selector': '.upvote-btn, [data-upvote]', 'title': 'Upvote what you need', 'text': 'Boost missing subject requests so creators see them.'},
            {'selector': '.request-btn, form', 'title': 'Request a topic', 'text': 'Ask for specific unit notes or solved PYQs.'},
            {'selector': '.fulfill-btn, [data-fulfill]', 'title': 'Fulfill for bounties', 'text': 'Upload requested notes to earn creator rewards.'},
        ],
    },
    {
        'slug': 'tarika-ai-ocr',
        'title': 'Tarika AI & Paper OCR',
        'state': 'under_development',
        'date': 'Jan 2027',
        'version': 'v0.4-alpha',
        'preview_kind': 'ai_ocr',
        'launch_url': '',
        'short_desc': 'Ask questions directly on any PDF question paper and extract clean text from handwritten scans.',
        'story': 'Scanned PYQs are hard to search and handwritten notes are tough to skim during revision. Tarika AI bridges scanned PDFs with instant Q&A.',
        'tech_used': ['OpenRouter & NVIDIA NIM Inference', 'PDF/Image OCR Pipeline', 'Streaming Chat Drawer'],
        'intent': 'Turn every static PDF in AbhiHub into an interactive study partner.',
        'guide_steps': [
            {'selector': '#tarikaInput, textarea, input[type="text"]', 'title': 'Ask about any question', 'text': 'Type a question number or paste text from the paper.'},
            {'selector': '.ocr-btn, [data-ocr]', 'title': 'Extract clean text', 'text': 'Convert handwritten scans into searchable study notes.'},
            {'selector': '.tarika-history, .chat-messages', 'title': 'Review step by step', 'text': 'Follow worked solutions right beside your PDF.'},
        ],
    },
    {
        'slug': 'peer-chat-sync',
        'title': 'Campus Peer Chat',
        'state': 'maintenance',
        'date': '16 Dec 2026',
        'version': 'v1.2',
        'preview_kind': 'chat',
        'launch_url': '/chat',
        'short_desc': 'Direct campus messaging for sharing study tips, clarifying doubts, and coordinating notes.',
        'story': 'Students wanted a lightweight way to message contributors from their college without exposing personal phone numbers.',
        'tech_used': ['WebSockets / Polling Sync', 'Campus Network Directory', 'Rate-limited Messaging API'],
        'intent': 'Provide safe, college-scoped peer collaboration while undergoing real-time delivery upgrades.',
        'guide_steps': [
            {'selector': '.peer-list, .chat-sidebar', 'title': 'Find campus peers', 'text': 'Message classmates from your college without sharing phone numbers.'},
            {'selector': '.chat-input, textarea', 'title': 'Ask or share notes', 'text': 'Send quick doubts or link a Study Kit directly.'},
            {'selector': '.chat-safety, .report-btn', 'title': 'Stay safe', 'text': 'Mute or report any unwanted messages anytime.'},
        ],
    },
]


def _read_overrides():
    if not os.path.exists(_OVERRIDES_PATH):
        return {}
    try:
        with open(_OVERRIDES_PATH, 'r', encoding='utf-8') as f:
            data = json.load(f)
            return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _write_overrides(overrides):
    with open(_OVERRIDES_PATH, 'w', encoding='utf-8') as f:
        json.dump(overrides, f, indent=2, ensure_ascii=False)


def get_feature_promotions(enabled_only=False):
    with _LOCK:
        overrides = _read_overrides()
    items = []
    for base in FEATURE_PROMOTIONS:
        item = dict(base)
        ov = overrides.get(item['slug'], {})
        item['enabled'] = ov.get('enabled', True)
        if ov.get('state') in FEATURE_STATES:
            item['state'] = ov['state']
        if enabled_only and not item['enabled']:
            continue
        items.append(item)
    return items


def update_feature_promotion(slug, enabled=None, state=None):
    if state is not None and state not in FEATURE_STATES:
        return False, 'Invalid feature state'
    if not any(f['slug'] == slug for f in FEATURE_PROMOTIONS):
        return False, 'Feature not found'
    with _LOCK:
        overrides = _read_overrides()
        entry = dict(overrides.get(slug, {}))
        if enabled is not None:
            entry['enabled'] = bool(enabled)
        if state is not None:
            entry['state'] = state
        overrides[slug] = entry
        _write_overrides(overrides)
    return True, 'Feature promotion updated.'


def get_promotion_by_slug(slug):
    for item in get_feature_promotions(enabled_only=False):
        if item['slug'] == slug:
            return item
    return None
