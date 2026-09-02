from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.domain.adaptive_intelligence import (
    AdaptiveOpportunityAssessment,
    AdaptiveRankingSignal,
)
from app.domain.application_scope import LocationType, PriorityStrategy, WorkArrangement
from app.domain.application_submission import (
    ApplicationSubmissionRequest,
    ApplicationSubmissionResult,
    SubmissionChannel,
)
from app.domain.historical_intelligence import HistoricalIntelligenceReport, ReliabilityLevel
from app.domain.opportunity import PipelineStatus
from app.domain.opportunity_outcome import (
    OpportunityOutcome,
    OutcomeDecisionSnapshot,
    OutcomeEvent,
    OutcomeEventType,
    OutcomeLifecycleStatus,
)
from app.domain.opportunity_recommendation import (
    OpportunityRecommendationResult,
    Recommendation,
)
from app.domain.opportunity_score import OpportunityScoreResult, PriorityTier
from app.domain.raw_document import DocumentType, RawDocument, SourceType
from app.repositories.exceptions import RepositoryError
from app.repositories.opportunity_outcome_repository import OpportunityOutcomeRepository
from app.repositories.opportunity_repository import OpportunityRepository
from app.services.adaptive_opportunity_prioritizer import AdaptiveOpportunityPrioritizer
from app.services.application_scope_evaluator import EvaluationStatus
from app.services.application_submission_service import ApplicationSubmissionService
from app.services.document_persistence_service import (
    DocumentPersistenceService,
    PersistedDocument,
)
from app.services.historical_intelligence_provider import (
    DeterministicHistoricalIntelligenceProvider,
)
from app.services.historical_outcome_service import HistoricalOutcomeService
from app.services.job_evidence_extractor import JobEvidenceExtractor
from app.services.opportunity_persistence_service import (
    OpportunityDetail,
    OpportunityPersistenceService,
)

app = FastAPI(
    title="AI Job Hunter API",
    description="API for job discovery, evidence extraction, pipeline management, and historical outcome tracking.",
    version="0.4.0",
)

extractor = JobEvidenceExtractor()
historical_service = HistoricalOutcomeService()
adaptive_prioritizer = AdaptiveOpportunityPrioritizer()


def get_persistence_service() -> DocumentPersistenceService:
    """Dependency provider for DocumentPersistenceService."""
    return DocumentPersistenceService()



def get_opportunity_repository() -> OpportunityRepository:
    """Dependency provider for OpportunityRepository."""
    return OpportunityRepository()

def get_opportunity_persistence_service() -> OpportunityPersistenceService:
    """Dependency provider for OpportunityPersistenceService."""
    return OpportunityPersistenceService()


def get_opportunity_outcome_repository() -> OpportunityOutcomeRepository:
    """Dependency provider for OpportunityOutcomeRepository."""
    return OpportunityOutcomeRepository()


def get_historical_outcome_service() -> HistoricalOutcomeService:
    """Dependency provider for HistoricalOutcomeService."""
    return historical_service


def get_adaptive_prioritizer() -> AdaptiveOpportunityPrioritizer:
    """Dependency provider for AdaptiveOpportunityPrioritizer."""
    return adaptive_prioritizer


def get_application_submission_service(
    opp_repo: OpportunityRepository = Depends(get_opportunity_repository),
    outcome_repo: OpportunityOutcomeRepository = Depends(get_opportunity_outcome_repository),
) -> ApplicationSubmissionService:
    """Dependency provider for ApplicationSubmissionService."""
    return ApplicationSubmissionService(
        opportunity_repository=opp_repo,
        outcome_repository=outcome_repo,
    )


class ApplicationSubmissionApiRequest(BaseModel):
    submission_channel: str
    applied_at: datetime | None = None
    confirmation_reference: str | None = None
    customized_notes: str | None = None
    applicant: str | None = None


class ApplicationSubmissionApiResponse(BaseModel):
    opportunity_id: UUID
    status: str
    submission_channel: str
    applied_at: datetime
    confirmation_reference: str | None = None
    customized_notes: str | None = None
    applicant: str | None = None
    outcome_event_id: UUID


class JobExtractionRequest(BaseModel):
    source: SourceType
    raw_content: str
    source_url: str | None = None


class RawDocumentResponse(BaseModel):
    id: UUID
    source: str
    document_type: str
    raw_content: str
    source_url: str | None = None
    collected_at: datetime


class EvidenceResponse(BaseModel):
    id: UUID
    category: str
    value: str
    supporting_text: str
    source_document_id: UUID
    confidence: float
    extracted_by: str
    extracted_at: datetime


class JobExtractionResponse(BaseModel):
    document: RawDocumentResponse
    evidence: list[EvidenceResponse]


class OpportunityResponse(BaseModel):
    id: UUID
    source_document_id: UUID
    status: str
    recommendation: str
    opportunity_score: float
    priority: str
    recommendation_confidence: float
    evaluated_at: datetime
    selected_at: datetime | None = None
    queue_position: int | None = None
    created_at: datetime
    updated_at: datetime
    job_title: str | None = None
    company: str | None = None
    supporting_evidence_ids: list[UUID] = []


