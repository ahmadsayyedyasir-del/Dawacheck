"""Seed data (backend/seed/alerts.json) loads into a temporary database through the real startup loader."""
import json

import pytest
from sqlalchemy import select

from app import db as dbmod
from app.config import SEED_ALERTS
from app.models import Alert, AlertBatch
from app.routers.alerts import add_alert
from app.schemas import AlertIn
from app.services.matcher import batch_norm

ALLOWED = {"falsified", "substandard", "unregistered", "recall"}


@pytest.fixture
def seed():
    return json.loads(SEED_ALERTS.read_text(encoding="utf-8"))["alerts"]


@pytest.fixture
def session(tmp_path):
    dbmod.init_engine(f"sqlite:///{(tmp_path / 'seed.db').as_posix()}")
    dbmod.Base.metadata.create_all(dbmod.engine)
    with dbmod.SessionLocal() as db:
        # same steps as main.init_db() (not imported: it pulls in Pillow via the checks router)
        for item in json.loads(SEED_ALERTS.read_text(encoding="utf-8"))["alerts"]:
            add_alert(db, AlertIn.model_validate(item))
        db.commit()
        yield db
    dbmod.engine.dispose()


def test_all_alerts_load(session, seed):
    assert session.query(Alert).count() == len(seed) > 0


def test_batch_count_matches_seed(session, seed):
    assert session.query(AlertBatch).count() == sum(len(a["batch_nos"]) for a in seed)


def test_every_batch_norm_is_normalised(session, seed):
    batches = session.scalars(select(AlertBatch)).all()
    assert batches
    for b in batches:
        assert b.batch_norm and b.batch_norm == batch_norm(b.batch_no)
    stored = sorted(b.batch_no for b in batches)
    assert stored == sorted(n for a in seed for n in a["batch_nos"])  # exactly as printed in the alert


def test_required_fields_and_classification(seed):
    for a in seed:
        assert a["source_url"].startswith("https://www.dra.gov.pk/")
        assert a["classification"] in ALLOWED
        assert a["reason"] and a["batch_nos"]


def test_alert_no_and_product_unique_together(seed):
    keys = [(a["alert_no"], a["product_name"]) for a in seed]
    assert len(keys) == len(set(keys))  # alert 64 has two products, so alert_no alone repeats


def test_known_alerts_present(session):
    by_no = {a.alert_no: a for a in session.scalars(select(Alert))}
    assert [b.batch_no for b in by_no["59"].batches] == ["380531"]
    assert [b.batch_no for b in by_no["53"].batches] == ["X3H421VA"]
