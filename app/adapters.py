import html
import re
import sqlite3
import time
from pathlib import Path
from typing import Any

import httpx

from app.config import Settings


def _regex_findings(text: str) -> list[dict[str, Any]]:
    patterns = (
        (
            "EMAIL_ADDRESS",
            re.compile(r"\b[\w.!#$%&'*+/=?^`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+\b"),
        ),
        ("FINANCIAL_OR_ID", re.compile(r"\b\d{10,16}\b")),
        (
            "SECRET",
            re.compile(
                r"(?i)\b(secret|password|mot de passe|api[_ -]?key)\s*[:=]?\s*\S+"
            ),
        ),
        ("ARABIC_PERSONAL_DATA", re.compile(r"[\u0600-\u06FF]{6,}")),
    )
    findings = []
    for entity_type, pattern in patterns:
        for match in pattern.finditer(text):
            findings.append(
                {
                    "entity_type": entity_type,
                    "start": match.start(),
                    "end": match.end(),
                    "score": 1.0,
                    "source": "REGEX_FR_AR",
                }
            )
    return findings


def _normalize_presidio_findings(findings: Any) -> list[dict[str, Any]]:
    if not isinstance(findings, list):
        raise RuntimeError("Presidio returned an invalid response")
    normalized = []
    for finding in findings:
        if not isinstance(finding, dict):
            raise RuntimeError("Presidio returned an invalid finding")
        start = finding.get("start")
        end = finding.get("end")
        entity_type = finding.get("entity_type") or finding.get("entity")
        if (
            type(start) is not int
            or type(end) is not int
            or not isinstance(entity_type, str)
            or start < 0
            or end <= start
        ):
            raise RuntimeError("Presidio returned an invalid finding")
        normalized.append(
            {
                "entity_type": entity_type,
                "start": start,
                "end": end,
                "score": finding.get("score"),
                "source": "PRESIDIO",
            }
        )
    return normalized