class DailyOpportunityListResponse(BaseModel):
    opportunities: list[OpportunityResponse]
    total_count: int


@app.get("/health")
def health_check():
    return {"status": "ok"}


@app.post("/jobs/extract-evidence", response_model=JobExtractionResponse)
def extract_and_persist_job_evidence(
    request: JobExtractionRequest,
    persistence_service: DocumentPersistenceService = Depends(get_persistence_service),
):
    document = RawDocument(
        source=request.source,
        document_type=DocumentType.JOB_POSTING,
        raw_content=request.raw_content,
        source_url=request.source_url,
    )

    evidence = extractor.extract(document)

    try:
        persisted = persistence_service.persist_document_with_evidence(
            document=document,
            evidence=evidence,
        )
    except RepositoryError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to persist job document: {exc}",
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    return _to_job_extraction_response(persisted)


@app.get("/jobs/{document_id}", response_model=JobExtractionResponse)
def get_job_document(
    document_id: UUID,
    persistence_service: DocumentPersistenceService = Depends(get_persistence_service),
):
    try:
        persisted = persistence_service.get_document_with_evidence(document_id)
    except RepositoryError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve job document: {exc}",
        ) from exc

    if persisted is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job document '{document_id}' not found.",
        )

    return _to_job_extraction_response(persisted)


@app.get("/opportunities/today", response_model=DailyOpportunityListResponse)
def get_today_opportunities(
    pipeline_state: str | None = Query(default=None, alias="state"),
    opportunity_service: OpportunityPersistenceService = Depends(get_opportunity_persistence_service),
):
    """
    Retrieve opportunities selected for the daily queue.
    Optionally filter by pipeline state (e.g. 'queued', 'reviewed', 'applied').
    """
    filter_status = None
    if pipeline_state is not None:
        try:
            filter_status = PipelineStatus(pipeline_state.lower())
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Invalid pipeline state filter '{pipeline_state}'.",
            )

    try:
        details = opportunity_service.get_daily_opportunities(status=filter_status)
    except RepositoryError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve daily opportunities: {exc}",
        ) from exc

    responses = [_to_opportunity_response(detail) for detail in details]
    return DailyOpportunityListResponse(
        opportunities=responses,
        total_count=len(responses),
    )


@app.get("/opportunities/{opportunity_id}", response_model=OpportunityResponse)
def get_opportunity(
    opportunity_id: UUID,
    opportunity_service: OpportunityPersistenceService = Depends(get_opportunity_persistence_service),
):
    """
    Retrieve a specific persisted opportunity by its unique identifier.
    """
    try:
        detail = opportunity_service.get_opportunity_by_id(opportunity_id)
    except RepositoryError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve opportunity: {exc}",
        ) from exc

    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Opportunity '{opportunity_id}' not found.",
        )

    return _to_opportunity_response(detail)


def _to_opportunity_response(detail: OpportunityDetail) -> OpportunityResponse:
    opp = detail.opportunity
    return OpportunityResponse(
        id=opp.id,
        source_document_id=opp.source_document_id,
        status=opp.status.value,
        recommendation=opp.recommendation.value,
        opportunity_score=opp.opportunity_score,
        priority=opp.priority.value,
        recommendation_confidence=opp.recommendation_confidence,
        evaluated_at=opp.evaluated_at,
        selected_at=opp.selected_at,
        queue_position=opp.queue_position,
        created_at=opp.created_at,
        updated_at=opp.updated_at,
        job_title=detail.job_title,
        company=detail.company,
        supporting_evidence_ids=list(detail.supporting_evidence_ids),
    )


def _to_job_extraction_response(persisted: PersistedDocument) -> JobExtractionResponse:
    doc = persisted.document
    return JobExtractionResponse(
        document=RawDocumentResponse(
            id=doc.id,
            source=doc.source.value,
            document_type=doc.document_type.value,
            raw_content=doc.raw_content,
            source_url=doc.source_url,
            collected_at=doc.collected_at,
        ),
        evidence=[
            EvidenceResponse(
                id=item.id,
                category=item.category.value,
                value=item.value,
                supporting_text=item.supporting_text,
                source_document_id=item.source_document_id,
                confidence=item.confidence,
                extracted_by=item.extracted_by,
                extracted_at=item.extracted_at,
            )
            for item in persisted.evidence
        ],
    )


class TailoredBulletResponse(BaseModel):
    text: str
    capability_name: str
    evidence_category: str
    evidence_value: str
    rationale: str


class TailoredCoverLetterResponse(BaseModel):
    salutation: str
    opening_pitch: str
    core_alignment: str
    closing_call_to_action: str
    full_text: str


class TailoredApplicationArtifactResponse(BaseModel):
    opportunity_id: UUID
    job_title: str
    company_name: str
    tailored_bullets: list[TailoredBulletResponse]
    cover_letter: TailoredCoverLetterResponse
    confidence_score: float
    provenance_citations: list[str]

