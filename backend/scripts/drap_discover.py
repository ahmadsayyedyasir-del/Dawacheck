"""Check dra.gov.pk for DRAP alerts (same as the "Check DRAP now" button) and print what needs review.

Run from backend/ (venv active):
    python scripts/drap_discover.py              # newest alerts (Recall page 1, feed, All Updates, Safety page)
    python scripts/drap_discover.py --pages 3    # also read older alerts (10 more per Recall page)
    python scripts/drap_discover.py --no-pdfs    # skip the PDF cross-check

New notices are saved as pending. Nothing is approved here: approve them on the DRAP alerts page of the app.
The same politeness limits apply (robots.txt, a pause between requests, a cap per run, one run per minute).
"""
import argparse
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from app import db as dbmod  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.main import init_db  # noqa: E402
from app.services import drap_discovery as disc  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pages", type=int, default=1, help=f"Recall Alerts pages to read (1-{disc.MAX_RECALL_PAGES})")
    ap.add_argument("--no-pdfs", action="store_true", help="do not download alert PDFs")
    args = ap.parse_args()
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
    init_db()
    s = get_settings()
    with dbmod.SessionLocal() as db:
        wait = disc.seconds_until_allowed(db, s.DRAP_MIN_INTERVAL_S)
        if wait:
            print(f"DRAP was checked less than {s.DRAP_MIN_INTERVAL_S} s ago; try again in {wait} s.")
            return 1
        fetcher = disc.PoliteFetcher(delay_s=s.DRAP_REQUEST_DELAY_S, max_requests=s.DRAP_MAX_REQUESTS)
        run = disc.run_discovery(db, fetcher, pages=args.pages, fetch_pdfs=not args.no_pdfs)
        print(f"Run {run.id}: {run.status}, {run.requests_made} requests to dra.gov.pk")
        for k, v in (run.summary or {}).items():
            print(f"  {k:20} {v}")
        for e in run.errors or []:
            print(f"  ! {e['source']}: {e['error']}")
        from sqlalchemy import select
        from app.models import DrapDiscovery
        todo = list(db.scalars(select(DrapDiscovery).where(DrapDiscovery.review_status.in_(("pending", "deferred")))
                               .order_by(DrapDiscovery.id)))
        print(f"\n{len(todo)} notice(s) waiting for a person to review:")
        for d in todo:
            prods = (d.draft or d.extracted or {}).get("products") or []
            batches = ", ".join(b for p in prods for b in p.get("batch_nos", [])) or "no batch read"
            flag = " (CHANGED on DRAP after review)" if d.changed_after_review else ""
            print(f"  [{d.extraction_status:12}] {d.alert_no or '-':>3}  {d.title[:70]}{flag}\n"
                  f"                      batches: {batches}\n                      {d.source_url}")
    return 0 if run.status != "failed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
