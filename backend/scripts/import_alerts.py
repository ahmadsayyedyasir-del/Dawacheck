"""Import DRAP alerts from a JSON file into the app's SQLite database (add new, update changed, keep the rest).

Run from backend/ (venv active):
    python scripts/import_alerts.py my_alerts.json --dry-run   # validate and show what would change
    python scripts/import_alerts.py my_alerts.json             # write

The file has the same format as seed/alerts.json: {"alerts": [ {alert_no, alert_date, product_name, generic_name,
manufacturer, classification, reason, source_url, verified_on, batch_nos: [...]}, ... ]}.
Copy batch numbers exactly as printed on the dra.gov.pk alert page, and set verified_on to the day you checked.
To make an alert permanent for every teammate, add it to seed/alerts.json instead (synced on every start).
"""
import argparse
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from app import db as dbmod  # noqa: E402
from app.services import alerts_store  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("file", type=Path)
    ap.add_argument("--dry-run", action="store_true", help="validate and report, write nothing")
    args = ap.parse_args()
    try:
        items = alerts_store.load_file(args.file)
    except (OSError, ValueError) as e:
        print(f"NOT IMPORTED: {e}")
        return 1
    dbmod.Base.metadata.create_all(dbmod.engine)
    dbmod.add_missing_columns(dbmod.engine)
    with dbmod.SessionLocal() as db:
        for item in items:
            alert, what = alerts_store.upsert(db, item, "import")
            print(f"  {what:<9} alert {item.alert_no:<4} {item.product_name}  batches: {', '.join(item.batch_nos)}")
        if args.dry_run:
            db.rollback()
            print("Dry run: nothing was written.")
        else:
            db.commit()
            print(f"Imported {len(items)} alert(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