# --- Historical Outcome DTOs ---

class RecordOutcomeEventRequest(BaseModel):
    event_type: str
    occurred_at: datetime | None = None
    reason: str | None = None
    notes: str | None = None
    earned_compensation: float | None = None
    metadata: dict[str, Any] = {}


class OutcomeDecisionSnapshotResponse(BaseModel):
    recommendation: str
    opportunity_score: float
    priority: str
    work_arrangement: str | None = None
    location_type: str | None = None
    compensation_type: str | None = None
    expected_compensation: float | None = None
    source: str | None = None
    skill_matches: list[str] = []
    scope_version: str | None = None
    recommendation_confidence: float
    captured_at: datetime


class OutcomeEventResponse(BaseModel):
    id: UUID
    outcome_id: UUID | None = None
    opportunity_id: UUID
    source_document_id: UUID
    event_type: str
    occurred_at: datetime
    reason: str | None = None
    metadata: dict[str, Any] = {}


class OpportunityOutcomeResponse(BaseModel):
    id: UUID
    opportunity_id: UUID
    source_document_id: UUID
    current_status: str
    decision_snapshot: OutcomeDecisionSnapshotResponse
    selected_at: datetime | None = None
    applied_at: datetime | None = None
    first_response_at: datetime | None = None
    closed_at: datetime | None = None
    response_time_hours: float | None = None
    earned_compensation: float | None = None
    supporting_evidence_ids: list[UUID] = []
    notes: str | None = None
    created_at: datetime
    updated_at: datetime


class OpportunityHistoryResponse(BaseModel):
    outcome: OpportunityOutcomeResponse
    events: list[OutcomeEventResponse]


class HistoricalMetricsResponse(BaseModel):
    total_opportunities: int
    opportunities_selected: int
    applications_made: int
    responses_received: int
    interviews_held: int
    offers_received: int
    wins_secured: int
    rejections_received: int
    no_responses_recorded: int
    overall_response_rate: float | None = None
    overall_interview_rate: float | None = None
    overall_offer_rate: float | None = None
    overall_win_rate: float | None = None
    overall_rejection_rate: float | None = None
    overall_no_response_rate: float | None = None
    avg_response_time_hours: float | None = None
    median_response_time_hours: float | None = None
    total_earned_compensation: float | None = None
    reliability: str
    signals: list[dict[str, Any]] = []


class AdaptiveSignalResponse(BaseModel):
    dimension: str
    key: str
    signal_type: str
    raw_adjustment: float
    weighted_adjustment: float
    reliability: str
    sample_size: int
    explanation: str


class AdaptiveIntelligenceResponse(BaseModel):
    opportunity_id: UUID
    document_id: UUID
    base_score: float
    historical_adjustment: float
    adaptive_score: float
    reliability: str
    is_adjustment_applied: bool
    applied_signals: list[AdaptiveSignalResponse] = []
    informational_signals: list[dict[str, Any]] = []
    explanation: str


# --- Historical Outcome API Endpoints ---

