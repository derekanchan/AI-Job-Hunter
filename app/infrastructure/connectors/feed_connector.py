from __future__ import annotations

import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any, Mapping
from urllib.parse import urlparse

from app.infrastructure.connectors.base import (
    ConnectorFetchResult,
    ConnectorRequest,
    ConnectorStatus,
    ExternalConnectorProtocol,
)
from app.infrastructure.connectors.exceptions import ConnectorError, ConnectorPayloadError
from app.infrastructure.connectors.http_transport import HttpTransport
from app.infrastructure.security.credentials import CredentialProviderProtocol


def _clean_text(val: str | None) -> str:
    if not val:
        return ""
    return str(val).strip()


def _sanitize_link(link: str | None) -> str:
    if not link:
        return ""
    cleaned = str(link).strip()
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https"):
        return ""
    return cleaned


class RssFeedConnector:
    """
    Concrete connector for RSS 2.0 and Atom syndication feeds.
    Parses standard XML item and entry nodes into raw opportunity mappings.
    Deterministic, complies with ExternalConnectorProtocol, reuses HttpTransport.
    """

    def __init__(
        self,
        feed_url: str,
        transport: HttpTransport,
        credential_provider: CredentialProviderProtocol | None = None,
        secret_name: str | None = None,
    ) -> None:
        if not feed_url or not str(feed_url).strip():
            raise ValueError("feed_url must be a non-empty string.")
        self._feed_url = str(feed_url).strip()
        self._transport = transport
        self._credential_provider = credential_provider
        self._secret_name = secret_name

    @property
    def feed_url(self) -> str:
        return self._feed_url

    def fetch_raw(
        self,
        since: datetime | None = None,
        cursor: str | None = None,
        limit: int | None = None,
    ) -> ConnectorFetchResult:
        start_time = time.perf_counter()
        now = datetime.now(timezone.utc)

        headers: list[tuple[str, str]] = [
            ("Accept", "application/rss+xml, application/atom+xml, application/xml, text/xml"),
            ("User-Agent", "AIJobHunterBot/1.0"),
        ]

        if self._credential_provider and self._secret_name:
            secret = self._credential_provider.resolve_secret(self._secret_name)
            if secret:
                headers.append(("Authorization", f"Bearer {secret}"))

        req = ConnectorRequest(
            url=self._feed_url,
            method="GET",
            headers=tuple(headers),
            cursor=cursor,
            timeout=15.0,
        )

        try:
            resp = self._transport.execute(req)
            xml_text = resp.body
            if not xml_text:
                return ConnectorFetchResult(
                    raw_records=(),
                    status=ConnectorStatus.SUCCESS,
                    duration_ms=(time.perf_counter() - start_time) * 1000.0,
                    retrieved_at=now,
                )

            try:
                root = ET.fromstring(xml_text)
            except Exception as exc:
                raise ConnectorPayloadError(f"XML parse error in feed: {exc}") from exc

            records: list[dict[str, Any]] = []

            # Check if RSS 2.0: <rss><channel><item>...
            channel_items = root.findall("./channel/item")
            if channel_items:
                for idx, item in enumerate(channel_items):
                    title = _clean_text(item.findtext("title"))
                    link = _sanitize_link(item.findtext("link"))
                    guid = _clean_text(item.findtext("guid")) or link or f"item_{idx}"
                    pub_date = _clean_text(item.findtext("pubDate"))
                    desc = _clean_text(item.findtext("description")) or title
                    author = _clean_text(item.findtext("author"))
                    company = _clean_text(item.findtext("company")) or author or ""
                    category = _clean_text(item.findtext("category"))

                    rec: dict[str, Any] = {
                        "id": guid,
                        "title": title,
                        "company": company,
                        "url": link,
                        "content": desc,
                        "retrieved_at": now,
                        "metadata": {
                            "pubDate": pub_date,
                            "author": author,
                            "company": company,
                            "category": category,
                            "feed_format": "rss_2.0",
                        },
                    }
                    records.append(rec)
            else:
                # Check if Atom: <feed><entry>... (handle optional XML namespace)
                # Strip namespace tag prefix
                for child in root:
                    tag_name = child.tag.split("}")[-1] if "}" in child.tag else child.tag
                    if tag_name == "entry":
                        title = ""
                        link = ""
                        entry_id = ""
                        published = ""
                        content = ""
                        author = ""
                        company = ""

                        for sub in child:
                            sub_tag = sub.tag.split("}")[-1] if "}" in sub.tag else sub.tag
                            if sub_tag == "title":
                                title = _clean_text(sub.text)
                            elif sub_tag == "link":
                                link = _sanitize_link(sub.attrib.get("href") or sub.text)
                            elif sub_tag == "id":
                                entry_id = _clean_text(sub.text)
                            elif sub_tag in ("published", "updated"):
                                published = _clean_text(sub.text)
                            elif sub_tag in ("content", "summary"):
                                content = _clean_text(sub.text)
                            elif sub_tag == "author":
                                author = _clean_text(sub.findtext("name") or sub.text)
                            elif sub_tag == "company":
                                company = _clean_text(sub.text)

                        rec = {
                            "id": entry_id or link or f"atom_entry_{len(records)}",
                            "title": title,
                            "company": company or author,
                            "url": link,
                            "content": content or title,
                            "retrieved_at": now,
                            "metadata": {
                                "published": published,
                                "author": author,
                                "company": company or author,
                                "feed_format": "atom",
                            },
                        }
                        records.append(rec)

            if limit is not None and limit >= 0:
                records = records[:limit]

            duration_ms = (time.perf_counter() - start_time) * 1000.0
            return ConnectorFetchResult(
                raw_records=tuple(records),
                status=ConnectorStatus.SUCCESS,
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
                errors=(f"Unexpected feed connector error: {exc}",),
                duration_ms=duration_ms,
                retrieved_at=now,
            )