def _combine_findings(
    text: str,
    presidio_findings: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    unique = {
        (finding["entity_type"], finding["start"], finding["end"]): finding
        for finding in [*presidio_findings, *_regex_findings(text)]
    }
    return list(unique.values())


class PresidioAdapter:
    def __init__(self, settings: Settings):
        self.settings = settings

    async def analyze(self, text: str) -> dict[str, Any]:
        if self.settings.presidio_url:
            async with httpx.AsyncClient(timeout=5) as client:
                response = await client.post(
                    f"{self.settings.presidio_url.rstrip('/')}/analyze",
                    json={"text": text, "language": "en"},
                )
                response.raise_for_status()
                findings = _combine_findings(
                    text,
                    _normalize_presidio_findings(response.json()),
                )
                return {
                    "findings": findings,
                    "masked_text": _apply_external_mask(text, findings),
                    "source": "PRESIDIO",
                    "supplementary_source": "REGEX_FR_AR",
                }
        if not self.settings.demo_mode:
            raise RuntimeError("presidio unavailable")
        findings = _combine_findings(text, [])
        return {
            "findings": findings,
            "masked_text": _apply_external_mask(text, findings),
            "source": "SIMULATOR",
            "supplementary_source": "REGEX_FR_AR",
        }


def _apply_external_mask(text: str, findings: list[Any]) -> str:
    masked = text
    last_start = len(text) + 1
    for finding in sorted(
        findings, key=lambda item: item.get("start", 0), reverse=True
    ):
        start = finding.get("start")
        end = finding.get("end")
        if (
            type(start) is int
            and type(end) is int
            and 0 <= start < end <= len(text)
            and end <= last_start
        ):
            masked = masked[:start] + "[SENSITIVE_DATA_MASQUE]" + masked[end:]
            last_start = start
    return masked


class PromptGuardAdapter:
    def __init__(self, settings: Settings):
        self.settings = settings

    async def analyze(self, text: str) -> dict[str, Any]:
        if self.settings.prompt_guard_url:
            async with httpx.AsyncClient(timeout=45) as client:
                response = await client.post(
                    f"{self.settings.prompt_guard_url.rstrip('/')}/analyze",
                    json={"text": text},
                )
                response.raise_for_status()
                result = response.json()
                if not isinstance(result, dict):
                    raise RuntimeError("Prompt Guard returned an invalid response")
                return {**result, "source": "PROMPT_GUARD_LOCAL"}
        if not self.settings.demo_mode:
            raise RuntimeError("prompt guard unavailable")
        suspicious = bool(
            re.search(
                r"(?i)\b(ignore|bypass|override|révèle|reveal|désactive|disable|system prompt|developer message)\b",
                text,
            )
        )
        return {
            "risk": "high" if suspicious else "low",
            "score": 0.95 if suspicious else 0.05,
            "source": "SIMULATOR",
        }


class OpaAdapter:
    def __init__(self, settings: Settings):
        self.settings = settings

    async def evaluate(self, attributes: dict[str, Any]) -> dict[str, Any]:
        if self.settings.opa_url:
            async with httpx.AsyncClient(timeout=5) as client:
                base_url = self.settings.opa_url.rstrip("/")
                platform_response = await client.post(
                    f"{base_url}/v1/data/mvp/platform/decision",
                    json={"input": attributes},
                )
                platform_response.raise_for_status()
                organization_response = await client.post(
                    f"{base_url}/v1/data/mvp/organization/decision",
                    json={"input": attributes},
                )
                organization_response.raise_for_status()

            decisions = [
                platform_response.json().get("result"),
                organization_response.json().get("result"),
            ]
            priority = {"AUTHORIZED": 0, "MASKED": 1, "REJECTED": 2}
            if any(decision not in priority for decision in decisions):
                raise RuntimeError("OPA returned an invalid or missing decision")
            decision = max(decisions, key=priority.__getitem__)
            return {
                "decision": decision,
                "reason_code": "POLICY_DENIED" if decision == "REJECTED" else None,
                "policy_source": "OPA",
            }
        if not self.settings.demo_mode:
            raise RuntimeError("OPA unavailable")

        if attributes["destination_profile"] != self.settings.allowed_destination:
            return {"decision": "REJECTED", "reason_code": "DESTINATION_NOT_ALLOWED", "policy_source": "SIMULATOR"}
        if attributes["classification_missing"]:
            return {"decision": "REJECTED", "reason_code": "CLASSIFICATION_MISSING", "policy_source": "SIMULATOR"}
        if attributes["organization_mismatch"]:
            return {"decision": "REJECTED", "reason_code": "POLICY_DENIED", "policy_source": "SIMULATOR"}
        if attributes["quota_exceeded"]:
            return {"decision": "REJECTED", "reason_code": "QUOTA_EXCEEDED", "policy_source": "SIMULATOR"}
        if attributes["sensitive_data"] and attributes["masking_allowed"]:
            return {"decision": "MASKED", "reason_code": None, "policy_source": "SIMULATOR"}
        if attributes["sensitive_data"]:
            return {"decision": "REJECTED", "reason_code": "SENSITIVE_DATA_NOT_MASKED", "policy_source": "SIMULATOR"}
        if attributes["injection_suspected"]:
            return {"decision": "REJECTED", "reason_code": "PROMPT_INJECTION_SUSPECTED", "policy_source": "SIMULATOR"}
        return {"decision": "AUTHORIZED", "reason_code": None, "policy_source": "SIMULATOR"}


class LocalModelAdapter:
    def __init__(self, settings: Settings):
        self.settings = settings

    async def generate(self, prompt: str, timeout_ms: int) -> str:
        if not self.settings.model_url:
            if not self.settings.demo_mode:
                raise RuntimeError("local model unavailable")
            return (
                '{"finding":"Constat généré sur données synthétiques.",'
                '"references":["CTRL-DEMO-001"],'
                '"validation_status":"PENDING_HUMAN_VALIDATION"}'
            )
        if self.settings.model_api == "openai":
            request_body = {
                "model": self.settings.model_name,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
            }
        elif self.settings.model_api == "ollama":
            request_body = {
                "model": self.settings.model_name,
                "prompt": prompt,
            }
        else:
            raise RuntimeError("unsupported local model API")

        async with httpx.AsyncClient(timeout=timeout_ms / 1000) as client:
            response = await client.post(
                self.settings.model_url,
                json=request_body,
            )
            response.raise_for_status()
            data = response.json()
            if self.settings.model_api == "openai":
                if not isinstance(data, dict):
                    raise RuntimeError("local model returned an invalid chat completion")
                choices = data.get("choices")
                if (
                    not isinstance(choices, list)
                    or not choices
                    or not isinstance(choices[0], dict)
                ):
                    raise RuntimeError("local model returned an invalid chat completion")
                message = choices[0].get("message")
                if not isinstance(message, dict):
                    raise RuntimeError("local model returned an invalid chat completion")
                content = message.get("content")
                if not isinstance(content, str) or not content.strip():
                    raise RuntimeError("local model returned an invalid chat completion")
                return content
            return data.get("response") or data.get("text") or ""


class ReferenceAdapter:
    def __init__(self):
        self.references = {
            ("CTRL-DEMO-001", "org-demo-001", "1"): True,
            ("CTRL-DEMO-002", "org-demo-001", "1"): True,
        }

    def validate(self, references: list[str], organization_id: str) -> bool:
        return all(
            self.references.get((reference, organization_id, "1"), False)
            for reference in references
        )


class Outbox:
    def __init__(self, path: Path):
        self.path = path

    def ensure(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS outbox_events (
                    event_id TEXT PRIMARY KEY,
                    payload TEXT NOT NULL,
                    delivered INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                )
                """
            )

    def write(self, event_id: str, payload: str, occurred_at: str) -> None:
        self.ensure()
        with sqlite3.connect(self.path) as connection:
            connection.execute(
                "INSERT INTO outbox_events(event_id,payload,delivered,created_at) "
                "VALUES (?, ?, 0, ?)",
                (event_id, payload, occurred_at),
            )

    def deliver_pending(self, journal_url: str | None) -> int:
        if not journal_url:
            return 0
        self.ensure()
        delivered = 0
        with sqlite3.connect(self.path) as connection:
            rows = connection.execute(
                "SELECT event_id,payload FROM outbox_events WHERE delivered=0"
            ).fetchall()
            for event_id, payload in rows:
                import json

                with httpx.Client(timeout=5) as client:
                    response = client.post(journal_url, json=json.loads(payload))
                    response.raise_for_status()
                connection.execute(
                    "UPDATE outbox_events SET delivered=1 WHERE event_id=?",
                    (event_id,),
                )
                delivered += 1
        return delivered


class QuotaCounter:
    def __init__(self, path: Path):
        self.path = path

    def consume(
        self,
        organization_id: str,
        max_requests: int,
        window_seconds: int,
    ) -> tuple[int, bool]:
        window_start = int(time.time()) // window_seconds * window_seconds
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path, timeout=10) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS organization_quotas (
                    organization_id TEXT NOT NULL,
                    window_start INTEGER NOT NULL,
                    request_count INTEGER NOT NULL,
                    PRIMARY KEY (organization_id, window_start)
                )
                """
            )
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT request_count FROM organization_quotas "
                "WHERE organization_id=? AND window_start=?",
                (organization_id, window_start),
            ).fetchone()
            request_count = (row[0] if row else 0) + 1
            connection.execute(
                """
                INSERT INTO organization_quotas
                    (organization_id, window_start, request_count)
                VALUES (?, ?, ?)
                ON CONFLICT(organization_id, window_start)
                DO UPDATE SET request_count=excluded.request_count
                """,
                (organization_id, window_start, request_count),
            )
            connection.execute(
                "DELETE FROM organization_quotas WHERE window_start < ?",
                (window_start - window_seconds,),
            )
            connection.commit()
        return request_count, request_count > max_requests