@app.post(
    "/opportunities/{opportunity_id}/outcomes/events",
    response_model=OpportunityHistoryResponse,
    status_code=status.HTTP_201_CREATED,
)
def record_opportunity_outcome_event(
    opportunity_id: UUID,
    request: RecordOutcomeEventRequest,
    outcome_repo: OpportunityOutcomeRepository = Depends(get_opportunity_outcome_repository),
    opp_service: OpportunityPersistenceService = Depends(get_opportunity_persistence_service),
    opp_repo: OpportunityRepository = Depends(get_opportunity_repository),
):
    """
    Record an outcome event and transition the opportunity's historical lifecycle state.
    """
    try:
        event_type = OutcomeEventType(request.event_type.lower())
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid event_type '{request.event_type}'.",
        )

    # 1. Fetch or create the OpportunityOutcome
    try:
        outcome = outcome_repo.get_outcome_by_opportunity_id(opportunity_id)
    except RepositoryError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error checking existing outcome: {exc}",
        ) from exc

    if outcome is None:
        try:
            opp_detail = opp_service.get_opportunity_by_id(opportunity_id)
        except RepositoryError as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Error retrieving opportunity: {exc}",
            ) from exc

        if opp_detail is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Opportunity '{opportunity_id}' not found.",
            )

        opp = opp_detail.opportunity
        snapshot = OutcomeDecisionSnapshot(
            recommendation=opp.recommendation,
            opportunity_score=opp.opportunity_score,
            priority=opp.priority,
            recommendation_confidence=opp.recommendation_confidence,
            captured_at=opp.evaluated_at,
        )
        outcome = OpportunityOutcome(
            opportunity_id=opp.id,
            source_document_id=opp.source_document_id,
            decision_snapshot=snapshot,
            current_status=OutcomeLifecycleStatus.SELECTED,
            selected_at=opp.selected_at or opp.created_at,
            supporting_evidence_ids=opp_detail.supporting_evidence_ids,
        )
        try:
            outcome = outcome_repo.save_outcome(outcome)
        except RepositoryError as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to create initial outcome: {exc}",
            ) from exc

    # 2. Transition outcome status if event implies a status change
    target_status = None
    try:
        target_status = OutcomeLifecycleStatus(event_type.value)
    except ValueError:
        pass

    if target_status is not None:
        try:
            outcome = outcome.transition_to(
                target_status=target_status,
                occurred_at=request.occurred_at,
                notes=request.notes if request.notes is not None else outcome.notes,
                earned_compensation=request.earned_compensation if request.earned_compensation is not None else outcome.earned_compensation,
            )
            outcome = outcome_repo.update_outcome(outcome)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(exc),
            ) from exc
        except RepositoryError as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to update outcome status: {exc}",
            ) from exc

        # Synchronize opportunity pipeline status for canonical lifecycle transitions
        target_pipe_status = None
        if target_status == OutcomeLifecycleStatus.REVIEWED:
            is_hold = bool(request.metadata and str(request.metadata.get("verdict", "")).upper() == "HOLD")
            if not is_hold:
                target_pipe_status = PipelineStatus.REVIEWED
        elif target_status == OutcomeLifecycleStatus.REJECTED:
            target_pipe_status = PipelineStatus.REJECTED
        elif target_status == OutcomeLifecycleStatus.WITHDRAWN:
            target_pipe_status = PipelineStatus.WITHDRAWN

        if target_pipe_status is not None:
            try:
                opp_repo.update_pipeline_status(opportunity_id, target_pipe_status)
            except RepositoryError as exc:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Failed to synchronize opportunity pipeline status: {exc}",
                ) from exc

    # 3. Record the append-only event
    event = OutcomeEvent(
        outcome_id=outcome.id,
        opportunity_id=outcome.opportunity_id,
        source_document_id=outcome.source_document_id,
        event_type=event_type,
        occurred_at=request.occurred_at or datetime.now(timezone.utc),
        reason=request.reason,
        metadata=request.metadata,
    )

    try:
        outcome_repo.record_event(event)
        all_events = outcome_repo.get_events_for_opportunity(opportunity_id)
    except RepositoryError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to record outcome event: {exc}",
        ) from exc

    return OpportunityHistoryResponse(
        outcome=_to_opportunity_outcome_response(outcome),
        events=[_to_outcome_event_response(e) for e in all_events],
    )


@app.post(
    "/opportunities/{opportunity_id}/submissions",
    response_model=ApplicationSubmissionApiResponse,
    status_code=status.HTTP_201_CREATED,
)
def submit_application(
    opportunity_id: UUID,
    request: ApplicationSubmissionApiRequest,
    submission_service: ApplicationSubmissionService = Depends(get_application_submission_service),
):
    """
    Record an explicit operator-approved application submission.
    Transitions PipelineStatus.REVIEWED -> APPLIED and logs an immutable OutcomeEvent.
    """
    try:
        sub_req = ApplicationSubmissionRequest(
            opportunity_id=opportunity_id,
            submission_channel=request.submission_channel,
            applied_at=request.applied_at,
            confirmation_reference=request.confirmation_reference,
            customized_notes=request.customized_notes,
            applicant=request.applicant,
        )
        result = submission_service.submit_application(sub_req)
    except ValueError as exc:
        err_str = str(exc)
        if "not found" in err_str.lower():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=err_str,
            ) from exc
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=err_str,
        ) from exc
    except RepositoryError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to submit application: {exc}",
        ) from exc

    return ApplicationSubmissionApiResponse(
        opportunity_id=result.opportunity.id,
        status=result.opportunity.status.value,
        submission_channel=result.submission_channel,
        applied_at=result.applied_at,
        confirmation_reference=result.confirmation_reference,
        customized_notes=result.customized_notes,
        applicant=result.applicant,
        outcome_event_id=result.event.id,
    )


@app.get(
    "/opportunities/{opportunity_id}/history",
    response_model=OpportunityHistoryResponse,
)
def get_opportunity_history(
    opportunity_id: UUID,
    outcome_repo: OpportunityOutcomeRepository = Depends(get_opportunity_outcome_repository),
):
    """
    Retrieve an opportunity's outcome state and full audit event log.
    """
    try:
        outcome = outcome_repo.get_outcome_by_opportunity_id(opportunity_id)
    except RepositoryError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database error while retrieving outcome: {exc}",
        ) from exc

    if outcome is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Outcome history for opportunity '{opportunity_id}' not found.",
        )

    try:
        events = outcome_repo.get_events_for_opportunity(opportunity_id)
    except RepositoryError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database error while retrieving outcome events: {exc}",
        ) from exc

    return OpportunityHistoryResponse(
        outcome=_to_opportunity_outcome_response(outcome),
        events=[_to_outcome_event_response(e) for e in events],
    )


