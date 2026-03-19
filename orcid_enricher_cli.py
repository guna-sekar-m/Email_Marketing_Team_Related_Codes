#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
ORCID Enricher (CLI)
- Reads a CSV (must include an ORCID column; auto-detected if not given).
- For each row with a non-empty ORCID, fetches from ORCID Public API v3:
  Full Name, Alternate Names, Public Emails, Most-Recent Education, Most-Recent Employment.
- Appends results to an output CSV that includes all original columns + ORCID_* columns.
- Checkpoint/resume by **processed rows** (not written rows) to ensure perfect continuation.
- Global rate limiter + thread pool + robust HTTP retries + token auto-refresh.

Examples:
  python orcid_enricher_cli.py --in input.csv --out orcid_enriched.csv
  python orcid_enricher_cli.py --in input.csv --out orcid_enriched.csv --orcid-col ORCID
  python orcid_enricher_cli.py --in input.csv --out orcid_enriched.csv --chunk-size 10000 --max-workers 8 --target-rps 8
  # override creds (or use env ORCID_CLIENT_ID / ORCID_CLIENT_SECRET)
  python orcid_enricher_cli.py --in input.csv --out orcid_enriched.csv --client-id APP-XXXXX --client-secret XXXXX
"""

import os
import csv
import json
import time
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, Any, List

import requests
import pandas as pd
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

# -----------------------------
# ORCID endpoints
# -----------------------------
ORCID_TOKEN_URL  = "https://orcid.org/oauth/token"
ORCID_RECORD_URL = "https://pub.orcid.org/v3.0/{orcid}/record"

# -----------------------------
# Defaults (overridable)
# -----------------------------
DEFAULT_CLIENT_ID     = os.getenv("ORCID_CLIENT_ID", "APP-7ZULDBBLV008KGQ2")
DEFAULT_CLIENT_SECRET = os.getenv("ORCID_CLIENT_SECRET", "497c6f54-de1e-4d9e-bb94-180c448399be")

# -----------------------------
# Helpers
# -----------------------------
def extract_year(date_dict):
    return int(date_dict.get("year", {}).get("value", 0)) if date_dict else 0

def safe_get(d, *keys, default=None):
    cur = d
    for k in keys:
        if cur is None:
            return default
        cur = cur.get(k, None) if isinstance(cur, dict) else None
    return cur if cur is not None else default

def normalize_orcid(orcid_raw: str) -> str:
    if not orcid_raw:
        return ""
    s = str(orcid_raw).strip()
    s = (s.replace("https://orcid.org/", "")
           .replace("http://orcid.org/", "")
           .replace("orcid.org/", ""))
    digits = [c for c in s if c.isdigit() or c.upper() == "X"]
    s2 = "".join(digits)
    if len(s2) == 16:
        return f"{s2[0:4]}-{s2[4:8]}-{s2[8:12]}-{s2[12:16]}"
    return s

def extract_basic_fields(record: Dict[str, Any]):
    # Full name
    name_obj = safe_get(record, "person", "name", default={}) or {}
    credit_name = safe_get(name_obj, "credit-name", "value")
    given = safe_get(name_obj, "given-names", "value", default="") or ""
    family = safe_get(name_obj, "family-name", "value", default="") or ""
    fallback_full = " ".join([given, family]).strip()
    full_name = (credit_name or fallback_full) or ""

    # Alternate names
    other_names = safe_get(record, "person", "other-names", "other-name", default=[]) or []
    alt_names = []
    for o in other_names:
        content = o.get("content")
        if content:
            alt_names.extend([p.strip() for p in content.split(",") if p.strip()])

    # Emails (public)
    emails = safe_get(record, "person", "emails", "email", default=[]) or []
    email_list = [e.get("email") for e in emails if e.get("email")]

    # Education (most recent)
    educations = safe_get(record, "activities-summary", "educations", "affiliation-group", default=[]) or []
    education_entries = []
    for edu in educations:
        for s in (edu.get("summaries") or []):
            e = s.get("education-summary", {}) or {}
            org = safe_get(e, "organization", "name", default="") or ""
            role = e.get("role-title", "") or ""
            dept = e.get("department-name", "") or ""
            start = extract_year(e.get("start-date"))
            end = extract_year(e.get("end-date"))
            education_entries.append({"org": org, "role": role, "dept": dept, "start": start, "end": end})
    recent_edu = max(education_entries, key=lambda x: (x["end"], x["start"])) if education_entries else None
    edu_str = ""
    if recent_edu:
        end_str = str(recent_edu["end"]) if recent_edu["end"] else "Present"
        start_str = str(recent_edu["start"]) if recent_edu["start"] else "—"
        parts = []
        if recent_edu["role"]:
            parts.append(recent_edu["role"])
        if recent_edu["dept"]:
            parts.append(f"in {recent_edu['dept']}")
        if recent_edu["org"]:
            parts.append(f", {recent_edu['org']}")
        seg = " ".join(parts).strip(", ").strip()
        edu_str = f"{seg} ({start_str}–{end_str})"

    # Employment (most recent)
    employments = safe_get(record, "activities-summary", "employments", "affiliation-group", default=[]) or []
    employment_entries = []
    for emp in employments:
        for s in (emp.get("summaries") or []):
            e = s.get("employment-summary", {}) or {}
            org = safe_get(e, "organization", "name", default="") or ""
            role = e.get("role-title", "") or ""
            dept = e.get("department-name", "") or ""
            start = extract_year(e.get("start-date"))
            end = extract_year(e.get("end-date"))
            employment_entries.append({"org": org, "role": role, "dept": dept, "start": start, "end": end})
    recent_emp = max(employment_entries, key=lambda x: (x["end"], x["start"])) if employment_entries else None
    emp_str = ""
    if recent_emp:
        end_str = str(recent_emp["end"]) if recent_emp["end"] else "Present"
        start_str = str(recent_emp["start"]) if recent_emp["start"] else "—"
        parts = []
        if recent_emp["role"]:
            parts.append(recent_emp["role"])
        if recent_emp["dept"]:
            parts.append(f"in {recent_emp['dept']}")
        if recent_emp["org"]:
            parts.append(f", {recent_emp['org']}")
        seg = " ".join(parts).strip(", ").strip()
        emp_str = f"{seg} ({start_str}–{end_str})"

    return (
        full_name,
        ", ".join(alt_names) if alt_names else "",
        ", ".join(email_list) if email_list else "",
        edu_str,
        emp_str,
    )

# -----------------------------
# Token/session, with auto-refresh
# -----------------------------
def get_access_token(client_id: str, client_secret: str) -> str:
    data = {
        "client_id": client_id,
        "client_secret": client_secret,
        "grant_type": "client_credentials",
        "scope": "/read-public",
    }
    headers = {"Accept": "application/json"}
    resp = requests.post(ORCID_TOKEN_URL, data=data, headers=headers, timeout=30)
    resp.raise_for_status()
    return resp.json()["access_token"]

class TokenBox:
    """Mutable holder so refreshed token can propagate to workers."""
    def __init__(self, value: str):
        self.value = value

def make_session(max_retries=6, backoff_factor=0.8, timeout=45) -> requests.Session:
    s = requests.Session()
    r = Retry(
        total=max_retries,
        connect=max_retries,
        read=max_retries,
        backoff_factor=backoff_factor,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset(["GET", "POST"]),
        respect_retry_after_header=True,
        raise_on_status=False,
    )
    s.mount("https://", HTTPAdapter(max_retries=r))
    s.request_timeout = timeout
    return s

def fetch_orcid_record(session: requests.Session, token_box: TokenBox, orcid_id: str,
                       client_id: str, client_secret: str) -> Dict[str, Any]:
    def _do(tkn):
        headers = {"Accept": "application/json", "Authorization": f"Bearer {tkn}"}
        url = ORCID_RECORD_URL.format(orcid=orcid_id)
        return session.get(url, headers=headers, timeout=session.request_timeout)

    resp = _do(token_box.value)
    if resp.status_code == 401:
        # refresh once
        try:
            token_box.value = get_access_token(client_id, client_secret)
            resp = _do(token_box.value)
        except Exception:
            pass
    if resp.status_code >= 400:
        resp.raise_for_status()
    return resp.json()

# -----------------------------
# Rate limiter
# -----------------------------
class RateLimiter:
    def __init__(self, rps: float):
        self.min_interval = 1.0 / max(rps, 0.1)
        self._last = 0.0
    def wait(self):
        now = time.time()
        to_wait = self.min_interval - (now - self._last)
        if to_wait > 0:
            time.sleep(to_wait)
        self._last = time.time()

# -----------------------------
# Row processor (returns dict or None if ORCID missing)
# -----------------------------
def process_row(row_dict: Dict[str, Any], orcid_col: str,
                session: requests.Session, token_box: TokenBox,
                limiter: RateLimiter, client_id: str, client_secret: str):
    orcid_raw = str(row_dict.get(orcid_col, "")).strip()
    orcid_id = normalize_orcid(orcid_raw)
    if not orcid_id:
        # Skip blank ORCID rows entirely
        return None

    full_name = alt_names = emails = edu = emp = ""
    error = ""
    try:
        limiter.wait()
        rec = fetch_orcid_record(session, token_box, orcid_id, client_id, client_secret)
        full_name, alt_names, emails, edu, emp = extract_basic_fields(rec)
    except Exception as e:
        error = f"fetch_error: {e}"

    out_row = dict(row_dict)
    out_row.update({
        "ORCID_ID": orcid_id,
        "ORCID_Full_Name": full_name,
        "ORCID_Alternate_Names": alt_names,
        "ORCID_Emails_Public": emails if emails else "No public emails",
        "ORCID_Most_Recent_Education": edu,
        "ORCID_Most_Recent_Employment": emp,
        "ORCID_Error": error,
    })
    return out_row

# -----------------------------
# Checkpoint helpers (by processed rows)
# -----------------------------
def ensure_out_header(path_csv: str, header_cols: List[str]):
    if not os.path.exists(path_csv):
        with open(path_csv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=header_cols)
            w.writeheader()

def load_checkpoint(path_ckpt: str):
    if os.path.exists(path_ckpt):
        try:
            with open(path_ckpt, "r", encoding="utf-8") as f:
                data = json.load(f)
                return int(data.get("processed_rows", 0)), int(data.get("written_rows", 0))
        except Exception:
            return 0, 0
    return 0, 0

def save_checkpoint(path_ckpt: str, processed_rows: int, written_rows: int):
    with open(path_ckpt, "w", encoding="utf-8") as f:
        json.dump({"processed_rows": processed_rows, "written_rows": written_rows}, f)

# -----------------------------
# ORCID column auto-detect
# -----------------------------
def _norm_col(s: str) -> str:
    return "".join(ch for ch in s.lower() if ch.isalnum())

ORCID_CANDIDATES = {
    "orcid", "orcidid", "orcididentifier", "orcid_identifier",
    "orcidno", "orcidnumber", "orcidprofile", "orcidprofileid"
}

def autodetect_orcid_col(columns: List[str]) -> str:
    for c in columns:
        if _norm_col(c) in ORCID_CANDIDATES:
            return c
    return ""

# -----------------------------
# Main pipeline
# -----------------------------
def run_cli(in_path: str, out_path: str, ckpt_path: str, orcid_col: str,
            client_id: str, client_secret: str,
            chunk_size: int, max_workers: int, target_rps: float,
            timeout: int, retries: int, backoff: float):

    if not os.path.exists(in_path):
        raise FileNotFoundError(in_path)

    # Determine total rows (for progress)
    try:
        with open(in_path, "r", encoding="utf-8", errors="ignore") as fh:
            total_rows = sum(1 for _ in fh) - 1
        total_rows = max(total_rows, 0)
    except Exception:
        total_rows = 0

    # Read small head for columns and autodetect ORCID col
    head_df = pd.read_csv(in_path, nrows=1)
    orig_cols = list(head_df.columns)
    if not orcid_col:
        orcid_col = autodetect_orcid_col(orig_cols)
        if not orcid_col:
            raise ValueError("ORCID column not found. Pass --orcid-col <colname> or name your column like 'ORCID'.")

    # Output header (original + ORCID_* fields)
    header_cols = orig_cols + [
        "ORCID_ID","ORCID_Full_Name","ORCID_Alternate_Names","ORCID_Emails_Public",
        "ORCID_Most_Recent_Education","ORCID_Most_Recent_Employment","ORCID_Error"
    ]
    ensure_out_header(out_path, header_cols)

    # Resume state
    processed_rows, written_rows = load_checkpoint(ckpt_path)
    print(f"[INFO] Start | processed={processed_rows} written={written_rows} total={total_rows or 'unknown'}")

    # Networking
    token_box = TokenBox(get_access_token(client_id, client_secret))
    session   = make_session(max_retries=retries, backoff_factor=backoff, timeout=timeout)
    limiter   = RateLimiter(target_rps)

    # Position reader at resume
    reader = pd.read_csv(in_path, chunksize=chunk_size)
    chunks_to_skip = processed_rows // chunk_size
    for _ in range(chunks_to_skip):
        try:
            next(reader)
        except StopIteration:
            print("[INFO] Past EOF — nothing to process.")
            return
    partial_skip = processed_rows % chunk_size

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        first_chunk = True
        for chunk_df in reader:
            if first_chunk and partial_skip:
                chunk_df = chunk_df.iloc[partial_skip:].copy()
            first_chunk = False

            records = chunk_df.to_dict(orient="records")
            futures = [pool.submit(
                process_row, r, orcid_col, session, token_box, limiter, client_id, client_secret
            ) for r in records]

            out_batch: List[Dict[str, Any]] = []
            for fut in as_completed(futures):
                out_rec = fut.result()
                if out_rec is not None:  # skip blanks
                    out_batch.append(out_rec)

            # Append to output
            if out_batch:
                with open(out_path, "a", newline="", encoding="utf-8") as f:
                    w = csv.DictWriter(f, fieldnames=header_cols)
                    for r in out_batch:
                        w.writerow(r)
                written_rows += len(out_batch)

            # Update processed rows by ALL records in this chunk
            processed_rows += len(records)
            save_checkpoint(ckpt_path, processed_rows, written_rows)

            if total_rows:
                pct = 100.0 * processed_rows / total_rows
                print(f"[PROGRESS] processed {processed_rows}/{total_rows} ({pct:.2f}%) | written {written_rows}")
            else:
                print(f"[PROGRESS] processed {processed_rows} | written {written_rows}")

    print(f"[DONE] processed={processed_rows} written={written_rows}")
    print(f"[OUT ] {os.path.abspath(out_path)}")
    print(f"[CKPT] {os.path.abspath(ckpt_path)}")

# -----------------------------
# CLI
# -----------------------------
def main():
    ap = argparse.ArgumentParser(description="ORCID Enricher CLI (checkpoint/resume, threads, throttling, token refresh)")
    ap.add_argument("--in", dest="in_path", required=True, help="Input CSV path")
    ap.add_argument("--out", dest="out_path", required=True, help="Output CSV path (append/resume safe)")
    ap.add_argument("--checkpoint", dest="ckpt_path", default=None,
                    help="Checkpoint JSON path (default: <out>.checkpoint.json)")
    ap.add_argument("--orcid-col", dest="orcid_col", default="", help="Name of the ORCID column (auto-detected if omitted)")

    ap.add_argument("--client-id", default=DEFAULT_CLIENT_ID, help="ORCID client_id (or env ORCID_CLIENT_ID)")
    ap.add_argument("--client-secret", default=DEFAULT_CLIENT_SECRET, help="ORCID client_secret (or env ORCID_CLIENT_SECRET)")

    ap.add_argument("--chunk-size", type=int, default=10000, help="Rows per chunk (default: 10000)")
    ap.add_argument("--max-workers", type=int, default=8, help="Threads (default: 8)")
    ap.add_argument("--target-rps", type=float, default=8.0, help="Requests/sec throttle (default: 8.0)")

    ap.add_argument("--timeout", type=int, default=45, help="HTTP timeout seconds (default: 45)")
    ap.add_argument("--retries", type=int, default=6, help="Max HTTP retries (default: 6)")
    ap.add_argument("--backoff", type=float, default=0.8, help="Exponential backoff factor (default: 0.8)")

    ap.add_argument("--reset", action="store_true", help="Delete checkpoint and output before starting")

    args = ap.parse_args()

    ckpt = args.ckpt_path or (args.out_path + ".checkpoint.json")
    if args.reset:
        for p in (args.out_path, ckpt):
            if p and os.path.exists(p):
                os.remove(p)
        print("[INFO] Reset complete: removed output and checkpoint.")

    run_cli(
        in_path=args.in_path,
        out_path=args.out_path,
        ckpt_path=ckpt,
        orcid_col=args.orcid_col,
        client_id=args.client_id,
        client_secret=args.client_secret,
        chunk_size=args.chunk_size,
        max_workers=args.max_workers,
        target_rps=args.target_rps,
        timeout=args.timeout,
        retries=args.retries,
        backoff=args.backoff,
    )

if __name__ == "__main__":
    main()
