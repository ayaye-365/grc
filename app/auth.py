from dataclasses import dataclass

from fastapi import HTTPException, Header

from app.config import Settings


@dataclass(frozen=True)
class ServiceIdentity:
    module: str
    organization_id: str


async def authenticate(
    settings: Settings,
    authorization: str | None = Header(default=None),
) -> ServiceIdentity:
    if not settings.service_token:
        raise HTTPException(status_code=503, detail="identity service unavailable")
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="authentication failed")
    token = authorization[7:].strip()
    if token != settings.service_token:
        raise HTTPException(status_code=401, detail="authentication failed")
    return ServiceIdentity(
        module="M2",
        organization_id=settings.service_organization,
    )