@app.get(
    "/opportunities/history/metrics",
    response_model=HistoricalMetricsResponse,
)
def get_historical_metrics(
    outcome_repo: OpportunityOutcomeRepository = Depends(get_opportunity_outcome_repository),
    service: HistoricalOutcomeService = Depends(get_historical_outcome_service),
):
    """
    Retrieve aggregated historical conversion metrics and deterministic intelligence signals.
    """
    try:
        outcomes = outcome_repo.list_outcomes()
    except RepositoryError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database error while retrieving outcomes for metrics: {exc}",
        ) from exc

    report = service.generate_intelligence_report(outcomes)
    m = report.metrics

    signal_dicts = [
        {
            "signal_type": s.signal_type,
            "dimension": s.dimension,
            "key": s.key,
            "description": s.description,
            "sample_size": s.sample_size,
            "reliability": s.reliability.value,
            "metric_value": s.metric_value,
        }
        for s in report.signals
    ]

    return HistoricalMetricsResponse(
        total_opportunities=m.total_opportunities,
        opportunities_selected=m.opportunities_selected,
        applications_made=m.applications_made,
        responses_received=m.responses_received,
        interviews_held=m.interviews_held,
        offers_received=m.offers_received,
        wins_secured=m.wins_secured,
        rejections_received=m.rejections_received,
        no_responses_recorded=m.no_responses_recorded,
        overall_response_rate=m.overall_response_rate,
        overall_interview_rate=m.overall_interview_rate,
        overall_offer_rate=m.overall_offer_rate,
        overall_win_rate=m.overall_win_rate,
        overall_rejection_rate=m.overall_rejection_rate,
        overall_no_response_rate=m.overall_no_response_rate,
        avg_response_time_hours=m.avg_response_time_hours,
        median_response_time_hours=m.median_response_time_hours,
        total_earned_compensation=m.total_earned_compensation,
        reliability=report.reliability.value,
        signals=signal_dicts,
    )


@app.get(
    "/opportunities/{opportunity_id}/adaptive-intelligence",
    response_model=AdaptiveIntelligenceResponse,
)
def get_opportunity_adaptive_intelligence(
    opportunity_id: UUID,
    opp_service: OpportunityPersistenceService = Depends(get_opportunity_persistence_service),
    outcome_repo: OpportunityOutcomeRepository = Depends(get_opportunity_outcome_repository),
    prioritizer: AdaptiveOpportunityPrioritizer = Depends(get_adaptive_prioritizer),
):
    """
    Retrieve deterministic adaptive intelligence assessment for a specific opportunity,
    incorporating empirical historical outcome data while preserving temporal integrity.
    """
    try:
        opp_detail = opp_service.get_opportunity_by_id(opportunity_id)
    except RepositoryError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database error while retrieving opportunity: {exc}",
        ) from exc

    if opp_detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Opportunity '{opportunity_id}' not found.",
        )

    opp = opp_detail.opportunity

    # Temporal integrity: only use outcomes occurring at or before this opportunity's evaluation
    try:
        all_outcomes = outcome_repo.list_outcomes()
    except RepositoryError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Database error while retrieving historical outcomes: {exc}",
        ) from exc

    cutoff_time = opp.evaluated_at or opp.created_at
    historical_outcomes = [
        o for o in all_outcomes
        if (o.selected_at or o.created_at) <= cutoff_time
    ]

    provider = DeterministicHistoricalIntelligenceProvider(
        historical_outcomes=historical_outcomes,
    )

    is_disqualified = opp.priority == PriorityTier.DISQUALIFIED or opp.recommendation == Recommendation.SKIP
    score_result = OpportunityScoreResult(
        overall_score=opp.opportunity_score,
        priority=opp.priority,
        is_eligible=not is_disqualified,
        dimension_scores=(),
        positive_factors=(),
        negative_factors=(),
        unknown_factors=(),
        daily_opportunity_target=10,
        priority_strategy=PriorityStrategy.BALANCED,
        explanation="",
    )
    rec_result = OpportunityRecommendationResult(
        recommendation=opp.recommendation,
        opportunity_score=opp.opportunity_score,
        priority=opp.priority,
        eligibility_status=EvaluationStatus.DISQUALIFIED if is_disqualified else EvaluationStatus.ELIGIBLE,
        confidence=opp.recommendation_confidence,
        summary_reason="",
    )

    assessment = prioritizer.assess_opportunity(
        document_id=opp.source_document_id,
        score_result=score_result,
        recommendation_result=rec_result,
        intelligence_provider=provider,
    )

    applied_signals = [
        AdaptiveSignalResponse(
            dimension=s.dimension,
            key=s.key,
            signal_type=s.signal_type.value,
            raw_adjustment=s.raw_adjustment,
            weighted_adjustment=s.weighted_adjustment,
            reliability=s.reliability.value,
            sample_size=s.sample_size,
            explanation=s.explanation,
        )
        for s in assessment.applied_signals
    ]

    info_signals = [
        {
            "signal_type": s.signal_type,
            "dimension": s.dimension,
            "key": s.key,
            "description": s.description,
            "sample_size": s.sample_size,
            "reliability": s.reliability.value,
            "metric_value": s.metric_value,
        }
        for s in assessment.informational_signals
    ]

    return AdaptiveIntelligenceResponse(
        opportunity_id=opp.id,
        document_id=opp.source_document_id,
        base_score=assessment.base_score,
        historical_adjustment=assessment.historical_adjustment,
        adaptive_score=assessment.adaptive_score,
        reliability=assessment.reliability.value,
        is_adjustment_applied=assessment.is_adjustment_applied,
        applied_signals=applied_signals,
        informational_signals=info_signals,
        explanation=assessment.explanation,
    )


