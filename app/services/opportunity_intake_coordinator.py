from __future__ import annotations

from datetime import datetime, timezone
import time
from typing import Sequence
from uuid import UUID

from app.domain.application_scope import ApplicationScope, WorkArrangement
from app.domain.evidence import Evidence, EvidenceCategory
from app.domain.opportunity_identity import DeduplicationStatus, IdentityMatchType, OpportunityIdentity
from app.domain.opportunity_intake import IntakeStatus, SourceOpportunityPayload
from app.domain.opportunity_intake_result import IntakePipelineBatchSummary, OrchestratedIntakeResult
from app.domain.opportunity_recommendation import Recommendation
from app.domain.raw_document import SourceType
from app.services.adaptive_opportunity_prioritizer import AdaptiveOpportunityPrioritizer
from app.services.ai_semantic_intelligence import AISemanticIntelligenceService
from app.services.application_scope_evaluator import (
    DeterministicApplicationScopeEvaluator,
    EvaluationStatus,
)
from app.services.document_persistence_service import DocumentPersistenceService
from app.services.historical_intelligence_provider import HistoricalIntelligenceProvider
from app.services.job_evidence_extractor import JobEvidenceExtractor
from app.services.opportunity_deduplication import OpportunityDeduplicationService
from app.services.opportunity_intake_normalizer import OpportunityIntakeNormalizer
from app.services.opportunity_pipeline import EvaluatedOpportunity, OpportunityPipelineService
from app.services.opportunity_recommendation import OpportunityRecommendationService
from app.services.opportunity_scoring import OpportunityScoringService
from app.services.source_adapter import SourceAdapter


