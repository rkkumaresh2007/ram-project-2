import os
from pathlib import Path
import pytest
from app.database import init_db, get_connection
from app.services.correlation import run_correlations

@pytest.fixture
def isolated_db(tmp_path, monkeypatch):
    db_path = tmp_path / "phase2_test.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    # config is imported by database at collection time; patch module value directly.
    import app.config as config
    monkeypatch.setattr(config, "DATABASE_PATH", str(db_path))
    import app.database as database
    monkeypatch.setattr(database, "DATABASE_PATH", str(db_path))
    init_db()
    yield


def add_indicator(conn, complaint_id, kind, value):
    conn.execute("INSERT INTO complaints (complaint_id, crime_additional_information) VALUES (?, ?)", (complaint_id, "synthetic narrative"))
    cid = conn.execute("SELECT id FROM complaints WHERE complaint_id=?", (complaint_id,)).fetchone()[0]
    conn.execute("INSERT OR IGNORE INTO indicators (indicator_type, raw_value, normalized_value) VALUES (?, ?, ?)", (kind, value, value))
    iid = conn.execute("SELECT id FROM indicators WHERE indicator_type=? AND normalized_value=?", (kind, value)).fetchone()[0]
    conn.execute("INSERT OR IGNORE INTO complaint_indicators (complaint_id, indicator_id, context_field, evidence_snippet) VALUES (?, ?, ?, ?)", (cid, iid, "crime_additional_information", "synthetic narrative"))


def test_repeated_indicator_and_lookalike_detection(isolated_db):
    with get_connection() as conn:
        add_indicator(conn, "SYN-1", "domain", "secure-example-bank.test")
        add_indicator(conn, "SYN-2", "domain", "secure-example-bank.test")
        add_indicator(conn, "SYN-3", "domain", "secure-examp1e-bank.test")
        add_indicator(conn, "SYN-4", "domain", "secure-example-bank.example")
    result = run_correlations(0.84)
    relations = {f["relation_type"] for f in result["findings"]}
    assert "REPEATED_ACROSS_COMPLAINTS" in relations
    assert "LOOKALIKE_DOMAIN_CANDIDATE" in relations
    assert "TLD_VARIATION" in relations