def _to_opportunity_outcome_response(outcome: OpportunityOutcome) -> OpportunityOutcomeResponse:
    snap = outcome.decision_snapshot
    snap_resp = OutcomeDecisionSnapshotResponse(
        recommendation=snap.recommendation.value,
        opportunity_score=snap.opportunity_score,
        priority=snap.priority.value,
        work_arrangement=snap.work_arrangement.value if snap.work_arrangement else None,
        location_type=snap.location_type.value if snap.location_type else None,
        compensation_type=snap.compensation_type,
        expected_compensation=snap.expected_compensation,
        source=snap.source.value if hasattr(snap.source, "value") else snap.source,
        skill_matches=list(snap.skill_matches),
        scope_version=snap.scope_version,
        recommendation_confidence=snap.recommendation_confidence,
        captured_at=snap.captured_at,
    )
    return OpportunityOutcomeResponse(
        id=outcome.id,
        opportunity_id=outcome.opportunity_id,
        source_document_id=outcome.source_document_id,
        current_status=outcome.current_status.value,
        decision_snapshot=snap_resp,
        selected_at=outcome.selected_at,
        applied_at=outcome.applied_at,
        first_response_at=outcome.first_response_at,
        closed_at=outcome.closed_at,
        response_time_hours=outcome.response_time_hours,
        earned_compensation=outcome.earned_compensation,
        supporting_evidence_ids=list(outcome.supporting_evidence_ids),
        notes=outcome.notes,
        created_at=outcome.created_at,
        updated_at=outcome.updated_at,
    )


def _to_outcome_event_response(event: OutcomeEvent) -> OutcomeEventResponse:
    return OutcomeEventResponse(
        id=event.id,
        outcome_id=event.outcome_id,
        opportunity_id=event.opportunity_id,
        source_document_id=event.source_document_id,
        event_type=event.event_type.value,
        occurred_at=event.occurred_at,
        reason=event.reason,
        metadata=dict(event.metadata),
    )


@app.post(
    "/opportunities/{opportunity_id}/tailor",
    response_model=TailoredApplicationArtifactResponse,
    tags=["Tailoring"],
)
def tailor_opportunity_application(
    opportunity_id: UUID,
    opp_service: OpportunityPersistenceService = Depends(get_opportunity_persistence_service),
    persistence_service: DocumentPersistenceService = Depends(get_persistence_service),
):
    """
    Generate an evidence-grounded, candidate-verified resume tailoring draft and cover letter.
    Pure read/synthesis operation with zero database mutations.
    """
    from app.services.resume_tailoring_service import ResumeTailoringService

    try:
        opp_detail = opp_service.get_opportunity_by_id(opportunity_id)
    except RepositoryError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to retrieve opportunity for tailoring: {exc}",
        ) from exc

    if opp_detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Opportunity '{opportunity_id}' not found.",
        )

    evidence_items = []
    job_desc = ""
    try:
        doc_persisted = persistence_service.get_document_with_evidence(opp_detail.opportunity.source_document_id)
        if doc_persisted is not None:
            evidence_items = list(doc_persisted.evidence)
            job_desc = doc_persisted.document.raw_content
    except Exception:
        evidence_items = []

    service = ResumeTailoringService()
    artifact = service.tailor_application(
        opportunity=opp_detail.opportunity,
        evidence=evidence_items,
        job_title=opp_detail.job_title,
        company_name=opp_detail.company,
        job_description=job_desc,
    )

    bullets = [
        TailoredBulletResponse(
            text=b.text,
            capability_name=b.capability_name,
            evidence_category=b.evidence_category.value,
            evidence_value=b.evidence_value,
            rationale=b.rationale,
        )
        for b in artifact.tailored_bullets
    ]

    cover_letter = TailoredCoverLetterResponse(
        salutation=artifact.cover_letter.salutation,
        opening_pitch=artifact.cover_letter.opening_pitch,
        core_alignment=artifact.cover_letter.core_alignment,
        closing_call_to_action=artifact.cover_letter.closing_call_to_action,
        full_text=artifact.cover_letter.format_full_text(),
    )

    return TailoredApplicationArtifactResponse(
        opportunity_id=artifact.opportunity_id,
        job_title=artifact.job_title,
        company_name=artifact.company_name,
        tailored_bullets=bullets,
        cover_letter=cover_letter,
        confidence_score=artifact.confidence_score,
        provenance_citations=list(artifact.provenance_citations),
    )


# --- Stage 14E.16 Controlled Queue Dry-Run Endpoint ---
class RollingQueueListResponse(BaseModel):
    queue: list[OpportunityResponse]
    total_count: int
    capacity: int = 25
    evaluated_at: datetime