class OpportunityIntakeCoordinator:
    """
    End-to-end orchestration service connecting source adapters, normalization,
    deduplication, evidence extraction, scope evaluation, semantic assessment,
    scoring, recommendation, adaptive prioritization, and daily queue selection.
    Contains orchestration logic only; does NOT modify or duplicate decision-making rules.
    """

    def __init__(
        self,
        normalizer: OpportunityIntakeNormalizer | None = None,
        deduplication_service: OpportunityDeduplicationService | None = None,
        evidence_extractor: JobEvidenceExtractor | None = None,
        scope_evaluator: DeterministicApplicationScopeEvaluator | None = None,
        ai_semantic_service: AISemanticIntelligenceService | None = None,
        scoring_service: OpportunityScoringService | None = None,
        recommendation_service: OpportunityRecommendationService | None = None,
        prioritizer: AdaptiveOpportunityPrioritizer | None = None,
        pipeline_service: OpportunityPipelineService | None = None,
        document_persistence: DocumentPersistenceService | None = None,
    ) -> None:
        self._normalizer = normalizer or OpportunityIntakeNormalizer()
        self._deduplication_service = deduplication_service or OpportunityDeduplicationService()
        self._evidence_extractor = evidence_extractor or JobEvidenceExtractor()
        self._scope_evaluator = scope_evaluator or DeterministicApplicationScopeEvaluator()
        self._ai_semantic_service = ai_semantic_service
        self._scoring_service = scoring_service or OpportunityScoringService()
        self._recommendation_service = recommendation_service or OpportunityRecommendationService()
        self._prioritizer = prioritizer or AdaptiveOpportunityPrioritizer()
        self._pipeline_service = pipeline_service or OpportunityPipelineService()
        self._doc_persistence = document_persistence

    def process_payload(
        self,
        payload: SourceOpportunityPayload,
        scope: ApplicationScope,
        existing_identities: list[OpportunityIdentity] | None = None,
        intelligence_provider: HistoricalIntelligenceProvider | None = None,
        persist: bool = False,
    ) -> tuple[OrchestratedIntakeResult, EvaluatedOpportunity | None]:
        """
        Process a single incoming opportunity payload through the complete pipeline.
        Returns the audit result and optional EvaluatedOpportunity if queue-eligible.
        """
        now = datetime.now(timezone.utc)
        identities_list = existing_identities if existing_identities is not None else []

        # -------------------------------------------------------------
        # STEP 1: Normalize Payload
        # -------------------------------------------------------------
        intake_res = self._normalizer.normalize(payload)

        if intake_res.status == IntakeStatus.INVALID:
            result = OrchestratedIntakeResult(
                source_name=payload.source_name,
                source_type=payload.source_type,
                intake_status=IntakeStatus.INVALID,
                deduplication_status=DeduplicationStatus.NEW,
                identity_match_type=IdentityMatchType.NONE,
                external_id=payload.external_id,
                source_url=payload.source_url,
                errors=intake_res.validation_errors,
                assessed_at=now,
            )
            return result, None

        normalized = intake_res.normalized_opportunity
        assert normalized is not None

        # -------------------------------------------------------------
        # STEP 2: Evaluate Deduplication & Canonical Identity
        # -------------------------------------------------------------
        dedup_decision = self._deduplication_service.evaluate(normalized, identities_list)

        # CRITICAL SHORT-CIRCUIT: Duplicate Ingestion Terminates Downstream Work
        if dedup_decision.status == DeduplicationStatus.DUPLICATE:
            result = OrchestratedIntakeResult(
                source_name=normalized.source_name,
                source_type=normalized.source_type,
                intake_status=intake_res.status,
                deduplication_status=DeduplicationStatus.DUPLICATE,
                identity_match_type=dedup_decision.match_type,
                external_id=normalized.external_id,
                source_url=normalized.source_url,
                document_id=normalized.id,
                canonical_opportunity_id=dedup_decision.canonical_opportunity_id,
                queue_eligible=False,
                warnings=tuple([f"Duplicate ignored: {dedup_decision.reason}"]),
                assessed_at=now,
            )
            return result, None

        # Manage Identity Registry
        canonical_id = dedup_decision.canonical_opportunity_id
        if dedup_decision.status in (DeduplicationStatus.NEW, DeduplicationStatus.MERGE_CANDIDATE):
            new_identity = self._deduplication_service.build_identity(normalized, canonical_opportunity_id=canonical_id)
            identities_list.append(new_identity)
        elif dedup_decision.status == DeduplicationStatus.UPDATE:
            # Update identity record in place
            updated_identity = self._deduplication_service.build_identity(normalized, canonical_opportunity_id=canonical_id)
            for i, id_rec in enumerate(identities_list):
                if (
                    id_rec.source_name == normalized.source_name
                    and id_rec.external_id
                    and id_rec.external_id == normalized.external_id
                ):
                    identities_list[i] = updated_identity
                    break
            else:
                identities_list.append(updated_identity)

        # -------------------------------------------------------------
        # STEP 3: RawDocument Bridge & Persistence
        # -------------------------------------------------------------
        raw_doc = normalized.to_raw_document()
        if persist and self._doc_persistence is not None:
            try:
                self._doc_persistence.persist_document(raw_doc, [])
            except Exception:
                pass  # Persistence error does not halt deterministic in-memory evaluation

        # -------------------------------------------------------------
        # STEP 4: Evidence Extraction
        # -------------------------------------------------------------
        extracted_evidence = self._evidence_extractor.extract(raw_doc)

        # -------------------------------------------------------------
        # STEP 5: ApplicationScope Hard-Constraint Evaluation
        # -------------------------------------------------------------
        eval_res = self._scope_evaluator.evaluate(scope, extracted_evidence)

        # -------------------------------------------------------------
        # STEP 6: AI Semantic Intelligence Assessment
        # -------------------------------------------------------------
        semantic_assessments = ()
        if self._ai_semantic_service is not None:
            semantic_report = self._ai_semantic_service.assess(scope, extracted_evidence)
            semantic_assessments = semantic_report.assessments

        # -------------------------------------------------------------
        # STEP 7: Opportunity Scoring
        # -------------------------------------------------------------
        score_res = self._scoring_service.score(
            scope=scope,
            deterministic_result=eval_res,
            semantic_assessments=semantic_assessments,
            evidence=extracted_evidence,
        )

        # -------------------------------------------------------------
        # STEP 8: Recommendation
        # -------------------------------------------------------------
        rec_res = self._recommendation_service.recommend(
            scope=scope,
            deterministic_result=eval_res,
            score_result=score_res,
            evidence=extracted_evidence,
        )

        # -------------------------------------------------------------
        # STEP 9: Adaptive Historical Prioritization
        # -------------------------------------------------------------
        work_arrangement = self._extract_work_arrangement(extracted_evidence)
        adaptive_score: float | None = None

        if intelligence_provider is not None:
            adaptive_assessment = self._prioritizer.assess_opportunity(
                document_id=raw_doc.id,
                score_result=score_res,
                recommendation_result=rec_res,
                work_arrangement=work_arrangement,
                source=payload.source_type,
                intelligence_provider=intelligence_provider,
            )
            adaptive_score = adaptive_assessment.adaptive_score

        # -------------------------------------------------------------
        # STEP 10: Queue Eligibility & EvaluatedOpportunity Construction
        # -------------------------------------------------------------
        is_eligible = (
            eval_res.status != EvaluationStatus.DISQUALIFIED
            and rec_res.recommendation in (Recommendation.APPLY, Recommendation.REVIEW)
        )

        evaluated_opp: EvaluatedOpportunity | None = None
        if is_eligible:
            evaluated_opp = EvaluatedOpportunity(
                document_id=raw_doc.id,
                score_result=score_res,
                recommendation_result=rec_res,
                work_arrangement=work_arrangement,
                source=payload.source_type,
            )

        result = OrchestratedIntakeResult(
            source_name=normalized.source_name,
            source_type=normalized.source_type,
            intake_status=intake_res.status,
            deduplication_status=dedup_decision.status,
            identity_match_type=dedup_decision.match_type,
            external_id=normalized.external_id,
            source_url=normalized.source_url,
            document_id=raw_doc.id,
            canonical_opportunity_id=canonical_id,
            evidence_count=len(extracted_evidence),
            evaluation_status=eval_res.status,
            recommendation=rec_res.recommendation,
            opportunity_score=score_res.overall_score,
            adaptive_score=adaptive_score,
            queue_eligible=is_eligible,
            assessed_at=now,
        )

        return result, evaluated_opp

    def process_adapter(
        self,
        adapter: SourceAdapter,
        scope: ApplicationScope,
        since: datetime | None = None,
        limit: int | None = None,
        existing_identities: list[OpportunityIdentity] | None = None,
        intelligence_provider: HistoricalIntelligenceProvider | None = None,
        select_daily_queue: bool = True,
        persist: bool = False,
    ) -> IntakePipelineBatchSummary:
        """
        Execute batch ingestion from a SourceAdapter through the complete pipeline with error isolation.
        """
        start_time = time.perf_counter()
        identities_list = existing_identities if existing_identities is not None else []
        results: list[OrchestratedIntakeResult] = []
        eligible_opps: list[EvaluatedOpportunity] = []

        try:
            adapter_result = adapter.fetch_with_result(since=since, limit=limit)
        except Exception as exc:
            duration = (time.perf_counter() - start_time) * 1000.0
            error_result = OrchestratedIntakeResult(
                source_name=adapter.source_name,
                source_type=adapter.source_type,
                intake_status=IntakeStatus.SOURCE_UNAVAILABLE,
                deduplication_status=DeduplicationStatus.NEW,
                identity_match_type=IdentityMatchType.NONE,
                errors=(f"Adapter fetch failed: {exc}",),
            )
            return IntakePipelineBatchSummary.create(
                results=(error_result,),
                daily_queue=None,
                duration_ms=duration,
            )

        # Include any adapter-level item errors
        for err in adapter_result.errors:
            results.append(
                OrchestratedIntakeResult(
                    source_name=adapter.source_name,
                    source_type=adapter.source_type,
                    intake_status=IntakeStatus.INVALID,
                    deduplication_status=DeduplicationStatus.NEW,
                    identity_match_type=IdentityMatchType.NONE,
                    errors=(err,),
                )
            )

        for payload in adapter_result.payloads:
            try:
                res, eval_opp = self.process_payload(
                    payload=payload,
                    scope=scope,
                    existing_identities=identities_list,
                    intelligence_provider=intelligence_provider,
                    persist=persist,
                )
                results.append(res)
                if eval_opp is not None:
                    eligible_opps.append(eval_opp)
            except Exception as exc:
                # Error isolation: a failure on one item does not crash the batch
                err_res = OrchestratedIntakeResult(
                    source_name=payload.source_name,
                    source_type=payload.source_type,
                    intake_status=IntakeStatus.INVALID,
                    deduplication_status=DeduplicationStatus.NEW,
                    identity_match_type=IdentityMatchType.NONE,
                    external_id=payload.external_id,
                    source_url=payload.source_url,
                    errors=(f"Unhandled item processing error: {exc}",),
                )
                results.append(err_res)

        daily_queue = None
        if select_daily_queue and eligible_opps:
            daily_queue = self._pipeline_service.select_daily_queue(
                scope=scope,
                opportunities=eligible_opps,
                prioritizer=self._prioritizer,
                intelligence_provider=intelligence_provider,
            )

        duration = (time.perf_counter() - start_time) * 1000.0
        return IntakePipelineBatchSummary.create(
            results=tuple(results),
            daily_queue=daily_queue,
            duration_ms=duration,
        )

    @staticmethod
    def _extract_work_arrangement(evidence: Sequence[Evidence]) -> WorkArrangement | None:
        """Extract WorkArrangement enum from evidence facts if present."""
        for ev in evidence:
            if ev.category in (EvidenceCategory.EMPLOYMENT_TYPE, EvidenceCategory.REMOTE_POLICY):
                val = ev.value.lower()
                if "contract" in val:
                    return WorkArrangement.CONTRACT
                elif "permanent" in val or "full-time" in val or "full time" in val:
                    return WorkArrangement.PERMANENT
                elif "freelance" in val:
                    return WorkArrangement.FREELANCE
                elif "temporary" in val or "temp" in val:
                    return WorkArrangement.TEMPORARY
        return None
