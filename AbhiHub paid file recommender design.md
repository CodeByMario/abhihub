# AbhiHub paid file recommender design

Based on the `beta-version` branch at commit f7a8166. Code findings come from reading the source. Nothing was run against the live site.

## Goal

Each student sees a few paid files that match their subjects and coming exams, with no admin picking them. The system only recommends. It never charges, unlocks or adds anything to a cart by itself.

Success means more purchases per student shown a pick, without more dismissals, refunds or notification opt-outs.

## Fix these first

A recommender built on the current data would suggest wrong or already bought files.

| Problem | Where | Fix |
| --- | --- | --- |
| `/api/files/all` has no login check and returns `file_url` for every document. If storage links are public, paid files can be downloaded free. Check this today. | `routes/api.py`, `_doc_to_json` | Never send `file_url` in list or card responses |
| A Semester III student matches Semester I exams, because the text “I” is inside “III”. A blank exam semester matches everyone. | `get_exam_based_recommendations` | Compare normalised semesters for equality only |
| Personal picks are cached by college and branch, so one student’s picks can show to another. | `routes/app_pages.py`, `home:prem_recs` | Put the user ID in the cache key |
| Ownership is read from a local JSON file and by searching `admin_notes` text. A completed record with no user ID in that file grants access to anyone. | `has_document_access` | One `entitlements` table |
| Price lives both in the `price` / `is_paid` columns and in `description.pricing`. The catalogue reads only the second and does not select it, so paid files can show as free. | `_doc_to_json` | Use the columns everywhere |

## How it works

1. **Collect** views, previews, searches, purchases and dismissals.
2. **Build candidates** from the student’s exam subjects, recently viewed subjects and department.
3. **Filter** out anything not allowed.
4. **Score** and keep the best six.
5. **Show** them, then record what the student does.

A job on the existing APScheduler recomputes picks every night for students active in the last 30 days. A purchase or a new exam timetable marks a student’s picks stale, and they are rebuilt on the next visit.

## Filters

A file is eligible only if all of these hold:

- Approved, `is_paid` true and `price` above 0.
- Not uploaded or sold by this student.
- Not already owned.
- From the student’s college, or for a subject they are studying.
- Not dismissed in the last 90 days.

Premium members see files with `premium_free_access` marked **Included in your plan**, not with a price.

## Scoring

Every signal runs from 0 to 1.

| Signal | Weight | Meaning |
| --- | --- | --- |
| Exam need | 0.35 | Subject has an exam within 45 days; rises as the date nears |
| Interest | 0.25 | Recent views and searches in this subject, halving every 14 days |
| Quality | 0.20 | Smoothed purchase rate per preview, lowered by refunds and reports |
| Peers | 0.10 | Purchases by the same college, department and semester |
| Freshness | 0.10 | Newer papers and notes score higher |

```python
def score(f):
    exam = max(0, 1 - f.days_to_exam / 45) if f.days_to_exam is not None else 0
    quality = (f.purchases + 1) / (f.previews + 20)   # prior stops 1-of-1 winning
    quality = min(1, quality / 0.15) * (1 - f.bad_rate)
    return (0.35*exam + 0.25*f.interest + 0.20*quality
            + 0.10*f.peer + 0.10*f.freshness)
```

Show at most two files per subject. A new student with no history gets exam, peer and freshness signals only. Price and platform commission are not in the score, so picks stay useful to the student.

## Data

Add as a new file in `migrations/`. Enable row-level security so only the server writes these tables.

```sql
-- Undo: drop table abhihub.recommendation_events, abhihub.user_recommendations, abhihub.entitlements;
create table if not exists abhihub.entitlements (
  user_id uuid not null references abhihub.profiles(id),
  document_id uuid not null references abhihub.documents(id),
  order_id text,
  created_at timestamptz not null default now(),
  revoked_at timestamptz,
  primary key (user_id, document_id)
);
create table if not exists abhihub.user_recommendations (
  user_id uuid not null references abhihub.profiles(id),
  document_id uuid not null references abhihub.documents(id),
  score real not null,
  reason text not null,
  computed_at timestamptz not null default now(),
  primary key (user_id, document_id)
);
create table if not exists abhihub.recommendation_events (
  id bigint generated always as identity primary key,
  user_id uuid not null references abhihub.profiles(id),
  document_id uuid not null references abhihub.documents(id),
  event text not null check (event in ('shown','clicked','previewed','purchased','dismissed')),
  surface text not null,
  created_at timestamptz not null default now()
);
create index if not exists rec_events_doc_idx
  on abhihub.recommendation_events (document_id, event, created_at);
alter table abhihub.entitlements enable row level security;
alter table abhihub.user_recommendations enable row level security;
alter table abhihub.recommendation_events enable row level security;
```

Backfill `entitlements` from completed transactions before switching the access check over.

## Code changes

| File | Change |
| --- | --- |
| `services/paid_recommender.py` (new) | Candidates, filters, scoring, reason text |
| `data/entitlements.py` (new) | Grant, revoke and check ownership |
| `methods/payment_engine.py` | Grant on verified payment, revoke on refund |
| `scheduled_tasks.py` | Nightly rebuild job |
| `routes/api.py` | `GET /api/recommendations/paid` and `POST /api/recommendations/events`, both login only |
| `templates/app/home.html` | “Paid picks for your exams” section |

## What students see

- Up to three cards on home and two in the study kit.
- Each card shows price, preview, a plain reason such as “DBMS exam in 6 days”, and **Not interested**.
- A free file for the same subject is listed beside the picks when one exists.
- At most one paid-pick notification a week, sent with the existing exam reminder, with an opt-out.

## Rollout

1. **Fixes:** the five problems above, with tests.
2. **Shadow run:** compute and store picks without showing them, and spot-check 20 students.
3. **Release:** show to 90% of students and hold back 10% for comparison.
4. **Tune:** after a few hundred purchases, adjust the weights from the event data. A trained model is not worth it before then.
