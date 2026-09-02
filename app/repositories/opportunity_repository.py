from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from supabase import Client

from app.core.database import get_supabase_client
from app.domain.opportunity import Opportunity, PipelineStatus
from app.domain.opportunity_recommendation import Recommendation
from app.domain.opportunity_score import PriorityTier
from app.repositories.exceptions import RepositoryError


class OpportunityRepository:
    """Repository for persisting and retrieving Opportunity domain entities."""

    def __init__(self, client: Client | None = None) -> None:
        self._client = client if client is not None else get_supabase_client()

    def save(self, opportunity: Opportunity) -> Opportunity:
        """
        Persist an Opportunity record into the database.
        """
        payload = self._entity_to_payload(opportunity)
        try:
            response = self._client.table("opportunities").insert(payload).execute()
            if not response.data:
                raise RepositoryError("Failed to save Opportunity: empty response from database")
            return self._row_to_entity(response.data[0])
        except RepositoryError:
            raise
        except Exception as exc:
            raise RepositoryError(f"Database error while saving Opportunity: {exc}") from exc

    def get_by_id(self, opportunity_id: UUID | str) -> Opportunity | None:
        """
        Retrieve an Opportunity by its unique identifier.
        """
        id_str = str(opportunity_id)
        try:
            response = (
                self._client.table("opportunities")
                .select("*")
                .eq("id", id_str)
                .execute()
            )
            if not response.data:
                return None
            return self._row_to_entity(response.data[0])
        except Exception as exc:
            raise RepositoryError(
                f"Database error while retrieving Opportunity with id '{id_str}': {exc}"
            ) from exc

    def get_by_source_document_id(self, source_document_id: UUID | str) -> list[Opportunity]:
        """
        Retrieve all Opportunity records associated with a given RawDocument.
        """
        doc_id_str = str(source_document_id)
        try:
            response = (
                self._client.table("opportunities")
                .select("*")
                .eq("source_document_id", doc_id_str)
                .execute()
            )
            if not response.data:
                return []
            return [self._row_to_entity(row) for row in response.data]
        except Exception as exc:
            raise RepositoryError(
                f"Database error while retrieving Opportunities for document '{doc_id_str}': {exc}"
            ) from exc

    def get_daily_opportunities(
        self,
        status: PipelineStatus | str | None = None,
    ) -> list[Opportunity]:
        """
        Retrieve opportunities selected for the daily queue, ordered by queue_position.
        Optionally filter by PipelineStatus.
        """
        try:
            query = self._client.table("opportunities").select("*").not_.is_("queue_position", "null")
            if status is not None:
                status_val = status.value if isinstance(status, PipelineStatus) else str(status)
                query = query.eq("status", status_val)
            response = query.order("queue_position").execute()
            if not response.data:
                return []
            return [self._row_to_entity(row) for row in response.data]
        except Exception as exc:
            raise RepositoryError(
                f"Database error while retrieving daily opportunities: {exc}"
            ) from exc

    def count_opportunities(self) -> int:
        """
        Retrieve total count of opportunities in the database without fetching evidence records.
        Uses PostgREST exact head count for minimal network and memory overhead.
        """
        if not hasattr(self, "_client") or self._client is None:
            return len(self.get_daily_opportunities())
        try:
            response = self._client.table("opportunities").select("id", count="exact", head=True).execute()
            return response.count if response.count is not None else 0
        except Exception as exc:
            raise RepositoryError(f"Database error while counting opportunities: {exc}") from exc

    def get_active_opportunities(self) -> list[Opportunity]:
        """
        Retrieve all active/in-flight opportunities (QUEUED, EVALUATED, DISCOVERED)
        regardless of whether queue_position has been assigned yet.
        """
        if not hasattr(self, "_client") or self._client is None:
            return self.get_daily_opportunities()
        try:
            query = (
                self._client.table("opportunities")
                .select("*")
                .in_("status", ["queued", "evaluated", "discovered"])
            )
            response = query.order("queue_position", nullsfirst=False).execute()
            if not response.data:
                return []
            return [self._row_to_entity(row) for row in response.data]
        except Exception as exc:
            raise RepositoryError(
                f"Database error while retrieving active opportunities: {exc}"
            ) from exc

    def update_pipeline_status(
        self,
        opportunity_id: UUID | str,
        status: PipelineStatus,
    ) -> Opportunity | None:
        """
        Update the pipeline lifecycle status of an Opportunity.
        """
        id_str = str(opportunity_id)
        payload = {
            "status": status.value,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        try:
            response = (
                self._client.table("opportunities")
                .update(payload)
                .eq("id", id_str)
                .execute()
            )
            if not response.data:
                return None
            return self._row_to_entity(response.data[0])
        except Exception as exc:
            raise RepositoryError(
                f"Database error while updating status for Opportunity '{id_str}': {exc}"
            ) from exc

    def update_queue_state(
        self,
        opportunity_id: UUID | str,
        queue_position: int | None,
        selected_at: datetime | None,
        status: PipelineStatus = PipelineStatus.QUEUED,
    ) -> Opportunity | None:
        """
        Update the daily queue position and selection timestamp for an Opportunity.
        """
        id_str = str(opportunity_id)
        payload: dict[str, Any] = {
            "queue_position": queue_position,
            "selected_at": selected_at.isoformat() if selected_at else None,
            "status": status.value,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        try:
            response = (
                self._client.table("opportunities")
                .update(payload)
                .eq("id", id_str)
                .execute()
            )
            if not response.data:
                return None
            return self._row_to_entity(response.data[0])
        except Exception as exc:
            raise RepositoryError(
                f"Database error while updating queue state for Opportunity '{id_str}': {exc}"
            ) from exc

    @staticmethod
    def _entity_to_payload(opportunity: Opportunity) -> dict[str, Any]:
        """Convert an Opportunity domain entity into a database dictionary payload."""
        return {
            "id": str(opportunity.id),
            "source_document_id": str(opportunity.source_document_id),
            "status": opportunity.status.value,
            "recommendation": opportunity.recommendation.value,
            "opportunity_score": float(opportunity.opportunity_score),
            "priority": opportunity.priority.value,
            "recommendation_confidence": float(opportunity.recommendation_confidence),
            "evaluated_at": opportunity.evaluated_at.isoformat(),
            "selected_at": opportunity.selected_at.isoformat() if opportunity.selected_at else None,
            "queue_position": opportunity.queue_position,
            "created_at": opportunity.created_at.isoformat(),
            "updated_at": opportunity.updated_at.isoformat(),
        }

    @staticmethod
    def _row_to_entity(row: dict[str, Any]) -> Opportunity:
        """Convert a database record row into an Opportunity domain entity."""
        def parse_dt(val: Any) -> datetime | None:
            if val is None:
                return None
            if isinstance(val, str):
                return datetime.fromisoformat(val.replace("Z", "+00:00"))
            return val

        return Opportunity(
            id=UUID(row["id"]),
            source_document_id=UUID(row["source_document_id"]),
            status=PipelineStatus(row["status"]),
            recommendation=Recommendation(row["recommendation"]),
            opportunity_score=float(row["opportunity_score"]),
            priority=PriorityTier(row["priority"]),
            recommendation_confidence=float(row.get("recommendation_confidence", 1.0)),
            evaluated_at=parse_dt(row["evaluated_at"]) or datetime.now(timezone.utc),
            selected_at=parse_dt(row.get("selected_at")),
            queue_position=row.get("queue_position"),
            created_at=parse_dt(row["created_at"]) or datetime.now(timezone.utc),
            updated_at=parse_dt(row["updated_at"]) or datetime.now(timezone.utc),
        )
