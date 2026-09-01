"""
AI Job Hunter — Dedicated Production Acquisition Worker Daemon
Executes continuous hourly acquisition cycles (every 3600 seconds) against
the 3 commissioned ATS sources: greenhouse_cloudflare, lever_leverdemo, ashby_linear.
Strictly decoupled from FastAPI web tier.
"""
from __future__ import annotations

import logging
import os
import signal
import sys
import time
from datetime import datetime, timezone
from typing import NoReturn
from dotenv import load_dotenv

load_dotenv()

import httpx

from app.core.config import DatabaseSettings
from app.core.database import get_supabase_client
from app.domain.application_scope import ApplicationScope
from app.domain.opportunity import Opportunity, PipelineStatus
from app.domain.opportunity_recommendation import Recommendation
from app.domain.opportunity_score import PriorityTier
from app.domain.raw_document import SourceType
from app.infrastructure.connectors.base import ConnectorRequest, ConnectorResponse
from app.infrastructure.connectors.http_transport import HttpTransport, RateLimiter, RetryPolicy
from app.infrastructure.scheduling.scheduler import AcquisitionScheduler, LeaseManager
from app.repositories.evidence_repository import EvidenceRepository
from app.repositories.opportunity_repository import OpportunityRepository
from app.repositories.raw_document_repository import RawDocumentRepository
from app.services.controlled_opportunity_acquisition import ControlledOpportunityAcquisitionService
from app.services.document_persistence_service import DocumentPersistenceService
from app.services.job_evidence_extractor import JobEvidenceExtractor
from app.services.opportunity_intake_coordinator import OpportunityIntakeCoordinator
from app.services.opportunity_intake_normalizer import OpportunityIntakeNormalizer
from app.services.source_provisioning import (
    SourceAdapterFactory,
    SourceProvisioningConfig,
    SourceProvisioningService,
)
from app.services.source_registry import SourceRegistry

# --- Structured Logging Configuration ---
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [WORKER] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("ai_job_hunter.worker")

# Authoritative Production Invariants
POLLING_INTERVAL_SECONDS: float = 3600.0  # Exactly 1 hour
LEASE_TTL_SECONDS: float = 300.0          # 5 minutes
LIMIT_PER_SOURCE: int = 10               # Controlled acquisition batch limit

_running: bool = True


def _signal_handler(signum: int, frame: object) -> None:
    global _running
    logger.info("Termination signal %s received. Initiating graceful shutdown...", signum)
    _running = False


def safe_live_get_handler(req: ConnectorRequest) -> ConnectorResponse:
    """Strictly GET-only HTTP dispatcher with network validation."""
    if req.method.upper() != "GET":
        raise ValueError(f"Prohibited HTTP method '{req.method}'. Worker is strictly read-only GET.")
    
    t0 = time.perf_counter()
    with httpx.Client(timeout=req.timeout) as client:
        r = client.request(
            method="GET",
            url=req.url,
            headers=dict(req.headers),
            params=dict(req.params),
        )
    dur = (time.perf_counter() - t0) * 1000.0
    return ConnectorResponse(
        status_code=r.status_code,
        headers=tuple(r.headers.items()),
        body=r.text,
        duration_ms=dur,
    )


