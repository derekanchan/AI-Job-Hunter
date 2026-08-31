from __future__ import annotations

import re

from app.domain.evidence import Evidence, EvidenceCategory
from app.domain.raw_document import RawDocument


class JobEvidenceExtractor:
    """
    Deterministic first-pass extractor for job postings.

    This version deliberately uses rules rather than an LLM.
    Gemini will replace/extend these rules later.
    """

    def extract(self, document: RawDocument) -> list[Evidence]:
        evidence: list[Evidence] = []

        evidence.extend(self._extract_job_title(document))
        evidence.extend(self._extract_technologies(document))
        evidence.extend(self._extract_marketing_capabilities(document))
        evidence.extend(self._extract_remote_policy(document))

        return evidence

    def _extract_job_title(
        self,
        document: RawDocument,
    ) -> list[Evidence]:

        lines = [
            line.strip()
            for line in document.raw_content.splitlines()
            if line.strip()
        ]

        if not lines:
            return []

        first_line = lines[0]

        title_patterns = (
            r"^(?:job title|position|role)\s*:\s*(.+)$",
        )

        for pattern in title_patterns:
            match = re.match(
                pattern,
                first_line,
                flags=re.IGNORECASE,
            )

            if match:
                title = match.group(1).strip()

                return [
                    Evidence(
                        category=EvidenceCategory.JOB_TITLE,
                        value=title,
                        supporting_text=first_line,
                        source_document_id=document.id,
                        extracted_by="JobEvidenceExtractor",
                    )
                ]

        return []

    def _extract_technologies(
        self,
        document: RawDocument,
    ) -> list[Evidence]:

        technology_names = (
            "Python",
            "FastAPI",
            "n8n",
            "Next.js",
            "Supabase",
            "Docker",
            "Playwright",
            "HTML",
            "CSS",
            "JavaScript",
            "WordPress",
        )

        evidence: list[Evidence] = []

        for technology in technology_names:

            match = re.search(
                rf"\b{re.escape(technology)}\b",
                document.raw_content,
                flags=re.IGNORECASE,
            )

            if not match:
                continue

            supporting_text = self._find_supporting_line(
                document.raw_content,
                match.start(),
            )

            evidence.append(
                Evidence(
                    category=EvidenceCategory.TECHNOLOGY,
                    value=technology,
                    supporting_text=supporting_text,
                    source_document_id=document.id,
                    extracted_by="JobEvidenceExtractor",
                )
            )

        return evidence

    def _extract_marketing_capabilities(
        self,
        document: RawDocument,
    ) -> list[Evidence]:
        """
        Extract deterministic evidence for digital marketing, SEO, AI marketing,
        marketing automation, content strategy, and copywriting.
        """
        capability_patterns: list[tuple[str, str]] = [
            ("Digital Marketing", r"\b(?:digital\s+marketing|performance\s+marketing|growth\s+marketing|online\s+marketing|digital\s+strategy)\b"),
            ("SEO", r"\b(?:seo|search\s+engine\s+optimization|technical\s+seo|on-page\s+seo|search\s+strategy|organic\s+search|geo|generative\s+engine\s+optimization|generative\s+search\s+optimization|ai\s+search\s+optimization|aeo|answer\s+engine\s+optimization)\b"),
            ("AI Marketing", r"\b(?:ai\s+marketing|generative\s+ai\s+marketing|ai\s+content|ai-assisted\s+marketing|marketing\s+ai)\b"),
            ("Marketing Automation", r"\b(?:marketing\s+automation|workflow\s+automation|ai\s+workflows|automation\s+workflows|crm\s+automation|lead\s+automation|campaign\s+automation|martech|marketing\s+technology|martech\s+automation)\b"),
            ("WordPress", r"\b(?:wordpress|cms|wordpress\s+management|wordpress\s+seo|wordpress\s+content)\b"),
            ("Content Strategy", r"\b(?:content\s+strategy|content\s+marketing|editorial\s+strategy|content\s+operations)\b"),
            ("Copywriting", r"\b(?:copywriting|conversion\s+copy|website\s+copy|landing\s+page\s+copy|ad\s+copy)\b"),
            ("AI-Assisted Marketing Operations", r"\b(?:marketing\s+operations|marketing\s+ops|ai\s+operations|ai-assisted\s+marketing\s+operations)\b"),
        ]

        evidence: list[Evidence] = []
        seen_caps: set[str] = set()

        for cap_name, pattern in capability_patterns:
            if cap_name in seen_caps:
                continue
            match = re.search(pattern, document.raw_content, flags=re.IGNORECASE)
            if match:
                seen_caps.add(cap_name)
                supporting_text = self._find_supporting_line(
                    document.raw_content,
                    match.start(),
                )
                evidence.append(
                    Evidence(
                        category=EvidenceCategory.SKILL,
                        value=cap_name,
                        supporting_text=supporting_text,
                        source_document_id=document.id,
                        extracted_by="JobEvidenceExtractor",
                    )
                )

        return evidence

    def _extract_remote_policy(
        self,
        document: RawDocument,
    ) -> list[Evidence]:

        patterns = (
            r"\bremote\b",
            r"\bfully remote\b",
            r"\bremote position\b",
            r"\bwork from home\b",
        )

        for pattern in patterns:

            match = re.search(
                pattern,
                document.raw_content,
                flags=re.IGNORECASE,
            )

            if not match:
                continue

            supporting_text = self._find_supporting_line(
                document.raw_content,
                match.start(),
            )

            return [
                Evidence(
                    category=EvidenceCategory.REMOTE_POLICY,
                    value="Remote",
                    supporting_text=supporting_text,
                    source_document_id=document.id,
                    extracted_by="JobEvidenceExtractor",
                )
            ]

        return []

    @staticmethod
    def _find_supporting_line(
        content: str,
        position: int,
    ) -> str:

        line_start = content.rfind("\n", 0, position) + 1
        line_end = content.find("\n", position)

        if line_end == -1:
            line_end = len(content)

        return content[line_start:line_end].strip()