from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Evidence(BaseModel):
    evidence_id: str = Field(min_length=1, max_length=128)
    document_version: str = Field(min_length=1, max_length=64)
    excerpt: str = Field(min_length=1, max_length=50000)
    classification: str = Field(min_length=1, max_length=128)


class RequestInput(BaseModel):
    instruction: str = Field(min_length=1, max_length=10000)
    control_id: str = Field(min_length=1, max_length=128)


class GatewayRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    schema_version: Literal["1.0"]
    request_id: str = Field(min_length=1, max_length=128)
    correlation_id: str = Field(min_length=1, max_length=128)
    caller_module: Literal["M2"]
    organization_id: str = Field(min_length=1, max_length=128)
    use_case: Literal["compliance.analysis"]
    mode: Literal["sync"]
    prompt_template_id: str = Field(min_length=1, max_length=128)
    prompt_version: str = Field(min_length=1, max_length=64)
    input: RequestInput
    evidence: list[Evidence] = Field(min_length=1, max_length=20)
    destination_profile: str = Field(min_length=1, max_length=128)
    response_schema: Literal["compliance-finding-v1"]
    timeout_ms: int = Field(default=30000, ge=100, le=120000)

    @model_validator(mode="before")
    @classmethod
    def reject_provider_configuration(cls, value: Any) -> Any:
        forbidden_keys = {
            "apikey",
            "baseurl",
            "endpoint",
            "endpointurl",
            "modelurl",
            "providerapikey",
            "providerendpoint",
            "providerurl",
            "secret",
            "secretkey",
            "systemprompt",
            "token",
            "url",
        }

        def validate_fields(candidate: Any) -> None:
            if isinstance(candidate, dict):
                for key, nested_value in candidate.items():
                    normalized_key = "".join(
                        character.lower()
                        for character in str(key)
                        if character.isalnum()
                    )
                    if normalized_key in forbidden_keys:
                        raise ValueError(
                            "provider endpoints and credentials are not accepted"
                        )
                    validate_fields(nested_value)
            elif isinstance(candidate, list):
                for nested_value in candidate:
                    validate_fields(nested_value)

        validate_fields(value)
        return value

    @field_validator("correlation_id")
    @classmethod
    def correlation_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("correlation_id must not be blank")
        return value


class DecisionResponse(BaseModel):
    schema_version: str = "1.0"
    request_id: str
    correlation_id: str
    decision: Literal["AUTHORIZED", "MASKED", "REJECTED"]
    reason_code: str | None
    user_message: str
    content: dict[str, Any] | None
    references_status: str
    metrics_status: str = "NOT_REQUIRED"
    model_used: dict[str, str] | None
    policy_versions: dict[str, str]
    masking_applied: bool
    trace: dict[str, str]
    duration_ms: int