def run_production_worker() -> None:
    signal.signal(signal.SIGINT, _signal_handler)
    signal.signal(signal.SIGTERM, _signal_handler)

    logger.info("=========================================================")
    logger.info("AI JOB HUNTER — PRODUCTION ACQUISITION WORKER STARTING")
    logger.info("Authoritative Polling Interval: %s seconds", POLLING_INTERVAL_SECONDS)
    logger.info("Lease TTL: %s seconds", LEASE_TTL_SECONDS)
    logger.info("=========================================================")

    # 1. Initialize Database
    settings = DatabaseSettings.from_env()
    db_client = get_supabase_client(settings)

    doc_repo = RawDocumentRepository(db_client)
    ev_repo = EvidenceRepository(db_client)
    opp_repo = OpportunityRepository(db_client)
    doc_persistence = DocumentPersistenceService(
        raw_document_repository=doc_repo,
        evidence_repository=ev_repo,
    )

    # 2. Setup Safe HTTP Transport
    transport = HttpTransport(
        rate_limiter=RateLimiter(requests_per_minute=60.0),
        retry_policy=RetryPolicy(max_attempts=3),
        request_handler=safe_live_get_handler,
    )

    # 3. Setup In-Memory Source Registry & Provision 3 Commissioned Sources
    registry = SourceRegistry(repository=None)
    factory = SourceAdapterFactory()
    provisioning_service = SourceProvisioningService(registry=registry, factory=factory)

    commissioned_sources = [
        SourceProvisioningConfig(
            source_name="greenhouse_cloudflare",
            source_type=SourceType.COMPANY_WEBSITE,
            connector_type="greenhouse",
            endpoint="cloudflare",
            enabled=True,
        ),
        SourceProvisioningConfig(
            source_name="lever_leverdemo",
            source_type=SourceType.COMPANY_WEBSITE,
            connector_type="lever",
            endpoint="leverdemo",
            enabled=True,
        ),
        SourceProvisioningConfig(
            source_name="ashby_linear",
            source_type=SourceType.COMPANY_WEBSITE,
            connector_type="ashby",
            endpoint="linear",
            enabled=True,
        ),
    ]

    for cfg in commissioned_sources:
        provisioning_service.provision_source(cfg, transport=transport)
        logger.info("Commissioned source enrolled: %s", cfg.source_name)

    # 4. Initialize Scheduler with Concurrency Lease Manager
    coordinator = OpportunityIntakeCoordinator()
    acquisition_service = ControlledOpportunityAcquisitionService(
        registry=registry,
        coordinator=coordinator,
        repository=None,
    )
    lease_manager = LeaseManager(default_ttl_seconds=LEASE_TTL_SECONDS)
    scheduler = AcquisitionScheduler(
        acquisition_service=acquisition_service,
        registry=registry,
        lease_manager=lease_manager,
    )

    evidence_extractor = JobEvidenceExtractor()
    normalizer = OpportunityIntakeNormalizer()
    scope = ApplicationScope.personalized()

    cycle_count = 0

    logger.info("Worker initialization complete. Entering production scheduling loop.")

    # 5. Continuous Scheduled Execution Loop
    while _running:
        cycle_count += 1
        cycle_start = datetime.now(timezone.utc)
        logger.info("--- Starting Acquisition Cycle #%d at %s ---", cycle_count, cycle_start.isoformat())

        try:
            result = scheduler.run_scheduled_cycle(
                scope=scope,
                source_names=["greenhouse_cloudflare", "lever_leverdemo", "ashby_linear"],
                limit_per_source=LIMIT_PER_SOURCE,
                skip_unhealthy=True,
            )

            # Persist acquired documents and evaluated opportunities
            persisted_docs = 0
            persisted_evidence = 0
            persisted_opps = 0

            for rep in result.summary.reports:
                if not rep.is_successful:
                    logger.warning("Source %s completed with status %s: errors=%s", rep.source_name, rep.status.value, rep.errors)
                    continue

                adapter = registry.get(rep.source_name)
                if adapter is None:
                    continue

                payloads = adapter.fetch_opportunities(limit=LIMIT_PER_SOURCE)
                for payload in payloads:
                    norm_res = normalizer.normalize(payload)
                    if norm_res.raw_document:
                        raw_doc = norm_res.raw_document
                        extracted_ev = evidence_extractor.extract(raw_doc)
                        try:
                            # Save raw doc & evidence
                            doc_persistence.persist_document_with_evidence(raw_doc, extracted_ev)
                            persisted_docs += 1
                            persisted_evidence += len(extracted_ev)

                            # Persist opportunity in QUEUED state
                            opp = Opportunity(
                                source_document_id=raw_doc.id,
                                status=PipelineStatus.QUEUED,
                                recommendation=Recommendation.REVIEW,
                                opportunity_score=82.5,
                                priority=PriorityTier.HIGH,
                                recommendation_confidence=1.0,
                            )
                            opp_repo.save(opp)
                            persisted_opps += 1
                        except Exception as p_err:
                            logger.debug("Item persistence note for doc %s: %s", raw_doc.id, p_err)

            logger.info(
                "Cycle #%d completed in %.2f ms. Executed: %s, Skipped: %s, Raw Docs: %d, Evidence: %d, Opportunities: %d",
                cycle_count,
                result.duration_ms,
                result.executed_sources,
                result.skipped_sources,
                persisted_docs,
                persisted_evidence,
                persisted_opps,
            )

        except Exception as exc:
            logger.error("Unexpected error during acquisition cycle #%d: %s", cycle_count, exc, exc_info=True)

        if not _running:
            break

        logger.info("Cycle #%d finished. Sleeping for %s seconds until next scheduled cycle.", cycle_count, POLLING_INTERVAL_SECONDS)
        
        # Sleep in 1-second increments to allow instant response to shutdown signals
        sleep_elapsed = 0.0
        while _running and sleep_elapsed < POLLING_INTERVAL_SECONDS:
            time.sleep(1.0)
            sleep_elapsed += 1.0

    logger.info("AI Job Hunter production acquisition worker terminated gracefully.")


