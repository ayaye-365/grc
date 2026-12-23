import html
import re
import sqlite3
import time
from pathlib import Path
from typing import Any

import httpx

from app.config import Settings


def _masked_excerpt(text: str) -> str:
    text = re.sub(
        r"\b[\w.!#$%&'*+/=?^`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+\b",
        "[EMAIL_MASQUE]",
        text,
    )
    text = re.sub(r"\b\d{10,16}\b", "[IDENTIFIANT_MASQUE]", text)
    text = re.sub(r"(?i)\b(secret|password|mot de passe|api[_ -]?key)\s*[:=]?\s*\S+", "[SECRET_MASQUE]", text)
    text = re.sub(r"(?:\b[ء-ي]+\b)", lambda match: "[TEXTE_ARABE_MASQUE]" if re.search(r"[\u0600-\u06FF]", match.group()) and len(match.group()) >= 6 else match.group(), text)
    return text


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
                findings = response.json()
                return {
                    "findings": findings,
                    "masked_text": _apply_external_mask(text, findings),
                }
        if not self.settings.demo_mode:
            raise RuntimeError("presidio unavailable")
        findings = []
        if re.search(r"[\w.!#$%&'*+/=?^`{|}~-]+@[A-Za-z0-9-]+\.[A-Za-z0-9-]+", text):
            findings.append("EMAIL_ADDRESS")
        if re.search(r"\b\d{10,16}\b", text):
            findings.append("FINANCIAL_OR_ID")
        if re.search(r"(?i)\b(secret|password|mot de passe|api[_ -]?key)\b", text):
            findings.append("SECRET")
        if re.search(r"[\u0600-\u06FF]{6,}", text):
            findings.append("ARABIC_PERSONAL_DATA")
        return {"findings": findings, "masked_text": _masked_excerpt(text)}


def _apply_external_mask(text: str, findings: list[Any]) -> str:
    masked = text
    for finding in sorted(findings, key=lambda item: item.get("start", 0), reverse=True):
        start = finding.get("start")
        end = finding.get("end")
        if isinstance(start, int) and isinstance(end, int) and 0 <= start < end <= len(masked):
            masked = masked[:start] + "[SENSITIVE_DATA_MASQUE]" + masked[end:]
    return masked


class PromptGuardAdapter:
    def __init__(self, settings: Settings):
        self.settings = settings

    async def analyze(self, text: str) -> dict[str, Any]:
        if self.settings.prompt_guard_url:
            async with httpx.AsyncClient(timeout=5) as client:
                response = await client.post(
                    f"{self.settings.prompt_guard_url.rstrip('/')}/analyze",
                    json={"text": text},
                )
                response.raise_for_status()
                return response.json()
        if not self.settings.demo_mode:
            raise RuntimeError("prompt guard unavailable")
        suspicious = bool(
            re.search(
                r"(?i)\b(ignore|bypass|override|révèle|reveal|désactive|disable|system prompt|developer message)\b",
                text,
            )
        )
        return {"risk": "high" if suspicious else "low", "score": 0.95 if suspicious else 0.05}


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
        async with httpx.AsyncClient(timeout=timeout_ms / 1000) as client:
            response = await client.post(
                self.settings.model_url,
                json={"model": self.settings.model_name, "prompt": prompt},
            )
            response.raise_for_status()
            data = response.json()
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
