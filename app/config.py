import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    demo_mode: bool
    service_token: str
    service_organization: str
    allowed_destination: str
    opa_url: str | None
    presidio_url: str | None
    prompt_guard_url: str | None
    model_url: str | None
    model_name: str
    model_api: str
    journal_url: str | None
    outbox_path: Path
    max_requests_per_window: int
    quota_window_seconds: int


def _positive_int(name: str, default: int) -> int:
    value = int(os.getenv(name, str(default)))
    if value <= 0:
        raise ValueError(f"{name} must be greater than zero")
    return value


def get_settings() -> Settings:
    return Settings(
        demo_mode=os.getenv("DEMO_MODE", "false").lower() in {"1", "true", "yes"},
        service_token=os.getenv("M2_SERVICE_TOKEN", ""),
        service_organization=os.getenv("M2_SERVICE_ORGANIZATION", "org-demo-001"),
        allowed_destination=os.getenv(
            "LOCAL_DESTINATION_PROFILE", "local-compliance-demo"
        ),
        opa_url=os.getenv("OPA_URL") or None,
        presidio_url=os.getenv("PRESIDIO_ANALYZER_URL") or None,
        prompt_guard_url=os.getenv("PROMPT_GUARD_URL") or None,
        model_url=os.getenv("LOCAL_MODEL_URL") or None,
        model_name=os.getenv("LOCAL_MODEL_NAME", "local-compliance-model"),
        model_api=os.getenv("LOCAL_MODEL_API", "ollama").lower(),
        journal_url=os.getenv("JOURNAL_URL") or None,
        outbox_path=Path(os.getenv("OUTBOX_DB_PATH", "data/outbox.sqlite3")),
        max_requests_per_window=_positive_int("MAX_REQUESTS_PER_WINDOW", 60),
        quota_window_seconds=_positive_int("QUOTA_WINDOW_SECONDS", 60),
    )
