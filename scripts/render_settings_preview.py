"""Render the redesigned /settings page to HTML so it can be reviewed in a browser.

Usage:  python scripts/render_settings_preview.py

Writes `settings_preview.html` in the repo root with:
  * all external assets pointed at the local dev server (same origin, so the
    app's Content-Security-Policy doesn't block them)
  * a fake logged-in session so the page renders its real content

To view it headlessly, copy it to `static/` and open
`http://127.0.0.1:5000/static/settings_preview.html` — same-origin with the
assets, which keeps CSP happy.
"""
import os
import re
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_ROOT)

os.environ.setdefault("SECRET_KEY", "preview-only")
os.environ.setdefault("SUPABASE_URL", "https://example.supabase.co")
os.environ.setdefault("SUPABASE_KEY", "preview-anon-key")

from unittest.mock import patch  # noqa: E402

FAKE_USER = {
    "uid": "preview-user",
    "email": "rahul.sharma@example.edu",
    "name": "Rahul Sharma",
    "role": "student",
    "avatar_url": "",
}
FAKE_PROFILE = {
    "student_name": "Rahul Sharma",
    "student_email": "rahul.sharma@example.edu",
    "student_moblie_number": "9876543210",
    "college_name": "Government Engineering College",
    "college_id": 1,
    "degree": "B.Tech",
    "branch_id": 2,
    "year_of_joining": 2024,
    "pursuing_year": 2,
    "registration_number": "1RV22CS045",
    "paper_quota_remaining": 20,
    "reputation_score": 1280,
    "rank_title": "Campus Scholar",
    "user_role": "student",
    "is_profile_locked": False,
    "show_identity": True,
    "is_private": False,
    "payout_upi": "",
}
FAKE_BADGES = [
    {"name": "Volunteer Contributor", "icon": "🤝", "description": "Approved a verified PYQ for your college.", "rarity": "Common", "is_earned": True},
    {"name": "Campus Contributor", "icon": "🎓", "description": "Contributed 10 papers to their college library.", "rarity": "Rare", "is_earned": True},
    {"name": "Top Seller", "icon": "👑", "description": "Sales leader across the marketplace.", "rarity": "Legendary", "is_earned": False, "scarcity_note": "Limited to 1 active seller per college."},
]


def build():
    settings_path = os.environ.get("PREVIEW_PATH", "/settings")
    with patch.dict(os.environ, {"SUPABASE_URL": "https://example.supabase.co", "SUPABASE_KEY": "preview-anon-key"}):
        from app import app
        from flask import session

        app.config["TESTING"] = True
        with app.test_client() as client:
            with client.session_transaction() as sess:
                sess["user"] = FAKE_USER

            import routes.app_pages as ap

            with patch.object(ap, "get_student_profile", return_value={"success": True, "data": FAKE_PROFILE}), \
                 patch("app._get_quota", return_value={"credits": FAKE_PROFILE["paper_quota_remaining"], "total_views": 0}), \
                 patch.object(ap, "get_all_colleges", return_value={"success": True, "data": [
                     {"id": 1, "name": "Government Engineering College", "short_name": "GEC"},
                     {"id": 2, "name": "Sample Institute of Technology", "short_name": "SIT"},
                 ]}), \
                 patch.object(ap, "get_all_branches", return_value={"success": True, "data": [
                     {"branch_id": 2, "name": "Computer Science", "short_name": "CSE"},
                     {"branch_id": 3, "name": "Electronics", "short_name": "ECE"},
                 ]}), \
                 patch("methods.gamification_service.get_all_badges_with_user_status", return_value=FAKE_BADGES):
                resp = client.get(settings_path)

    html = resp.get_data(as_text=True)
    # Rewrite root-relative asset URLs to the running dev server. Keep both the
    # page and its assets on the same host so the CSP `default-src 'self'`
    # doesn't block them.
    html = re.sub(r'(href|src|action)="/(?!/)', r'\1="http://127.0.0.1:5000/', html)
    out = os.path.join(REPO_ROOT, "settings_preview.html")
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(html)
    print("status", resp.status_code, "chars", len(html), "->", out)


if __name__ == "__main__":
    build()
