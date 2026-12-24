# CyberPatrol AI — Integrated Agentic Cyber Patrolling & Digital Intelligence Platform

A single local-first Python prototype that consolidates the complaint, indicator, correlation, domain, website-snapshot, payment, risk, evidence, audit, reporting and human-review workflows into one FastAPI application.

> **Important:** This is a hackathon/demo prototype, not a production police system. Use synthetic data or data specifically authorized for this environment. Findings and scores are investigative leads, not proof, attribution, or legal conclusions. No automatic blocking, takedown, notice dispatch, account access, payment, or enforcement is performed. Officer verification is required.

## Implemented modules

1. **Complaint Intelligence & Ingestion** — CSV/XLSX upload, complaint storage and provenance.
2. **Indicator Extraction** — deterministic extraction and normalization of URLs, domains, emails, phone numbers, UPI IDs, payment links and supported social/WhatsApp identifiers.
3. **Intelligence Correlation** — repeated indicators, candidate look-alike domains and TLD variations; similarity is not proof of common ownership.
4. **Domain Intelligence** — local-only by default; optional passive DNS/RDAP metadata on explicit request. No port scanning or exploitation.
5. **Website Investigation** — analyzes officer-supplied HTML snapshots only. Does not fetch URLs or execute page JavaScript.
6. **Payment Intelligence** — local correlation of UPI/payment-related identifiers. No bank/payment provider integrations, account ownership checks or transactions.
7. **Risk Assessment** — explainable deterministic heuristic. It is not calibrated, not a probability, and must not be used as an automated decision.
8. **Evidence Register** — SHA-256 integrity digest, metadata, collector and timestamp. A hash alone does not establish authenticity or chain of custody.
9. **Officer Review & Audit** — records officer decisions and system events; does not trigger external actions.
10. **Intelligence Reporting & Orchestration** — consolidated report and `/agents/run-all` deterministic pipeline.

## Requirements

- Python 3.11+
- 8 GB RAM is sufficient for the deterministic local workflow.
- SQLite is used by default. Ollama is optional and not required for the core workflow.

## Windows PowerShell setup

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
python generate_synthetic_data.py
uvicorn app.main:app --reload
```

Open `http://127.0.0.1:8000/docs` for interactive API documentation. Health check: `http://127.0.0.1:8000/health`.

## Suggested demo sequence

1. `POST /ingest/file` — upload `data/synthetic_ncrp_complaints.csv`.
2. `POST /agents/run-all` — run local correlation, payment analysis and risk prioritization.
3. `POST /domain-intelligence/investigate/{indicator_id}` — local-only domain observation by default. Public lookups require explicit `{"allow_public_lookups": true}` and may disclose the queried domain to DNS/RDAP infrastructure.
4. `POST /website-investigation/analyze-snapshot` — submit an HTML snapshot supplied by an authorized analyst; the app never fetches the URL.
5. `POST /evidence/register` — register evidence bytes/text and provenance metadata.
6. `POST /officer-reviews` — record an officer review decision.
7. `POST /reports/generate` — create a consolidated intelligence summary.

## API groups

- Core: `/health`, `/ingest/file`, `/complaints`, `/indicators`, `/exports/indicators.csv`
- Correlation: `/correlations/run`, `/indicators/{id}/correlations`, `/intelligence/graph`, `/intelligence/statuses`, `/intelligence/registry`
- Domain: `/domain-intelligence/investigate/{id}`, `/domain-intelligence/indicators/{id}`, `/domain-intelligence/observations`
- Website snapshot: `/website-investigation/analyze-snapshot`, `/website-investigation/observations`
- Payment: `/payment-intelligence/analyze`, `/payment-intelligence/indicators`, `/payment-intelligence/correlations`
- Risk: `/risk-assessment/run`, `/risk-assessment`
- Evidence: `/evidence/register`, `/evidence`
- Human review: `/officer-reviews`
- Reports/audit: `/reports/generate`, `/reports`, `/audit-log`
- Orchestration: `/agents/run-all`

## Risk methodology

The current demo score is a simple additive heuristic: payment-related indicator present (+15) and an indicator repeated across complaints (+20 per applicable indicator), capped at 100. Bands are LOW (0–29), MEDIUM (30–59), HIGH (60–100). This is a transparent demonstration rule only; it is not statistically calibrated, does not estimate probability, and requires validation with approved representative data before any operational use.

## Security and deployment limitations

- No authentication/RBAC, encryption-at-rest, secrets management, secure multi-user tenancy, immutable audit storage, retention policy, or production chain-of-custody implementation is included.
- Do not upload real complainant data to an unapproved system.
- Restrict API binding to localhost for the demo. Do not expose it to a public network.
- Public DNS/RDAP lookups are disabled by default; they can disclose queried domains.
- Website analysis is snapshot-only and does not browse suspicious sites.
- Draft legal notices, automated takedowns and enforcement workflows are intentionally not implemented.
- Replace SQLite and add reviewed security controls before any authorized pilot.

## Tests

```powershell
pytest -q
```

The test suite exercises deterministic local functions. It does not certify operational readiness or live external lookups.

## Officer console (integrated prototype)

The project now includes a browser-based local officer console at `http://127.0.0.1:8000/`.
It provides complaint and indicator tables, CSV/XLSX upload, deterministic agent pipeline execution,
officer review submission, and recent audit events. API documentation remains available at `/docs`.

### Run with Docker

```bash
docker compose up --build
```

### Run locally

```bash
py -3.11 -m venv .venv
.venv\\Scripts\\activate
pip install -r requirements.txt
python generate_synthetic_data.py
uvicorn app.main:app --reload
```

On Linux/macOS, activate with `source .venv/bin/activate`.

### New casework endpoints

- `GET /dashboard/summary` — high-level record counts.
- `POST /case-notes` — add an officer note to an existing complaint.
- `GET /case-notes/{complaint_id}` — list notes for a complaint.

### Deployment and security boundary

This remains a local demonstration prototype. The console is not an authenticated production officer portal. Before real complaint data or operational use, implement and independently test identity-provider integration, MFA, role/attribute-based authorization on every API route, encrypted database and backups, secrets management, network segmentation, tamper-evident evidence storage, retention controls, monitoring, and a formal security assessment. Do not expose this prototype directly to the public internet. Use synthetic data for demonstrations. No automated blocking, takedown, payment activity, or enforcement action is performed.
