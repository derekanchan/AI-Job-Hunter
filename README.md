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

## 4. Development & Testing

### Running Tests
The test suite consists of 516 passing regression tests across domain models, scoring engines, persistence layers, and connectors:
```bash
pytest app/tests
```

### Historical Deduplication CLI Tool
To inspect duplicate states in dry-run mode:
```bash
python scripts/deduplicate_raw_documents.py --dry-run
```

---

## 5. Technology Stack

- **Backend**: Python 3.13, FastAPI, Uvicorn, Pydantic v2
- **Database**: Supabase PostgreSQL, PostgREST
- **Frontend**: Vanilla HTML5, Modern CSS, JavaScript (mounted statically)
- **Automation**: Windows Task Scheduler, ATS Connectors (Greenhouse, Lever, Ashby)
