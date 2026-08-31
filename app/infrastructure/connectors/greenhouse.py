from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from typing import Any, Mapping, Sequence
from urllib.parse import urlencode

from app.infrastructure.connectors.base import (
    ConnectorFetchResult,
    ConnectorRequest,
    ConnectorStatus,
    ExternalConnectorProtocol,
)
from app.infrastructure.connectors.exceptions import ConnectorError, ConnectorPayloadError
from app.infrastructure.connectors.http_transport import HttpTransport
from app.infrastructure.security.credentials import CredentialProviderProtocol


class GreenhouseConnector:
    """
    Concrete connector for Greenhouse Job Board API.
    Endpoint format: https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs?content=true
    Deterministic, complies with ExternalConnectorProtocol, reuses HttpTransport.
    """

    def __init__(
        self,
        board_token: str,
        transport: HttpTransport,
        credential_provider: CredentialProviderProtocol | None = None,
        api_key_secret_name: str | None = None,
        base_url: str = "https://boards-api.greenhouse.io/v1/boards",
    ) -> None:
        if not board_token or not str(board_token).strip():
            raise ValueError("board_token must be a non-empty string.")
        self._board_token = str(board_token).strip()
        self._transport = transport
        self._credential_provider = credential_provider
        self._secret_name = api_key_secret_name
        self._base_url = base_url.rstrip("/")

    @property
    def board_token(self) -> str:
        return self._board_token

    def fetch_raw(
        self,
        since: datetime | None = None,
        cursor: str | None = None,
        limit: int | None = None,
    ) -> ConnectorFetchResult:
        start_time = time.perf_counter()
        now = datetime.now(timezone.utc)

        params: list[tuple[str, str]] = [("content", "true")]
        page_num = int(cursor) if cursor and cursor.isdigit() else 1
        if cursor:
            params.append(("page", str(page_num)))
        if limit is not None and limit > 0:
            params.append(("per_page", str(limit)))

        url = f"{self._base_url}/{self._board_token}/jobs?{urlencode(params)}"

        headers: list[tuple[str, str]] = [
            ("Accept", "application/json"),
            ("User-Agent", "AIJobHunterBot/1.0"),
        ]

        if self._credential_provider and self._secret_name:
            secret = self._credential_provider.resolve_secret(self._secret_name)
            if secret:
                headers.append(("Authorization", f"Bearer {secret}"))

        req = ConnectorRequest(
            url=url,
            method="GET",
            headers=tuple(headers),
            cursor=cursor,
            timeout=15.0,
        )

        try:
            resp = self._transport.execute(req)
            data: Any = resp.raw_data
            if not data and resp.body:
                try:
                    data = json.loads(resp.body)
                except Exception as exc:
                    raise ConnectorPayloadError(f"Failed to parse Greenhouse JSON response: {exc}") from exc

            # Greenhouse format: {"jobs": [...]} or list of jobs
            raw_jobs: list[Mapping[str, Any]] = []
            if isinstance(data, Mapping) and "jobs" in data:
                raw_jobs = list(data.get("jobs", []))
            elif isinstance(data, Sequence) and not isinstance(data, (str, bytes)):
                raw_jobs = list(data)
            else:
                raw_jobs = []

            # Map greenhouse fields into standard dictionary keys
            parsed_records: list[dict[str, Any]] = []
            for j in raw_jobs:
                if not isinstance(j, Mapping):
                    continue

                location_val = j.get("location")
                location_name = location_val.get("name") if isinstance(location_val, Mapping) else str(location_val or "")

                departments = j.get("departments") or []
                dept_names = [d.get("name") for d in departments if isinstance(d, Mapping) and d.get("name")]
                department_name = ", ".join(dept_names) if dept_names else None

                company_name = str(j.get("company") or self._board_token).strip()

                record: dict[str, Any] = {
                    "id": str(j.get("id") or "").strip(),
                    "title": j.get("title") or "",
                    "company": company_name,
                    "url": j.get("absolute_url") or "",
                    "content": j.get("content") or j.get("title") or "",
                    "location": location_name,
                    "department": department_name,
                    "updated_at": j.get("updated_at") or now.isoformat(),
                    "metadata": {
                        "greenhouse_id": j.get("id"),
                        "company": company_name,
                        "internal_job_id": j.get("internal_job_id"),
                        "requisition_id": j.get("requisition_id"),
                    },
                }
                parsed_records.append(record)

            next_cursor = None
            if limit and len(parsed_records) >= limit:
                next_cursor = str(page_num + 1)

            duration_ms = (time.perf_counter() - start_time) * 1000.0
            return ConnectorFetchResult(
                raw_records=tuple(parsed_records),
                status=ConnectorStatus.SUCCESS,
                next_cursor=next_cursor,
                duration_ms=duration_ms,
                retrieved_at=now,
            )
        except ConnectorError as exc:
            duration_ms = (time.perf_counter() - start_time) * 1000.0
            status = (
                ConnectorStatus.RATE_LIMITED
                if "rate limit" in str(exc).lower()
                else (ConnectorStatus.AUTH_FAILED if "auth" in str(exc).lower() else ConnectorStatus.UNAVAILABLE)
            )
            return ConnectorFetchResult(
                raw_records=(),
                status=status,
                errors=(str(exc),),
                duration_ms=duration_ms,
                retrieved_at=now,
            )
        except Exception as exc:
            duration_ms = (time.perf_counter() - start_time) * 1000.0
            return ConnectorFetchResult(
                raw_records=(),
                status=ConnectorStatus.UNAVAILABLE,
                errors=(f"Unexpected Greenhouse fetch error: {exc}",),
                duration_ms=duration_ms,
                retrieved_at=now,
            )
