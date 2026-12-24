from fastapi import FastAPI, UploadFile, File, HTTPException, Query
from pydantic import BaseModel, Field
from fastapi.responses import StreamingResponse
from contextlib import asynccontextmanager
from io import StringIO
import csv

from app.database import init_db, get_connection
from app.config import MAX_UPLOAD_MB
from app.services.ingestion import read_upload, ingest_dataframe
from app.services.correlation import run_correlations, get_indicator_correlations, get_graph

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield

app = FastAPI(
    title="CyberPatrol AI — Integrated Digital Intelligence Platform",
    description="Local complaint intelligence, indicator correlation and passive domain metadata prototype.",
    version="1.0.0",
    lifespan=lifespan,
)

@app.get("/health")
def health():
    return {"status": "ok", "phase": "integrated-prototype", "mode": "local", "dashboard": "/"}

@app.post("/ingest/file")
async def ingest_file(file: UploadFile = File(...)):
    filename = file.filename or "upload"
    content = await file.read()
    if len(content) > MAX_UPLOAD_MB * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"File exceeds {MAX_UPLOAD_MB} MB limit.")
    try:
        df = read_upload(filename, content)
        return ingest_dataframe(df, filename)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Ingestion failed: {type(exc).__name__}")

@app.get("/complaints")
def list_complaints(limit: int = Query(100, ge=1, le=500)):
    with get_connection() as conn:
        rows = conn.execute(
            """SELECT c.complaint_id, c.reported_at, c.source, COUNT(ci.indicator_id) AS indicator_count
            FROM complaints c LEFT JOIN complaint_indicators ci ON c.id=ci.complaint_id
            GROUP BY c.id ORDER BY c.created_at DESC LIMIT ?""", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]

@app.get("/complaints/{complaint_id}")
def get_complaint(complaint_id: str):
    with get_connection() as conn:
        complaint = conn.execute(
            "SELECT * FROM complaints WHERE complaint_id=?", (complaint_id,)
        ).fetchone()
        if not complaint:
            raise HTTPException(status_code=404, detail="Complaint not found.")
        indicators = conn.execute(
            """SELECT i.indicator_type, i.raw_value, i.normalized_value,
            i.validation_status, i.extraction_method, ci.context_field
            FROM indicators i JOIN complaint_indicators ci ON i.id=ci.indicator_id
            WHERE ci.complaint_id=? ORDER BY i.indicator_type""", (complaint["id"],)
        ).fetchall()
    result = dict(complaint)
    result.pop("id", None)
    result["indicators"] = [dict(r) for r in indicators]
    return result

@app.get("/indicators")
def list_indicators(
    indicator_type: str | None = None,
    search: str | None = None,
    limit: int = Query(200, ge=1, le=1000),
):
    sql = """SELECT i.*, GROUP_CONCAT(DISTINCT c.complaint_id) AS complaint_ids
             FROM indicators i
             LEFT JOIN complaint_indicators ci ON ci.indicator_id=i.id
             LEFT JOIN complaints c ON c.id=ci.complaint_id"""
    clauses, params = [], []
    if indicator_type:
        clauses.append("i.indicator_type=?")
        params.append(indicator_type.lower())
    if search:
        clauses.append("i.normalized_value LIKE ?")
        params.append(f"%{search.lower()}%")
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " GROUP BY i.id ORDER BY i.created_at DESC LIMIT ?"
    params.append(limit)
    with get_connection() as conn:
        rows = conn.execute(sql, params).fetchall()
    return [
        {
            "id": r["id"], "indicator_type": r["indicator_type"],
            "raw_value": r["raw_value"], "normalized_value": r["normalized_value"],
            "validation_status": r["validation_status"],
            "extraction_method": r["extraction_method"],
            "complaints": (r["complaint_ids"] or "").split(",") if r["complaint_ids"] else [],
        } for r in rows
    ]

