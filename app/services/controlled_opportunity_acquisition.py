from __future__ import annotations

from datetime import datetime, timezone
from typing import TYPE_CHECKING, Sequence

from app.domain.application_scope import ApplicationScope
from app.domain.opportunity_intake import IntakeStatus
from app.domain.opportunity_intake_result import IntakePipelineBatchSummary
from app.domain.source_registry import (
    AcquisitionBatchReport,
    AdapterStatus,
    ControlledAcquisitionSummary,
    SourceAcquisitionCheckpoint,
)
from app.services.historical_intelligence_provider import HistoricalIntelligenceProvider
from app.services.opportunity_intake_coordinator import OpportunityIntakeCoordinator
from app.services.source_registry import SourceRegistry

if TYPE_CHECKING:
    from app.repositories.source_registry_repository import SourceRegistryRepository


class ControlledOpportunityAcquisitionService:
    """
    Orchestration service for discovering, polling, and checkpointing real-world opportunity sources.
    Coordinates between registered SourceAdapter instances and OpportunityIntakeCoordinator.
    Does NOT implement scoring, deduplication, recommendation, or network retrieval.
    Supports optional repository injection for durable checkpoint persistence.
    """

    def __init__(
        self,
        registry: SourceRegistry | None = None,
        coordinator: OpportunityIntakeCoordinator | None = None,
        checkpoints: dict[str, SourceAcquisitionCheckpoint] | None = None,
        repository: SourceRegistryRepository | None = None,
    ) -> None:
        self._repository = repository
        self._registry = registry or SourceRegistry(repository=repository)
        self._coordinator = coordinator or OpportunityIntakeCoordinator()
        self._checkpoints: dict[str, SourceAcquisitionCheckpoint] = (
            dict(checkpoints) if checkpoints is not None else {}
        )

    def get_checkpoint(self, source_name: str) -> SourceAcquisitionCheckpoint | None:
        """
        Retrieve current acquisition checkpoint for a source.
        Checks persistent repository first if configured, then local memory.
        """
        if self._repository is not None:
            persisted = self._repository.get_checkpoint(source_name)
            if persisted is not None:
                self._checkpoints[source_name] = persisted
                return persisted
        return self._checkpoints.get(source_name)

    def acquire_from_source(
        self,
        source_name: str,
        scope: ApplicationScope,
        limit: int | None = None,
        intelligence_provider: HistoricalIntelligenceProvider | None = None,
        persist: bool = False,
    ) -> AcquisitionBatchReport:
        """
        Execute controlled acquisition from a single registered source adapter.
        Enforces enable/disable check, temporal checkpointing, error isolation,
        and delegates batch processing to OpportunityIntakeCoordinator.
        """
        now = datetime.now(timezone.utc)
        adapter = self._registry.get(source_name)
        registration = self._registry.get_registration(source_name)

        # 1. Validate registration
        if adapter is None or registration is None:
            return AcquisitionBatchReport(
                source_name=source_name,
                status=AdapterStatus.UNAVAILABLE,
                errors=(f"Source '{source_name}' is not registered in SourceRegistry.",),
                executed_at=now,
            )

        # 2. Check enabled status
        if not registration.enabled:
            return AcquisitionBatchReport(
                source_name=source_name,
                status=AdapterStatus.DISABLED,
                warnings=(f"Source '{source_name}' is currently disabled.",),
                executed_at=now,
            )

        # 3. Read checkpoint and determine `since` parameter
        checkpoint = self.get_checkpoint(source_name)
        since_time = checkpoint.last_successful_retrieval_at if checkpoint else None

        # 4. Invoke intake coordinator with adapter
        try:
            batch_summary = self._coordinator.process_adapter(
                adapter=adapter,
                scope=scope,
                since=since_time,
                limit=limit,
                intelligence_provider=intelligence_provider,
                persist=persist,
            )
        except Exception as exc:
            # Unhandled adapter-level exception
            err_summary = IntakePipelineBatchSummary.create(results=(), duration_ms=0.0)
            self._registry.set_status(source_name, AdapterStatus.UNAVAILABLE)
            return AcquisitionBatchReport(
                source_name=source_name,
                status=AdapterStatus.UNAVAILABLE,
                intake_batch_summary=err_summary,
                errors=(f"Unhandled acquisition error from source '{source_name}': {exc}",),
                executed_at=now,
            )

        # 5. Evaluate outcome and operational health
        is_source_unavailable = any(
            r.intake_status == IntakeStatus.SOURCE_UNAVAILABLE for r in batch_summary.results
        )
        is_all_failed = (
            batch_summary.total_received > 0
            and batch_summary.invalid_count == batch_summary.total_received
        )

        checkpoint_advanced = False
        new_checkpoint = checkpoint

        if is_source_unavailable or is_all_failed:
            health_status = AdapterStatus.UNAVAILABLE
            # Do NOT advance successful retrieval timestamp on failure
            new_checkpoint = SourceAcquisitionCheckpoint(
                source_name=source_name,
                last_successful_retrieval_at=checkpoint.last_successful_retrieval_at if checkpoint else None,
                last_attempted_retrieval_at=now,
                cursor=checkpoint.cursor if checkpoint else None,
                records_retrieved_last_run=0,
            )
        elif batch_summary.invalid_count > 0 or batch_summary.partial_count > 0:
            health_status = AdapterStatus.DEGRADED
            checkpoint_advanced = True
            new_checkpoint = SourceAcquisitionCheckpoint(
                source_name=source_name,
                last_successful_retrieval_at=now,
                last_attempted_retrieval_at=now,
                cursor=checkpoint.cursor if checkpoint else None,
                records_retrieved_last_run=batch_summary.total_received,
            )
        else:
            health_status = AdapterStatus.HEALTHY
            checkpoint_advanced = True
            new_checkpoint = SourceAcquisitionCheckpoint(
                source_name=source_name,
                last_successful_retrieval_at=now,
                last_attempted_retrieval_at=now,
                cursor=checkpoint.cursor if checkpoint else None,
                records_retrieved_last_run=batch_summary.total_received,
            )

        # Collect errors and warnings from batch items
        batch_errors: list[str] = []
        batch_warnings: list[str] = []
        for r in batch_summary.results:
            batch_errors.extend(r.errors)
            batch_warnings.extend(r.warnings)

        # Update registry status and checkpoint
        self._registry.set_status(source_name, health_status)
        if self._repository is not None:
            new_checkpoint = self._repository.save_checkpoint(new_checkpoint)
        self._checkpoints[source_name] = new_checkpoint

        return AcquisitionBatchReport(
            source_name=source_name,
            status=health_status,
            attempted_count=batch_summary.total_received,
            retrieved_count=batch_summary.total_received - batch_summary.invalid_count,
            intake_batch_summary=batch_summary,
            checkpoint_advanced=checkpoint_advanced,
            checkpoint=new_checkpoint,
            errors=tuple(batch_errors),
            warnings=tuple(batch_warnings),
            executed_at=now,
        )

    def acquire_all_enabled(
        self,
        scope: ApplicationScope,
        limit_per_source: int | None = None,
        intelligence_provider: HistoricalIntelligenceProvider | None = None,
        persist: bool = False,
    ) -> ControlledAcquisitionSummary:
        """
        Execute multi-source acquisition across all enabled adapters in the registry.
        Guarantees that a failure in one source does not halt acquisition of other sources.
        """
        enabled_adapters = self._registry.list_enabled()
        reports: list[AcquisitionBatchReport] = []

        for adapter in enabled_adapters:
            try:
                report = self.acquire_from_source(
                    source_name=adapter.source_name,
                    scope=scope,
                    limit=limit_per_source,
                    intelligence_provider=intelligence_provider,
                    persist=persist,
                )
                reports.append(report)
            except Exception as exc:
                # Failure isolation
                now = datetime.now(timezone.utc)
                self._registry.set_status(adapter.source_name, AdapterStatus.UNAVAILABLE)
                reports.append(
                    AcquisitionBatchReport(
                        source_name=adapter.source_name,
                        status=AdapterStatus.UNAVAILABLE,
                        errors=(f"Unexpected error acquiring source '{adapter.source_name}': {exc}",),
                        executed_at=now,
                    )
                )

        return ControlledAcquisitionSummary.create(reports=reports)
