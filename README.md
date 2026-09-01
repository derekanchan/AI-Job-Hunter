# AI Job Hunter

AI-powered job discovery, employer research, ATS deduplication, and intelligent application matching workflow system.

---

## 1. System Architecture

The application is structured into two cleanly decoupled operational tiers backed by Supabase PostgreSQL:

```
+---------------------------------------------------------------------------------------------------+
|                                     AI JOB HUNTER ARCHITECTURE                                    |
+---------------------------------------------------------------------------------------------------+

  [ Tier 1: Interactive Web Application ]              [ Tier 2: Autonomous Ingestion Daemon ]
    - Entry Point: app/main.py                           - Entry Point: app/worker.py
    - Command: uvicorn app.main:app --port 8000          - Invoker: Windows Task Scheduler
    - Mounts: frontend/ (Static Web UI)                  - Task: \AI-Job-Hunter-Production-Worker
    - Serves: REST APIs, Scoring & Review Dashboard      - Triggers: System Boot + User Logon
    - Port: 8000                                         - Loop: Continuous hourly ATS sweeps
                     │                                                   │
                     └─────────────────────────┬─────────────────────────┘
                                               ▼
                                  [ Tier 3: Supabase Database ]
                                    - raw_documents (31 canonical records)
                                      └─ uq_raw_documents_source_url [UNIQUE]
                                    - evidence (43 canonical facts)
                                    - opportunities (22 canonical postings)
```

---

## 2. Operational Runtime & Startup Guide

### A. Interactive Web Tier (Dashboard & Review UI)
To launch the interactive dashboard and review interface:
```bash
# Start FastAPI web server on port 8000
uvicorn app.main:app --port 8000
```
- **Web UI**: Open `http://localhost:8000` in your browser to view the **Live Rolling Top-25 Queue** with dynamic `#1..#25` rank badges, priority scoring, and capacity tracking.
- **Live Queue API**: `GET /api/v1/queue` returns the current deterministic top-25 opportunities list.
- **API Documentation**: Open `http://localhost:8000/docs` (Swagger UI).
- **Environment**: Interactive development and operator control from Windows Terminal.

### B. Autonomous Production Worker (Background ATS Ingestion)
- **Startup Mechanism**: Managed automatically via **Windows Task Scheduler** (`\AI-Job-Hunter-Production-Worker`).
- **Triggers**: Configured with `MSFT_TaskBootTrigger` and `MSFT_TaskLogonTrigger` to start upon laptop boot and user sign-in.
- **Manual Launch (Alternative / Ad-hoc)**:
  ```bash
  python app/worker.py
  ```
- **Operator Note**: Windows Terminal is used for manual operations, web UI serving, and monitoring. The background worker operates independently through Task Scheduler.

---

## 3. Database Integrity & Deduplication Hardening

### Physical Uniqueness Constraint
The database enforces strict deduplication at the hardware level via Supabase PostgreSQL:
```sql
ALTER TABLE raw_documents
ADD CONSTRAINT uq_raw_documents_source_url
UNIQUE (source, source_url);
```

### Application Error Resilience
- `RawDocumentRepository.save()` intercepts PostgreSQL unique violation error code `23505` and maps it to `DuplicateDocumentError`.
- `DocumentPersistenceService` catches `DuplicateDocumentError` and flags the run with `is_duplicate=True`, safely skipping redundant evidence extraction and downstream opportunity creation.

### Canonical Production Baseline (Verified Post-Phase 4O)
- **`raw_documents`**: 31 canonical job documents
- **`evidence`**: 43 canonical extracted facts
- **`opportunities`**: 22 canonical ranked opportunities
- **Duplicate Groups**: 0 (100% deduplicated)
- **Orphan Records**: 0

---

---

## 4. Phase 5A: LLM-Assisted Resume Tailoring & Application Dispatch

### Overview
Phase 5A introduces evidence-grounded resume tailoring and cover letter drafting linking candidate capability profiles with verified job evidence facts:

```
Top-25 Queue ??> Operator Review (Accept) ??> Tailor with AI ??> Human Review / Edit ??> Confirm & Submit ??> Outcome Audit
```

### Core Invariants & Safety Contracts
1. **Capability Bound**: Generated candidate claims must strictly belong to verified candidate capabilities (`PRIMARY_CAPABILITIES`, `SECONDARY_CAPABILITIES`, `TECHNICAL_SUPPORT_CAPABILITIES`).
2. **Evidence Bound**: All requirement alignments cite extracted job `Evidence` facts directly from source postings.
3. **Anti-Fabrication Guard**: Rejects hallucinated credentials, unsupported metrics, or non-existent tools.
4. **Deterministic Fallback**: Guaranteed rule-based template generation under AI provider timeouts or malformed outputs.
5. **Human-in-the-Loop**: Tailoring produces editable draft notes; application submission requires an explicit operator click. Zero automatic submissions.

### Key Tailoring API Endpoints
- `POST /opportunities/{id}/tailor`: Synthesizes evidence-grounded resume bullets, 4-part cover letter, confidence score, and provenance citations. Pure read/synthesis operation with zero database mutations.
- `POST /opportunities/{id}/submissions`: Records explicit operator-approved application submission (`REVIEWED -> APPLIED`) and logs immutable `OutcomeEvent`.

---

---

## 5. Phase 5B: Pipeline Conversion Analytics & Visual Funnel Telemetry

### Overview
Phase 5B adds empirical conversion analytics, score band effectiveness tracking, and visual funnel telemetry across the entire job hunting lifecycle:

```
Ingested (31) ??> Scored & Ranked ??> Reviewed ??> Applied ??> Response ??> Interview ??> Offer ??> Won
```

### Core Invariants & Safety Contracts
1. **Descriptive & Empirical**: Operates strictly on historical outcome milestones (`opportunity_outcomes`, `opportunity_outcome_events`) without speculative forecasting or ML guessing.
2. **Zero Database Mutation**: Pure `SELECT`-only aggregation (`GET /api/v1/analytics/overview`) with 0 writes to Supabase.
3. **Empty-State Resilient**: Safely handles 0-telemetry cold start with truthful null/zero rates without division-by-zero errors.
4. **Lightweight Visualization**: Accessible HTML/CSS/SVG charts and conversion bars with zero heavy frontend framework dependencies.

### Key Analytics API Endpoints
- `GET /api/v1/analytics/overview`: Aggregated conversion funnel rates, score band breakdown, source performance, and empirical signals.

---

## 6. Development & Testing

### Running Tests
The test suite consists of 537 passing regression tests across domain models, scoring engines, persistence layers, and connectors:
```bash
pytest app/tests
```

### Historical Deduplication CLI Tool
To inspect duplicate states in dry-run mode:
```bash
python scripts/deduplicate_raw_documents.py --dry-run
```

---

## 7. Technology Stack

- **Backend**: Python 3.13, FastAPI, Uvicorn, Pydantic v2
- **Database**: Supabase PostgreSQL, PostgREST
- **Frontend**: Vanilla HTML5, Modern CSS, JavaScript (mounted statically)
- **Automation**: Windows Task Scheduler, ATS Connectors (Greenhouse, Lever, Ashby)
