import sqlite3
from pathlib import Path
from app.config import DATABASE_PATH

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS complaints (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    complaint_id TEXT NOT NULL UNIQUE,
    reported_at TEXT,
    crime_additional_information TEXT NOT NULL,
    suspect_details TEXT,
    source TEXT DEFAULT 'UNKNOWN',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS indicators (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    indicator_type TEXT NOT NULL,
    raw_value TEXT NOT NULL,
    normalized_value TEXT NOT NULL,
    validation_status TEXT NOT NULL DEFAULT 'VALIDATED',
    extraction_method TEXT NOT NULL DEFAULT 'REGEX',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(indicator_type, normalized_value)
);

CREATE TABLE IF NOT EXISTS complaint_indicators (
    complaint_id INTEGER NOT NULL REFERENCES complaints(id) ON DELETE CASCADE,
    indicator_id INTEGER NOT NULL REFERENCES indicators(id) ON DELETE CASCADE,
    context_field TEXT NOT NULL,
    evidence_snippet TEXT,
    PRIMARY KEY (complaint_id, indicator_id, context_field, evidence_snippet)
);

CREATE TABLE IF NOT EXISTS extraction_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    filename TEXT NOT NULL,
    records_seen INTEGER NOT NULL,
    records_processed INTEGER NOT NULL,
    indicators_found INTEGER NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_indicators_type ON indicators(indicator_type);
CREATE INDEX IF NOT EXISTS idx_indicators_normalized ON indicators(normalized_value);
CREATE INDEX IF NOT EXISTS idx_complaint_indicators_indicator ON complaint_indicators(indicator_id);

CREATE TABLE IF NOT EXISTS intelligence_registry (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    indicator_type TEXT NOT NULL,
    normalized_value TEXT NOT NULL,
    intelligence_status TEXT NOT NULL CHECK (intelligence_status IN
        ('BLACKLISTED','UNDER_MONITORING','PREVIOUSLY_ACTIONED','WHITELISTED_BENIGN')),
    source_name TEXT NOT NULL,
    reason TEXT,
    last_verified_at TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(indicator_type, normalized_value)
);

CREATE TABLE IF NOT EXISTS correlation_findings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_indicator_id INTEGER NOT NULL REFERENCES indicators(id) ON DELETE CASCADE,
    related_indicator_id INTEGER NOT NULL REFERENCES indicators(id) ON DELETE CASCADE,
    relation_type TEXT NOT NULL,
    similarity_score REAL,
    explanation TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(source_indicator_id, related_indicator_id, relation_type)
);

CREATE INDEX IF NOT EXISTS idx_registry_indicator ON intelligence_registry(indicator_type, normalized_value);
CREATE INDEX IF NOT EXISTS idx_findings_source ON correlation_findings(source_indicator_id);

CREATE TABLE IF NOT EXISTS domain_observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    indicator_id INTEGER NOT NULL REFERENCES indicators(id) ON DELETE CASCADE,
    domain TEXT NOT NULL,
    observed_at TEXT NOT NULL,
    lookup_mode TEXT NOT NULL CHECK (lookup_mode IN ('LOCAL_ONLY','PASSIVE_PUBLIC_METADATA')),
    dns_json TEXT NOT NULL,
    rdap_json TEXT NOT NULL,
    assessment TEXT NOT NULL DEFAULT 'UNASSESSED' CHECK (assessment IN ('UNASSESSED','REVIEW_REQUIRED','CLEARED_BY_ANALYST'))
);
CREATE INDEX IF NOT EXISTS idx_domain_observations_indicator ON domain_observations(indicator_id, observed_at);

CREATE TABLE IF NOT EXISTS website_observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    indicator_id INTEGER REFERENCES indicators(id) ON DELETE SET NULL,
    submitted_url TEXT NOT NULL,
    page_title TEXT,
    result_json TEXT NOT NULL,
    observed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    assessment TEXT NOT NULL CHECK (assessment IN ('UNASSESSED','REVIEW_REQUIRED','CLEARED_BY_ANALYST'))
);
CREATE INDEX IF NOT EXISTS idx_website_observations_url ON website_observations(submitted_url);
"""

def get_connection():
    Path(DATABASE_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

EXTRA_SCHEMA = """
CREATE TABLE IF NOT EXISTS payment_correlations (
 id INTEGER PRIMARY KEY AUTOINCREMENT, indicator_id INTEGER NOT NULL REFERENCES indicators(id) ON DELETE CASCADE,
 relation_type TEXT NOT NULL, complaint_count INTEGER NOT NULL, explanation TEXT NOT NULL,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(indicator_id, relation_type));
CREATE TABLE IF NOT EXISTS risk_assessments (
 id INTEGER PRIMARY KEY AUTOINCREMENT, subject_type TEXT NOT NULL, subject_id TEXT NOT NULL,
 score INTEGER NOT NULL CHECK(score BETWEEN 0 AND 100), band TEXT NOT NULL,
 factors_json TEXT NOT NULL, methodology TEXT NOT NULL, assessed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS evidence_records (
 id INTEGER PRIMARY KEY AUTOINCREMENT, evidence_type TEXT NOT NULL, subject_ref TEXT NOT NULL,
 description TEXT NOT NULL, content_sha256 TEXT NOT NULL, metadata_json TEXT NOT NULL,
 collected_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, collected_by TEXT NOT NULL DEFAULT 'SYSTEM_DEMO');
CREATE TABLE IF NOT EXISTS officer_reviews (
 id INTEGER PRIMARY KEY AUTOINCREMENT, review_type TEXT NOT NULL, subject_ref TEXT NOT NULL,
 decision TEXT NOT NULL CHECK(decision IN ('APPROVED','REJECTED','NEEDS_MORE_INFO')),
 officer_id TEXT NOT NULL, notes TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS audit_events (
 id INTEGER PRIMARY KEY AUTOINCREMENT, actor TEXT NOT NULL, action TEXT NOT NULL,
 subject_ref TEXT, details_json TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS intelligence_reports (
 id INTEGER PRIMARY KEY AUTOINCREMENT, report_type TEXT NOT NULL, title TEXT NOT NULL,
 report_json TEXT NOT NULL, generated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, generated_by TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_payment_corr_indicator ON payment_correlations(indicator_id);
CREATE INDEX IF NOT EXISTS idx_risk_subject ON risk_assessments(subject_type, subject_id);
CREATE INDEX IF NOT EXISTS idx_evidence_subject ON evidence_records(subject_ref);
"""

def init_db():
    with get_connection() as conn:
        conn.executescript(SCHEMA)
        conn.executescript(EXTRA_SCHEMA)