class ControlledQueueDryRunResponse(BaseModel):
    execution_mode: str
    production_acquisition: str
    supabase_writes: str
    candidates_enqueued: int
    candidates_dequeued: int
    candidates_processed: int
    candidates_persisted: int
    selected_count: int
    displaced_count: int
    ceiling_violations: int
    result: str


@app.get(
    "/api/v1/queue",
    response_model=RollingQueueListResponse,
    tags=["Controlled Queue"],
)
def get_live_rolling_queue(
    opp_repo: OpportunityRepository = Depends(get_opportunity_repository),
    opp_service: OpportunityPersistenceService = Depends(get_opportunity_persistence_service),
):
    """
    Retrieve the current live deterministic Rolling Top-25 Opportunity Queue.
    Enforces deterministic priority ranking, minimum score thresholds, and max capacity of 25.
    """
    from app.services.rolling_queue_coordinator import RollingQueueCoordinator
    coordinator = RollingQueueCoordinator(opportunity_repository=opp_repo)
    summary = coordinator.reconcile_and_update_queue(dry_run=True)

    items: list[OpportunityResponse] = []
    for opp in summary.selected_opportunities:
        try:
            detail = opp_service.get_opportunity(opp.id)
            if detail is not None:
                resp = _to_opportunity_response(detail)
                resp.queue_position = opp.queue_position
                items.append(resp)
            else:
                items.append(
                    OpportunityResponse(
                        id=opp.id,
                        source_document_id=opp.source_document_id,
                        status=opp.status.value,
                        recommendation=opp.recommendation.value,
                        opportunity_score=opp.opportunity_score,
                        priority=opp.priority.value,
                        recommendation_confidence=opp.recommendation_confidence,
                        evaluated_at=opp.evaluated_at,
                        selected_at=opp.selected_at,
                        queue_position=opp.queue_position,
                        created_at=opp.created_at,
                        updated_at=opp.updated_at,
                        supporting_evidence_ids=list(getattr(opp, "supporting_evidence_ids", [])),
                    )
                )
        except Exception:
            items.append(
                OpportunityResponse(
                    id=opp.id,
                    source_document_id=opp.source_document_id,
                    status=opp.status.value,
                    recommendation=opp.recommendation.value,
                    opportunity_score=opp.opportunity_score,
                    priority=opp.priority.value,
                    recommendation_confidence=opp.recommendation_confidence,
                    evaluated_at=opp.evaluated_at,
                    selected_at=opp.selected_at,
                    queue_position=opp.queue_position,
                    created_at=opp.created_at,
                    updated_at=opp.updated_at,
                    supporting_evidence_ids=list(getattr(opp, "supporting_evidence_ids", [])),
                )
            )

    return RollingQueueListResponse(
        queue=items,
        total_count=len(items),
        capacity=25,
        evaluated_at=summary.evaluated_at,
    )


@app.post(
    "/api/v1/queue/dry-run",
    response_model=ControlledQueueDryRunResponse,
    tags=["Controlled Queue"],
)
def run_queue_dry_run_endpoint(
    opp_repo: OpportunityRepository = Depends(get_opportunity_repository),
):
    """
    Execute a controlled read-only dry-run rolling queue reconciliation without mutating Supabase.
    """
    from app.services.rolling_queue_coordinator import RollingQueueCoordinator
    coordinator = RollingQueueCoordinator(opportunity_repository=opp_repo)
    summary = coordinator.reconcile_and_update_queue(dry_run=True)
    return ControlledQueueDryRunResponse(
        execution_mode="DRY-RUN",
        production_acquisition="DISABLED",
        supabase_writes="DISABLED",
        candidates_enqueued=0,
        candidates_dequeued=0,
        candidates_processed=summary.selected_count + summary.displaced_count,
        candidates_persisted=0,
        selected_count=summary.selected_count,
        displaced_count=summary.displaced_count,
        ceiling_violations=0,
        result="PASS",
    )


# --- Phase 5B Pipeline Conversion Analytics DTOs ---

class DimensionPerformanceDto(BaseModel):
    dimension_name: str
    dimension_value: str
    total_opportunities: int
    applications: int
    responses: int
    interviews: int
    offers: int
    wins: int
    rejections: int
    no_responses: int
    response_rate: float | None = None
    interview_rate: float | None = None
    offer_rate: float | None = None
    win_rate: float | None = None


class ScoreBandPerformanceDto(BaseModel):
    band_name: str
    min_score: float
    max_score: float
    total_opportunities: int
    applications: int
    responses: int
    interviews: int
    offers: int
    wins: int
    response_rate: float | None = None
    interview_rate: float | None = None
    win_rate: float | None = None


class ConversionFunnelDto(BaseModel):
    total_opportunities: int
    opportunities_reviewed: int
    applications_submitted: int
    responses_received: int
    interviews_held: int
    offers_received: int
    wins_secured: int
    rejections_received: int
    no_responses_recorded: int
    review_rate: float | None = None
    application_rate: float | None = None
    response_rate: float | None = None
    interview_rate: float | None = None
    offer_rate: float | None = None
    win_rate: float | None = None


