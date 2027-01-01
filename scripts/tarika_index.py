"""Index approved documents that already have extracted text. Safe to re-run."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dotenv import load_dotenv
load_dotenv()

from methods.supabase_helper import init_supabase_admin
from methods.tarika_rag import index_document

db = init_supabase_admin()
if not db:
    sys.exit("Supabase secret key is not configured")
try:
    db.table("tarika_chunks").select("document_id").limit(1).execute()
except Exception as exc:
    sys.exit(f"Cannot read abhihub.tarika_chunks. Run migrations/20261228_01_tarika_rag_progress.sql "
             f"in the Supabase SQL editor first.\nDetails: {exc}")

indexed, off = set(), 0
while True:
    rows = db.table("tarika_chunks").select("document_id").range(off, off + 999).execute().data or []
    indexed.update(str(r["document_id"]) for r in rows)
    if len(rows) < 1000:
        break
    off += 1000

start, written, failed, in_a_row = 0, 0, 0, 0
while True:
    docs = (db.table("documents").select("id, image_alt").eq("status", "approved")
            .order("id").range(start, start + 199).execute()).data or []
    if not docs:
        break
    pending = [d for d in docs if str(d["id"]) not in indexed]
    if not pending:
        start += 200
        continue
    ocr = (db.table("document_ocr").select("file_id, extracted_text").eq("status", "done")
           .in_("file_id", [d["id"] for d in pending]).execute()).data or []
    texts = {str(r["file_id"]): r.get("extracted_text") for r in ocr}
    for d in pending:
        text = texts.get(str(d["id"])) or d.get("image_alt") or ""
        if len(text.strip()) < 50:
            continue
        try:
            written += index_document(d["id"], text)
            in_a_row = 0
        except Exception as exc:
            failed += 1
            in_a_row += 1
            print(f"skipped {d['id']}: {exc}")
            if in_a_row >= 5:
                sys.exit(f"Stopped after 5 failures in a row. Chunks written so far: {written}")
    start += 200
print(f"chunks written: {written}, documents failed: {failed}")