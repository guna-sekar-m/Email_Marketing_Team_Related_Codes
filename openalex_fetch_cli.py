#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
OpenAlex Authors Fetcher (CLI)
- Target: Hong Kong (HK) by default, but works for any ISO2 country code.
- Robust retries + exponential backoff + respect Retry-After
- Checkpoint/resume with OpenAlex cursor per (country, sort, orcid-flag)
- Append-only CSV (optionally Parquet) in chunks
- Cross-run de-duplication using a tiny SQLite index of seen IDs

Usage examples:
  python openalex_fetch_cli.py --country HK --per-page 200 --pages-limit 0
  python openalex_fetch_cli.py --country HK --require-orcid --pages-limit 500
  python openalex_fetch_cli.py --country HK --to-parquet

Tip:
  Set a contact email for User-Agent:
    - as arg:  --email you@domain.com
    - or env:  OPENALEX_EMAIL=you@domain.com
"""

import os
import sys
import json
import time
import math
import random
import argparse
import sqlite3
import contextlib
from pathlib import Path
from typing import List, Dict, Any, Iterable, Optional, Set

import requests
import pandas as pd
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

BASE_URL = "https://api.openalex.org/authors"

# ---------- Paths / defaults ----------
DEFAULT_OUTPUT_DIR = Path("openalex_outputs")
DEFAULT_CHECKPOINT_DIR = Path("openalex_checkpoints")
DEFAULT_INDEX_DB = Path("openalex_index.sqlite")


# ---------- SQLite de-dup index (IDs across runs) ----------
def ensure_index_db(db_path: Path):
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("CREATE TABLE IF NOT EXISTS seen (id TEXT PRIMARY KEY)")
        conn.commit()


def get_existing_ids(db_path: Path, ids: Iterable[str]) -> Set[str]:
    ids = [i for i in ids if i]
    if not ids:
        return set()
    placeholders = ",".join("?" for _ in ids)
    q = f"SELECT id FROM seen WHERE id IN ({placeholders})"
    with sqlite3.connect(db_path) as conn:
        cur = conn.execute(q, ids)
        return {row[0] for row in cur.fetchall()}


def insert_seen_ids(db_path: Path, ids: Iterable[str]):
    ids = [(i,) for i in ids if i]
    if not ids:
        return
    with sqlite3.connect(db_path) as conn:
        conn.executemany("INSERT OR IGNORE INTO seen (id) VALUES (?)", ids)
        conn.commit()


# ---------- Checkpoint helpers ----------
def checkpoint_path(checkpoint_dir: Path, iso2: str, sort_by: str, require_orcid: bool) -> Path:
    flag = "orcid" if require_orcid else "all"
    safe_sort = sort_by.replace(":", "_")
    return checkpoint_dir / f"{iso2}_{safe_sort}_{flag}.json"


def load_checkpoint(checkpoint_dir: Path, iso2: str, sort_by: str, require_orcid: bool) -> Dict[str, Any]:
    p = checkpoint_path(checkpoint_dir, iso2, sort_by, require_orcid)
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_checkpoint(checkpoint_dir: Path, iso2: str, sort_by: str, require_orcid: bool,
                    cursor: Optional[str], pages_done: int, total_rows: int):
    p = checkpoint_path(checkpoint_dir, iso2, sort_by, require_orcid)
    p.parent.mkdir(parents=True, exist_ok=True)
    data = {"cursor": cursor, "pages_done": pages_done, "total_rows": total_rows, "ts": time.time()}
    p.write_text(json.dumps(data), encoding="utf-8")


# ---------- Requests session with retries ----------
def make_retrying_session(email: Optional[str], max_retries: int, backoff_factor: float, pool: int, timeout: int):
    sess = requests.Session()
    ua_email = email or os.getenv("OPENALEX_EMAIL") or "YOUR_EMAIL@example.com"
    sess.headers.update({"User-Agent": f"openalex-cli/1.2 (mailto:{ua_email})"})
    retry = Retry(
        total=max_retries,
        connect=max_retries,
        read=max_retries,
        backoff_factor=backoff_factor,  # 1.2, 2.4, 4.8, ...
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset(["GET"]),
        respect_retry_after_header=True,
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry, pool_connections=pool, pool_maxsize=pool)
    sess.mount("https://", adapter)
    sess.mount("http://", adapter)
    # Pack timeout into session for convenience
    sess.request_timeout = timeout
    return sess


# ---------- Row extraction (same columns as your Streamlit app) ----------
def author_to_row(author: Dict[str, Any], iso2: str) -> Dict[str, Any]:
    author_id = author.get("id")
    orcid = author.get("orcid")
    display_name = author.get("display_name")

    institution_name = None
    author_country = None
    lki = author.get("last_known_institutions") or []
    if lki:
        inst0 = lki[0] or {}
        institution_name = inst0.get("display_name")
        author_country = inst0.get("country_code")
    if not institution_name:
        affs = author.get("affiliations") or []
        if affs and isinstance(affs[0], dict):
            inst = (affs[0].get("institution") or {})
            institution_name = inst.get("display_name")
            author_country = author_country or inst.get("country_code")

    summary_stats = author.get("summary_stats") or {}
    h_index = summary_stats.get("h_index")
    citations_count = author.get("cited_by_count")

    # Domains / Fields / Subfields (no topics list itself)
    domains_list: List[str] = []
    fields_set: Set[str] = set()
    subfields_set: Set[str] = set()

    for topic in (author.get("topics") or [])[:10]:
        if not isinstance(topic, dict):
            continue
        dom_name = (topic.get("domain") or {}).get("display_name")
        if dom_name and dom_name not in domains_list:
            domains_list.append(dom_name)
        fld = (topic.get("field") or {}).get("display_name")
        if fld:
            fields_set.add(fld)
        subfld = (topic.get("subfield") or {}).get("display_name")
        if subfld:
            subfields_set.add(subfld)

    domains = "; ".join(domains_list) if domains_list else None
    fields_str = "; ".join(sorted(fields_set)) if fields_set else None
    subfields_str = "; ".join(sorted(subfields_set)) if subfields_set else None

    return {
        "ID": author_id,
        "ORCID": orcid,
        "Name": display_name,
        "Institution": institution_name,
        "Country": author_country or iso2,
        "H-index": h_index,
        "Citations": citations_count,
        "Domains": domains,
        "Fields": fields_str,
        "Subfields": subfields_str,
        "ISO2": iso2,
    }


# ---------- Incremental writers ----------
def csv_writer_factory(output_dir: Path, iso2: str, sort_by: str, require_orcid: bool):
    output_dir.mkdir(parents=True, exist_ok=True)
    flag = "orcid" if require_orcid else "all"
    safe_sort = sort_by.replace(":", "_")
    out_path = output_dir / f"{iso2}_{safe_sort}_{flag}.csv"
    header_written = out_path.exists()

    def write_rows(rows: List[Dict[str, Any]]):
        nonlocal header_written
        if not rows:
            return
        df_chunk = pd.DataFrame(rows)
        # cheap within-chunk de-dup
        if "ID" in df_chunk.columns:
            df_chunk = df_chunk.drop_duplicates(subset=["ID"])
        df_chunk.to_csv(out_path, mode="a", header=not header_written, index=False, encoding="utf-8")
        header_written = True

    return write_rows, out_path


def parquet_writer_factory(output_dir: Path, iso2: str, sort_by: str, require_orcid: bool):
    # Optional Parquet; needs pyarrow or fastparquet
    output_dir.mkdir(parents=True, exist_ok=True)
    flag = "orcid" if require_orcid else "all"
    safe_sort = sort_by.replace(":", "_")
    out_path = output_dir / f"{iso2}_{safe_sort}_{flag}.parquet"

    def write_rows(rows: List[Dict[str, Any]]):
        if not rows:
            return
        try:
            df_chunk = pd.DataFrame(rows)
            if "ID" in df_chunk.columns:
                df_chunk = df_chunk.drop_duplicates(subset=["ID"])
            # append-friendly parquet (requires pyarrow >= 2.6)
            if out_path.exists():
                # append by reading & concatenating (safe but slower)
                old = pd.read_parquet(out_path)
                df_out = pd.concat([old, df_chunk], ignore_index=True)
                if "ID" in df_out.columns:
                    df_out = df_out.drop_duplicates(subset=["ID"])
                df_out.to_parquet(out_path, index=False)
            else:
                df_chunk.to_parquet(out_path, index=False)
        except Exception as e:
            print(f"[WARN] Parquet write failed (install pyarrow?): {e}", file=sys.stderr)

    return write_rows, out_path


# ---------- Core fetch loop ----------
def fetch_country(
    iso2: str,
    per_page: int,
    pages_limit: int,  # 0 = no limit (until cursor exhausted)
    sort_by: str,
    require_orcid: bool,
    session: requests.Session,
    checkpoint_dir: Path,
    index_db: Path,
    output_dir: Path,
    chunk_every: int = 8,
    sleep_min: float = 0.12,
    sleep_max: float = 0.35,
):
    # Writers
    write_csv, csv_path = csv_writer_factory(output_dir, iso2, sort_by, require_orcid)
    # Optional Parquet chosen later per args
    parquet_writer = None

    # Resume cursor
    ckpt = load_checkpoint(checkpoint_dir, iso2, sort_by, require_orcid)
    cursor = ckpt.get("cursor", "*")
    pages_done = int(ckpt.get("pages_done", 0))
    total_rows_written = int(ckpt.get("total_rows", 0))

    filt = f"last_known_institutions.country_code:{iso2}"
    if require_orcid:
        filt += ",has_orcid:true"

    print(f"[INFO] Start fetch: ISO2={iso2} sort='{sort_by}' orcid={require_orcid} per_page={per_page}")
    print(f"[INFO] Checkpoint: pages_done={pages_done}, total_rows={total_rows_written}, cursor={'*' if cursor=='*' else '…'}")

    page_counter = 0
    while True:
        if pages_limit and page_counter >= pages_limit:
            print(f"[INFO] Reached pages_limit={pages_limit}. Stopping slice.")
            break
        if not cursor:
            print("[INFO] Cursor exhausted by server. Done.")
            break

        params = {
            "filter": filt,
            "sort": sort_by,
            "per_page": per_page,
            "cursor": cursor,
        }

        try:
            r = session.get(BASE_URL, params=params, timeout=getattr(session, "request_timeout", 60))
            if r.status_code >= 400:
                # Let retries handle most; if we got here, gently pause then raise to outer try for a single soft fail
                time.sleep(2.0)
                r.raise_for_status()
            data = r.json()
        except Exception as e:
            # If retries still failed, surface the error but keep checkpoint
            print(f"[ERROR] Request failed after retries: {e}", file=sys.stderr)
            # Save current checkpoint before exiting
            save_checkpoint(checkpoint_dir, iso2, sort_by, require_orcid, cursor, pages_done, total_rows_written)
            raise

        results = data.get("results", []) or []
        ids_batch = [res.get("id") for res in results if isinstance(res, dict)]

        # Cross-run de-dup with SQLite (ensures append file stays unique)
        existing = get_existing_ids(index_db, ids_batch)
        new_rows: List[Dict[str, Any]] = []
        for author in results:
            if not isinstance(author, dict):
                continue
            aid = author.get("id")
            if not aid or aid in existing:
                continue
            new_rows.append(author_to_row(author, iso2))

        # Write chunk(s)
        write_csv(new_rows)
        if parquet_writer is not None:
            parquet_writer(new_rows)

        # Mark IDs as seen
        insert_seen_ids(index_db, [row["ID"] for row in new_rows])

        # Progress bookkeeping
        n_batch = len(new_rows)
        total_rows_written += n_batch
        pages_done += 1
        page_counter += 1

        meta = data.get("meta") or {}
        cursor = meta.get("next_cursor")

        # Save checkpoint every page
        save_checkpoint(checkpoint_dir, iso2, sort_by, require_orcid, cursor, pages_done, total_rows_written)

        # Console progress
        est_total = meta.get("count")
        if est_total is not None:
            print(f"[PAGE {pages_done}] wrote {n_batch} new rows | total_written={total_rows_written} | est_total={est_total}")
        else:
            print(f"[PAGE {pages_done}] wrote {n_batch} new rows | total_written={total_rows_written}")

        # Gentle jitter between calls
        time.sleep(random.uniform(sleep_min, sleep_max))

    return {"csv": csv_path, "rows_written": total_rows_written, "pages_done": pages_done}


def main():
    ap = argparse.ArgumentParser(description="Fetch OpenAlex authors by country with resume/backoff/chunking.")
    ap.add_argument("--country", default="HK", help="ISO2 country code (default: HK for Hong Kong)")
    ap.add_argument("--per-page", type=int, default=200, help="Per-page count (max 200). Default: 200")
    ap.add_argument("--pages-limit", type=int, default=0,
                    help="Max cursor pages to fetch this run (0 = until cursor exhausted). Default: 0")
    ap.add_argument("--sort-by", default="works_count:desc",
                    choices=["works_count:desc", "cited_by_count:desc", "relevance_score:desc"],
                    help="Sort order. Default: works_count:desc")
    ap.add_argument("--require-orcid", action="store_true", help="Only authors with ORCID (default: off)")
    ap.add_argument("--email", default=None, help="Email for User-Agent (or set OPENALEX_EMAIL env var)")
    ap.add_argument("--timeout", type=int, default=60, help="Request timeout seconds (default: 60)")
    ap.add_argument("--max-retries", type=int, default=8, help="Total retries for requests (default: 8)")
    ap.add_argument("--backoff-factor", type=float, default=1.2, help="Exponential backoff factor (default: 1.2)")
    ap.add_argument("--pool", type=int, default=20, help="HTTP connection pool size (default: 20)")
    ap.add_argument("--sleep-min", type=float, default=0.12, help="Min sleep between pages (default: 0.12)")
    ap.add_argument("--sleep-max", type=float, default=0.35, help="Max sleep between pages (default: 0.35)")
    ap.add_argument("--chunk-every", type=int, default=8, help="(internal) chunking cadence; keep default")
    ap.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR, help="Directory for outputs")
    ap.add_argument("--checkpoint-dir", type=Path, default=DEFAULT_CHECKPOINT_DIR, help="Directory for checkpoints")
    ap.add_argument("--index-db", type=Path, default=DEFAULT_INDEX_DB, help="SQLite path for seen IDs")
    ap.add_argument("--to-parquet", action="store_true", help="Also write Parquet alongside CSV")
    ap.add_argument("--reset", action="store_true",
                    help="Ignore existing checkpoint (does NOT delete the file or seen-ID index)")

    args = ap.parse_args()

    # Prep dirs / index
    args.output_dir.mkdir(parents=True, exist_ok=True)
    args.checkpoint_dir.mkdir(parents=True, exist_ok=True)
    ensure_index_db(args.index_db)

    # Session with robust retries
    session = make_retrying_session(
        email=args.email,
        max_retries=args.max_retries,
        backoff_factor=args.backoff_factor,
        pool=args.pool,
        timeout=args.timeout,
    )

    # If reset: wipe cursor in-memory (keep file so you can revert if needed)
    if args.reset:
        cp = checkpoint_path(args.checkpoint_dir, args.country, args.sort_by, args.require_orcid)
        if cp.exists():
            print(f"[INFO] --reset specified: ignoring checkpoint at {cp} (file not deleted).")
        # A simple way: temporarily rename it so load_checkpoint won't find it this run
        tmp = cp.with_suffix(".json.ignored")
        try:
            cp.rename(tmp)
            # put back after run
            moved = True
        except Exception:
            moved = False
    else:
        moved = False
        tmp = None

    try:
        # Optional parquet writer
        parquet_writer = None
        if args.to_parquet:
            # set the factory output in scope by calling once (no write yet)
            parquet_writer, parquet_path = parquet_writer_factory(
                args.output_dir, args.country, args.sort_by, args.require_orcid
            )
            # Attach to global function via closure trick (simple for this script)
            globals()["_parquet_writer"] = parquet_writer  # not strictly needed

        result = fetch_country(
            iso2=args.country,
            per_page=min(max(args.per_page, 10), 200),
            pages_limit=max(args.pages_limit, 0),
            sort_by=args.sort_by,
            require_orcid=args.require_orcid,
            session=session,
            checkpoint_dir=args.checkpoint_dir,
            index_db=args.index_db,
            output_dir=args.output_dir,
            chunk_every=max(args.chunk_every, 1),
            sleep_min=max(args.sleep_min, 0.01),
            sleep_max=max(args.sleep_max, 0.02),
        )
        print(f"[DONE] Wrote rows={result['rows_written']} pages_done={result['pages_done']}")
        print(f"[DONE] CSV at: {result['csv'].resolve()}")
    finally:
        # If we moved the checkpoint aside for --reset, restore it after run
        if args.reset and moved and tmp is not None:
            try:
                # If a new checkpoint was created this run, keep the new one.
                new_cp = checkpoint_path(args.checkpoint_dir, args.country, args.sort_by, args.require_orcid)
                if not new_cp.exists():
                    tmp.rename(new_cp)
                else:
                    # both exist; keep the newer one (this run)
                    tmp.unlink(missing_ok=True)
            except Exception:
                pass


if __name__ == "__main__":
    main()