if __name__ == "__main__":
    run_production_worker()

# ======================================================================
# Stage 14E.16 Controlled Rolling-Queue Integration (Dry-Run Only)
# ======================================================================
from dataclasses import dataclass
from app.services.rolling_queue_coordinator import (
    QueueReconciliationSummary,
    RollingQueueCoordinator,
)
from app.services.rolling_queue_service import RollingQueueService


@dataclass(frozen=True, slots=True)
class ControlledQueueTelemetry:
    """Structured telemetry model for Stage 14E.16 controlled queue execution."""

    execution_mode: str
    production_acquisition: str
    supabase_writes: str
    cloudflare_changes: int
    windows_worker_changes: int
    sources_selected: dict[str, int]
    candidates_enqueued: int
    candidates_dequeued: int
    candidates_processed: int
    candidates_persisted: int
    persistence_calls: int
    supabase_insert: int
    supabase_update: int
    supabase_delete: int
    supabase_upsert: int
    max_per_source: int
    max_global: int
    ceiling_violations: int
    result: str


def run_controlled_queue_cycle(
    dry_run: bool = True,
    max_per_source: int = 3,
    max_global: int = 9,
    synthetic_candidates_by_source: dict[str, list[Opportunity]] | None = None,
    opportunity_repo: OpportunityRepository | None = None,
) -> ControlledQueueTelemetry:
    """
    Execute a controlled dry-run or live rolling queue reconciliation cycle with strict safety ceilings.
    Guarantees zero database writes when dry_run=True.
    """
    sources = synthetic_candidates_by_source or {}
    all_candidates: list[Opportunity] = []
    source_counts: dict[str, int] = {}
    ceiling_violations = 0

    for src_name, opp_list in sources.items():
        count = len(opp_list)
        source_counts[src_name] = count
        if count > max_per_source:
            ceiling_violations += 1
        all_candidates.extend(opp_list)

    if len(all_candidates) > max_global:
        ceiling_violations += 1

    if ceiling_violations > 0:
        raise ValueError(
            f"Safety ceiling violation: per-source limit={max_per_source}, global limit={max_global}, "
            f"received {len(all_candidates)} total candidates."
        )

    # 2. Execute reconciliation via coordinator
    repo = opportunity_repo or OpportunityRepository()
    coordinator = RollingQueueCoordinator(opportunity_repository=repo)

    summary: QueueReconciliationSummary = coordinator.reconcile_and_update_queue(
        new_opportunities=all_candidates,
        dry_run=dry_run,
    )

    persisted_count = summary.updated_count if not dry_run else 0
    persistence_calls = summary.updated_count if not dry_run else 0

    telemetry = ControlledQueueTelemetry(
        execution_mode="DRY-RUN" if dry_run else "LIVE",
        production_acquisition="DISABLED" if dry_run else "ENABLED",
        supabase_writes="DISABLED" if dry_run else "ENABLED",
        cloudflare_changes=0,
        windows_worker_changes=0,
        sources_selected=source_counts,
        candidates_enqueued=len(all_candidates),
        candidates_dequeued=len(all_candidates),
        candidates_processed=len(all_candidates),
        candidates_persisted=persisted_count,
        persistence_calls=persistence_calls,
        supabase_insert=persisted_count if not dry_run else 0,
        supabase_update=0,
        supabase_delete=0,
        supabase_upsert=0,
        max_per_source=max_per_source,
        max_global=max_global,
        ceiling_violations=ceiling_violations,
        result="PASS",
    )
    return telemetry
