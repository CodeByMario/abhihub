"""
Background Indexer Module
Handles tokenization, alias expansion, and weighting for the search_documents table.
"""
import re
import json
from methods.supabase_helper import init_supabase
import logging

_ALNUM = re.compile(r"[A-Za-z0-9]+")

def _normalize(text: str) -> str:
    return (text or "").lower()

def _tokenize(text: str) -> list:
    return _ALNUM.findall(_normalize(text))

def generate_search_vector(title: str, subject_name: str, subject_code: str, aliases: list) -> dict:
    """
    Generate weighted tokens.
    Exact subject match = 100
    Title match = 70
    Alias match = 50
    """
    vector = {}
    
    def _add_tokens(text, weight):
        for token in _tokenize(text):
            vector[token] = max(vector.get(token, 0), weight)
            
    _add_tokens(subject_code, 100)
    _add_tokens(subject_name, 100)
    _add_tokens(title, 70)
    
    for alias in aliases:
        _add_tokens(alias, 50)
        
    return vector

def index_single_document(doc: dict, client=None) -> bool:
    """Index a single document record into search_documents immediately (event-driven)."""
    db = client or init_supabase()
    if not db:
        return False

    file_id = doc.get('file_id') or doc.get('id')
    if not file_id:
        return False

    try:
        subject_id = doc.get('subject_id')
        subject_name = doc.get('subject_name') or ""
        subject_code = doc.get('subject_code') or ""
        aliases = list(doc.get('aliases') or [])

        if subject_id and not (subject_name or subject_code):
            sub_res = db.table('subjects').select('name, subject_code').eq('id', subject_id).execute()
            if sub_res.data:
                subject_name = sub_res.data[0].get('name', '')
                subject_code = sub_res.data[0].get('subject_code', '')

                if subject_name:
                    words = [w for w in re.split(r'\W+', subject_name) if w and w.lower() not in ['and', 'of', 'the', '&']]
                    acronym = "".join([w[0] for w in words]).lower()
                    if len(acronym) > 1:
                        aliases.append(acronym)

            alias_res = db.table('subject_aliases').select('alias').eq('subject_id', subject_id).execute()
            if alias_res.data:
                aliases.extend([a.get('alias') for a in alias_res.data])

        title = doc.get('normalized_title') or doc.get('title') or ''
        vector = generate_search_vector(title, subject_name, subject_code, aliases)
        searchable_text = f"{title} {subject_name} {subject_code} {' '.join(aliases)}".lower().strip()

        existing = db.table('search_documents').select('file_id').eq('file_id', file_id).limit(1).execute()
        if existing.data:
            db.table('search_documents').update({
                'search_vector': vector,
                'normalized_title': searchable_text,
                'subject_id': subject_id,
                'status': 'ready'
            }).eq('file_id', file_id).execute()
        else:
            db.table('search_documents').insert({
                'file_id': file_id,
                'source': doc.get('source', 'uploads'),
                'subject_id': subject_id,
                'college_id': doc.get('college_id'),
                'department_id': doc.get('department_id'),
                'semester': doc.get('semester'),
                'search_vector': vector,
                'normalized_title': searchable_text,
                'status': 'ready'
            }).execute()
        return True
    except Exception as e:
        logging.error(f"Error indexing document {file_id}: {e}")
        try:
            db.table('search_documents').update({'status': 'failed'}).eq('file_id', file_id).execute()
        except Exception:
            pass
        return False


def process_pending_documents():
    """
    Reconcile any 'pending' documents in search_documents (batch fallback).
    """
    client = init_supabase()
    if not client: return False
    
    try:
        res = client.table('search_documents').select('*').eq('status', 'pending').limit(50).execute()
        docs = res.data or []
        
        if not docs: return True
        
        for doc in docs:
            index_single_document(doc, client=client)
                
        return True
    except Exception as e:
        if "10035" in str(e) or "WinError" in str(e):
            try:
                from methods.supabase_helper import reset_thread_client
                reset_thread_client()
            except Exception:
                pass
        logging.error(f"Indexer error: {e}")
        return False