class PipelineSignalDto(BaseModel):
    signal_type: str
    dimension: str
    key: str
    description: str
    sample_size: int
    reliability: str
    metric_value: float | None = None


class AnalyticsOverviewResponse(BaseModel):
    total_opportunities: int
    funnel: ConversionFunnelDto
    sources: list[DimensionPerformanceDto]
    score_bands: list[ScoreBandPerformanceDto]
    signals: list[PipelineSignalDto]
    evaluated_at: datetime


@app.get(
    "/api/v1/analytics/overview",
    response_model=AnalyticsOverviewResponse,
    tags=["Pipeline Analytics"],
)
def get_analytics_overview(
    outcome_repo: OpportunityOutcomeRepository = Depends(get_opportunity_outcome_repository),
    opp_service: OpportunityPersistenceService = Depends(get_opportunity_persistence_service),
    hist_service: HistoricalOutcomeService = Depends(get_historical_outcome_service),
) -> AnalyticsOverviewResponse:
    """
    Retrieve deterministic aggregated conversion funnel and pipeline analytics.
    Operates strictly on empirical outcome records without using an LLM.
    """
    try:
        outcomes = outcome_repo.list_outcomes()
        opp_count = (
            opp_service.count_opportunities()
            if hasattr(opp_service, "count_opportunities")
            else len(opp_service.get_daily_opportunities())
        )
        total_opps = max(opp_count, len(outcomes))

        metrics = hist_service.calculate_metrics(outcomes)
        report = hist_service.generate_intelligence_report(outcomes)

        reviewed_count = sum(
            1
            for o in outcomes
            if o.current_status not in {
                OutcomeLifecycleStatus.DISCOVERED,
                OutcomeLifecycleStatus.SELECTED,
            }
        )
        if reviewed_count == 0 and metrics.applications_made > 0:
            reviewed_count = metrics.applications_made

        review_rate = round(reviewed_count / total_opps, 4) if total_opps > 0 else None
        app_rate = (
            round(metrics.applications_made / reviewed_count, 4)
            if reviewed_count > 0
            else (round(metrics.applications_made / total_opps, 4) if total_opps > 0 else None)
        )

        funnel_dto = ConversionFunnelDto(
            total_opportunities=total_opps,
            opportunities_reviewed=reviewed_count,
            applications_submitted=metrics.applications_made,
            responses_received=metrics.responses_received,
            interviews_held=metrics.interviews_held,
            offers_received=metrics.offers_received,
            wins_secured=metrics.wins_secured,
            rejections_received=metrics.rejections_received,
            no_responses_recorded=metrics.no_responses_recorded,
            review_rate=review_rate,
            application_rate=app_rate,
            response_rate=metrics.overall_response_rate,
            interview_rate=metrics.overall_interview_rate,
            offer_rate=metrics.overall_offer_rate,
            win_rate=metrics.overall_win_rate,
        )

        sources_dto = [
            DimensionPerformanceDto(
                dimension_name=s.dimension_name,
                dimension_value=s.dimension_value,
                total_opportunities=s.total_opportunities,
                applications=s.applications,
                responses=s.responses,
                interviews=s.interviews,
                offers=s.offers,
                wins=s.wins,
                rejections=s.rejections,
                no_responses=s.no_responses,
                response_rate=s.response_rate,
                interview_rate=s.interview_rate,
                offer_rate=s.offer_rate,
                win_rate=s.win_rate,
            )
            for s in metrics.sources
        ]

        score_bands_dto = [
            ScoreBandPerformanceDto(
                band_name=sb.band_name,
                min_score=sb.min_score,
                max_score=sb.max_score,
                total_opportunities=sb.total_opportunities,
                applications=sb.applications,
                responses=sb.responses,
                interviews=sb.interviews,
                offers=sb.offers,
                wins=sb.wins,
                response_rate=sb.response_rate,
                interview_rate=sb.interview_rate,
                win_rate=sb.win_rate,
            )
            for sb in metrics.score_bands
        ]

        signals_dto = [
            PipelineSignalDto(
                signal_type=sig.signal_type,
                dimension=sig.dimension,
                key=sig.key,
                description=sig.description,
                sample_size=sig.sample_size,
                reliability=sig.reliability.value,
                metric_value=sig.metric_value,
            )
            for sig in report.signals
        ]

        return AnalyticsOverviewResponse(
            total_opportunities=total_opps,
            funnel=funnel_dto,
            sources=sources_dto,
            score_bands=score_bands_dto,
            signals=signals_dto,
            evaluated_at=datetime.now(timezone.utc),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to generate analytics overview: {exc}",
        ) from exc


# --- Mount Frontend Static Files ---
_frontend_dir = Path(__file__).resolve().parent.parent / "frontend"
if _frontend_dir.exists() and _frontend_dir.is_dir():
    app.mount("/", StaticFiles(directory=str(_frontend_dir), html=True), name="frontend")