@app.get("/exports/indicators.csv")
def export_indicators():
    with get_connection() as conn:
        rows = conn.execute(
            """SELECT c.complaint_id, i.indicator_type, i.raw_value, i.normalized_value,
            i.validation_status, i.extraction_method, ci.context_field
            FROM indicators i
            JOIN complaint_indicators ci ON ci.indicator_id=i.id
            JOIN complaints c ON c.id=ci.complaint_id
            ORDER BY c.complaint_id, i.indicator_type"""
        ).fetchall()
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(["complaint_id", "indicator_type", "raw_value", "normalized_value",
                     "validation_status", "extraction_method", "context_field"])
    for row in rows:
        writer.writerow(list(row))
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]), media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=cyberpatrol_indicators.csv"}
    )


@app.post("/correlations/run")
def run_correlation_job(similarity_threshold: float = Query(0.84, ge=0.70, le=1.0)):
    return run_correlations(similarity_threshold)

@app.get("/indicators/{indicator_id}/correlations")
def indicator_correlations(indicator_id: int):
    result = get_indicator_correlations(indicator_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Indicator not found.")
    return {"indicator_id": indicator_id, "correlations": result}

@app.get("/intelligence/graph")
def intelligence_graph():
    return get_graph()

@app.get("/intelligence/statuses")
def intelligence_statuses():
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT i.id, i.indicator_type, i.normalized_value,
                   COUNT(DISTINCT ci.complaint_id) AS complaint_count,
                   GROUP_CONCAT(DISTINCT c.complaint_id) AS complaint_ids,
                   r.intelligence_status AS registry_status, r.source_name, r.reason
            FROM indicators i
            LEFT JOIN complaint_indicators ci ON ci.indicator_id=i.id
            LEFT JOIN complaints c ON c.id=ci.complaint_id
            LEFT JOIN intelligence_registry r ON r.indicator_type=i.indicator_type
                AND r.normalized_value=i.normalized_value
            GROUP BY i.id ORDER BY i.indicator_type, i.normalized_value
        """).fetchall()
    output = []
    for row in rows:
        status = row["registry_status"] or ("PREVIOUSLY_REPORTED" if row["complaint_count"] > 1 else "NEW")
        output.append({"indicator_id": row["id"], "indicator_type": row["indicator_type"],
                       "indicator": row["normalized_value"], "complaint_count": row["complaint_count"],
                       "complaints": (row["complaint_ids"] or "").split(",") if row["complaint_ids"] else [],
                       "intelligence_status": status,
                       "status_source": row["source_name"] or "LOCAL_COMPLAINT_DATABASE",
                       "reason": row["reason"] or ("Repeated in local complaints" if row["complaint_count"] > 1 else "No prior local match")})
    return output


class RegistryEntry(BaseModel):
    indicator_type: str = Field(min_length=2, max_length=40)
    normalized_value: str = Field(min_length=3, max_length=500)
    intelligence_status: str
    source_name: str = Field(min_length=2, max_length=120)
    reason: str | None = Field(default=None, max_length=1000)

@app.post("/intelligence/registry")
def add_intelligence_registry_entry(entry: RegistryEntry):
    allowed = {"BLACKLISTED", "UNDER_MONITORING", "PREVIOUSLY_ACTIONED", "WHITELISTED_BENIGN"}
    status = entry.intelligence_status.upper()
    if status not in allowed:
        raise HTTPException(status_code=400, detail=f"Status must be one of: {', '.join(sorted(allowed))}")
    with get_connection() as conn:
        conn.execute("""INSERT INTO intelligence_registry
            (indicator_type, normalized_value, intelligence_status, source_name, reason, last_verified_at)
            VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(indicator_type, normalized_value) DO UPDATE SET
            intelligence_status=excluded.intelligence_status, source_name=excluded.source_name,
            reason=excluded.reason, last_verified_at=CURRENT_TIMESTAMP""",
            (entry.indicator_type.lower(), entry.normalized_value.strip().lower(), status,
             entry.source_name.strip(), entry.reason))
    return {"status": "saved", "indicator_type": entry.indicator_type.lower(),
            "normalized_value": entry.normalized_value.strip().lower(),
            "intelligence_status": status, "source_name": entry.source_name}


class DomainInvestigationRequest(BaseModel):
    allow_public_lookups: bool = Field(
        default=False,
        description="Explicitly permit passive DNS and RDAP metadata requests. No active scanning is performed.",
    )


@app.post("/domain-intelligence/investigate/{indicator_id}")
def investigate_domain(indicator_id: int, request: DomainInvestigationRequest = DomainInvestigationRequest()):
    from app.services.domain_intelligence import build_domain_observation, save_observation
    with get_connection() as conn:
        indicator = conn.execute(
            "SELECT id, indicator_type, normalized_value FROM indicators WHERE id=?", (indicator_id,)
        ).fetchone()
    if not indicator:
        raise HTTPException(status_code=404, detail="Indicator not found.")
    if indicator["indicator_type"] not in {"domain", "url", "payment_link", "whatsapp_link", "facebook_url"}:
        raise HTTPException(status_code=400, detail="This indicator type cannot be investigated as a domain.")
    try:
        observation = build_domain_observation(indicator["normalized_value"], request.allow_public_lookups)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    observation_id = save_observation(indicator_id, observation)
    return {"observation_id": observation_id, **observation,
            "interpretation": "Metadata only. This result is an investigative lead, not a maliciousness verdict."}


@app.get("/domain-intelligence/indicators/{indicator_id}")
def domain_observation_history(indicator_id: int):
    from app.services.domain_intelligence import get_observations
    with get_connection() as conn:
        exists = conn.execute("SELECT 1 FROM indicators WHERE id=?", (indicator_id,)).fetchone()
    if not exists:
        raise HTTPException(status_code=404, detail="Indicator not found.")
    return {"indicator_id": indicator_id, "observations": get_observations(indicator_id)}


@app.get("/domain-intelligence/observations")
def recent_domain_observations(limit: int = Query(100, ge=1, le=500)):
    with get_connection() as conn:
        rows = conn.execute(
            """SELECT d.id, d.indicator_id, d.domain, d.observed_at, d.lookup_mode, d.assessment,
                      i.indicator_type
               FROM domain_observations d JOIN indicators i ON i.id=d.indicator_id
               ORDER BY d.id DESC LIMIT ?""", (limit,)
        ).fetchall()
    return [dict(row) for row in rows]


class WebsiteSnapshotRequest(BaseModel):
    submitted_url: str = Field(min_length=8, max_length=2048)
    html: str = Field(min_length=1, max_length=1_000_000)
    indicator_id: int | None = None


@app.post("/website-investigation/analyze-snapshot")
def analyze_website_snapshot(request: WebsiteSnapshotRequest):
    """Analyze an officer-provided HTML snapshot; never fetches or executes the URL."""
    import json
    from app.services.website_investigation import analyze_html_snapshot
    if request.indicator_id is not None:
        with get_connection() as conn:
            row = conn.execute("SELECT id, indicator_type, normalized_value FROM indicators WHERE id=?", (request.indicator_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Indicator not found.")
        if row["indicator_type"] not in {"url", "domain", "facebook_url", "payment_link", "whatsapp_link"}:
            raise HTTPException(status_code=400, detail="Indicator is not a supported website indicator.")
    try:
        result = analyze_html_snapshot(request.submitted_url, request.html)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO website_observations (indicator_id, submitted_url, page_title, result_json, assessment) VALUES (?, ?, ?, ?, ?)",
            (request.indicator_id, result["submitted_url"], result["page_title"], json.dumps(result), result["assessment"]),
        )
        observation_id = cur.lastrowid
    return {"observation_id": observation_id, **result}


@app.get("/website-investigation/observations")
def list_website_observations(limit: int = Query(100, ge=1, le=500)):
    import json
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, indicator_id, submitted_url, page_title, observed_at, assessment, result_json FROM website_observations ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [{"id": row["id"], "indicator_id": row["indicator_id"], "submitted_url": row["submitted_url"],
             "page_title": row["page_title"], "observed_at": row["observed_at"], "assessment": row["assessment"],
             "result": json.loads(row["result_json"])} for row in rows]


@app.get("/website-investigation/observations/{observation_id}")
def get_website_observation(observation_id: int):
    import json
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM website_observations WHERE id=?", (observation_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Website observation not found.")
    return {"id": row["id"], "indicator_id": row["indicator_id"], "submitted_url": row["submitted_url"],
            "page_title": row["page_title"], "observed_at": row["observed_at"], "assessment": row["assessment"],
            "result": json.loads(row["result_json"])}

# Integrated Phase 5–9 services: payment intelligence, risk, evidence, reports and review.
from pydantic import BaseModel, Field
from typing import Any

class EvidenceRequest(BaseModel):
    evidence_type: str = Field(min_length=2, max_length=80)
    subject_ref: str = Field(min_length=2, max_length=160)
    description: str = Field(min_length=3, max_length=1000)
    content: str = Field(min_length=1, max_length=1_000_000)
    metadata: dict[str, Any] = Field(default_factory=dict)
    collector: str = Field(default="DEMO_OFFICER", min_length=2, max_length=120)

class OfficerReviewRequest(BaseModel):
    review_type: str = Field(min_length=2, max_length=80)
    subject_ref: str = Field(min_length=2, max_length=160)
    decision: str
    officer_id: str = Field(min_length=2, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)

@app.post('/payment-intelligence/analyze')
def payment_analysis():
    from app.services.payment_intelligence import analyze_payments
    return analyze_payments()

@app.get('/payment-intelligence/indicators')
def payment_indicators():
    from app.services.payment_intelligence import list_payment_indicators
    return list_payment_indicators()

@app.get('/payment-intelligence/correlations')
def payment_correlations(limit: int = Query(200, ge=1, le=1000)):
    with get_connection() as conn:
        rows=conn.execute('''SELECT p.*,i.indicator_type,i.normalized_value FROM payment_correlations p
          JOIN indicators i ON i.id=p.indicator_id ORDER BY p.id DESC LIMIT ?''',(limit,)).fetchall()
    return [dict(r) for r in rows]

@app.post('/risk-assessment/run')
def risk_assessment_run():
    from app.services.risk import assess_all
    return assess_all()

@app.get('/risk-assessment')
def risk_assessments(limit: int = Query(100, ge=1, le=500)):
    import json
    with get_connection() as conn:
        rows=conn.execute('SELECT * FROM risk_assessments ORDER BY id DESC LIMIT ?',(limit,)).fetchall()
    return [{**dict(r),'factors':json.loads(r['factors_json'])} for r in rows]

@app.post('/evidence/register')
def register_evidence(request: EvidenceRequest):
    from app.services.evidence import add_evidence
    return add_evidence(request.evidence_type,request.subject_ref,request.description,request.content,request.metadata,request.collector)

@app.get('/evidence')
def list_evidence(subject_ref: str | None = None, limit: int = Query(100, ge=1, le=500)):
    import json
    with get_connection() as conn:
        if subject_ref:
            rows=conn.execute('SELECT * FROM evidence_records WHERE subject_ref=? ORDER BY id DESC LIMIT ?',(subject_ref,limit)).fetchall()
        else:
            rows=conn.execute('SELECT * FROM evidence_records ORDER BY id DESC LIMIT ?',(limit,)).fetchall()
    return [{**dict(r),'metadata':json.loads(r['metadata_json'])} for r in rows]

@app.post('/officer-reviews')
def create_officer_review(request: OfficerReviewRequest):
    decision=request.decision.upper()
    if decision not in {'APPROVED','REJECTED','NEEDS_MORE_INFO'}:
        raise HTTPException(status_code=400,detail='Invalid review decision.')
    with get_connection() as conn:
        cur=conn.execute('INSERT INTO officer_reviews(review_type,subject_ref,decision,officer_id,notes) VALUES(?,?,?,?,?)',
          (request.review_type,request.subject_ref,decision,request.officer_id,request.notes))
        rid=cur.lastrowid
        conn.execute('INSERT INTO audit_events(actor,action,subject_ref,details_json) VALUES(?,?,?,?)',
          (request.officer_id,'OFFICER_REVIEW_RECORDED',request.subject_ref,__import__('json').dumps({'review_id':rid,'decision':decision})))
    return {'review_id':rid,'decision':decision,'recorded':True,'note':'Review is recorded; no external enforcement or takedown action is performed.'}

@app.get('/officer-reviews')
def list_officer_reviews(limit: int = Query(100, ge=1, le=500)):
    with get_connection() as conn:
        rows=conn.execute('SELECT * FROM officer_reviews ORDER BY id DESC LIMIT ?',(limit,)).fetchall()
    return [dict(r) for r in rows]

@app.post('/reports/generate')
def generate_intelligence_report(generated_by: str = Query('DEMO_ANALYST', min_length=2, max_length=120)):
    import json
    from app.services.risk import assess_all
    from app.services.payment_intelligence import analyze_payments
    risk=assess_all(); payments=analyze_payments()
    with get_connection() as conn:
        complaint_count=conn.execute('SELECT COUNT(*) n FROM complaints').fetchone()['n']
        indicator_count=conn.execute('SELECT COUNT(*) n FROM indicators').fetchone()['n']
        correlation_count=conn.execute('SELECT COUNT(*) n FROM correlation_findings').fetchone()['n']
        domain_count=conn.execute('SELECT COUNT(*) n FROM domain_observations').fetchone()['n']
        website_count=conn.execute('SELECT COUNT(*) n FROM website_observations').fetchone()['n']
        report={'summary':{'complaints':complaint_count,'indicators':indicator_count,'correlation_findings':correlation_count,
          'domain_observations':domain_count,'website_observations':website_count,'payment_correlations':payments['correlations_found']},
          'risk_assessments':risk['assessments'],'payment_findings':payments['findings'],
          'limitations':['Synthetic/demo or specifically authorized data only.','Indicators and scores are investigative leads, not proof.',
          'No automated blocking, takedown, notice dispatch, account access or enforcement.','Officer verification is required.']}
        cur=conn.execute('INSERT INTO intelligence_reports(report_type,title,report_json,generated_by) VALUES(?,?,?,?)',
          ('CASEWORK_SUMMARY','CyberPatrol AI Intelligence Summary',json.dumps(report),generated_by))
        report_id=cur.lastrowid
        conn.execute('INSERT INTO audit_events(actor,action,subject_ref,details_json) VALUES(?,?,?,?)',
          (generated_by,'REPORT_GENERATED',str(report_id),json.dumps({'report_id':report_id})))
    return {'report_id':report_id,'title':'CyberPatrol AI Intelligence Summary','report':report}

@app.get('/reports')
def list_reports(limit: int = Query(50, ge=1, le=200)):
    import json
    with get_connection() as conn:
        rows=conn.execute('SELECT id,report_type,title,generated_at,generated_by,report_json FROM intelligence_reports ORDER BY id DESC LIMIT ?',(limit,)).fetchall()
    return [{**{k:r[k] for k in ('id','report_type','title','generated_at','generated_by')},'report':json.loads(r['report_json'])} for r in rows]

@app.get('/audit-log')
def audit_log(limit: int = Query(200, ge=1, le=1000)):
    import json
    with get_connection() as conn:
        rows=conn.execute('SELECT * FROM audit_events ORDER BY id DESC LIMIT ?',(limit,)).fetchall()
    return [{**dict(r),'details':json.loads(r['details_json'])} for r in rows]

@app.post('/agents/run-all')
def run_all_agents():
    """Run the deterministic local pipeline; no external enforcement actions."""
    from app.services.correlation import run_correlations
    from app.services.payment_intelligence import analyze_payments
    from app.services.risk import assess_all
    correlations=run_correlations()
    payments=analyze_payments()
    risk=assess_all()
    with get_connection() as conn:
        conn.execute('INSERT INTO audit_events(actor,action,subject_ref,details_json) VALUES(?,?,?,?)',
          ('SYSTEM_ORCHESTRATOR','AGENT_PIPELINE_COMPLETED',None,__import__('json').dumps({'agents':['complaint_intelligence','indicator_extraction','correlation','payment_intelligence','risk_assessment']})))
    return {'pipeline':'COMPLETED','agents':[{'name':'Complaint Intelligence Agent','status':'READY','detail':'Complaint records available from ingestion.'},
      {'name':'Indicator Extraction Agent','status':'READY','detail':'Deterministic extraction runs during ingestion.'},
      {'name':'Intelligence Correlation Agent','status':'COMPLETED','result':correlations},
      {'name':'Domain Intelligence Agent','status':'ON_DEMAND','detail':'Run per indicator; public lookups disabled by default.'},
      {'name':'Website Investigation Agent','status':'ON_DEMAND','detail':'Analyzes supplied HTML snapshots only.'},
      {'name':'Payment Intelligence Agent','status':'COMPLETED','result':payments},
      {'name':'Risk Assessment Agent','status':'COMPLETED','result':risk},
      {'name':'Evidence Agent','status':'AVAILABLE','detail':'Evidence must be explicitly registered with provenance.'},
      {'name':'Reporting Agent','status':'AVAILABLE','detail':'Use POST /reports/generate.'}],
      'human_approval_required':True,'external_actions_performed':False}

# Officer console static assets and casework notes.
from pathlib import Path as _Path
from fastapi.staticfiles import StaticFiles

with get_connection() as _conn:
    _conn.execute("""CREATE TABLE IF NOT EXISTS case_notes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        complaint_id TEXT NOT NULL,
        author TEXT NOT NULL,
        note TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""")

class CaseNoteRequest(BaseModel):
    complaint_id: str = Field(min_length=2, max_length=120)
    author: str = Field(min_length=2, max_length=120)
    note: str = Field(min_length=2, max_length=4000)

@app.get('/dashboard/summary')
def dashboard_summary():
    with get_connection() as conn:
        counts = {}
        for table, key in [('complaints','complaints'),('indicators','indicators'),('correlation_findings','correlations'),('evidence_records','evidence'),('officer_reviews','reviews')]:
            counts[key] = conn.execute(f'SELECT COUNT(*) n FROM {table}').fetchone()['n']
    return counts

@app.post('/case-notes')
def add_case_note(request: CaseNoteRequest):
    with get_connection() as conn:
        exists = conn.execute('SELECT 1 FROM complaints WHERE complaint_id=?', (request.complaint_id,)).fetchone()
        if not exists:
            raise HTTPException(status_code=404, detail='Complaint not found.')
        cur = conn.execute('INSERT INTO case_notes(complaint_id,author,note) VALUES(?,?,?)',
                           (request.complaint_id, request.author, request.note))
        note_id = cur.lastrowid
        conn.execute('INSERT INTO audit_events(actor,action,subject_ref,details_json) VALUES(?,?,?,?)',
                     (request.author, 'CASE_NOTE_ADDED', request.complaint_id, __import__('json').dumps({'note_id': note_id})))
    return {'note_id': note_id, 'saved': True}

@app.get('/case-notes/{complaint_id}')
def list_case_notes(complaint_id: str):
    with get_connection() as conn:
        rows = conn.execute('SELECT * FROM case_notes WHERE complaint_id=? ORDER BY id DESC', (complaint_id,)).fetchall()
    return [dict(r) for r in rows]

_WEB_DIR = _Path(__file__).resolve().parent.parent / 'web'
app.mount('/static', StaticFiles(directory=str(_WEB_DIR)), name='static')

@app.get('/', include_in_schema=False)
def officer_console():
    from fastapi.responses import FileResponse
    return FileResponse(str(_WEB_DIR / 'index.html'))
