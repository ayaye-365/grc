from fastapi import FastAPI, Header, Depends, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.auth import ServiceIdentity, authenticate
from app.config import get_settings
from app.models import GatewayRequest
from app.pipeline import Pipeline


app = FastAPI(
    title="MVP Passerelle IA",
    version="1.0",
)
settings = get_settings()
pipeline = Pipeline(settings)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    return JSONResponse(status_code=400, content={"detail": "corps mal formé"})


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/v1/requests")
async def submit_request(
    body: GatewayRequest,
    authorization: str | None = Header(default=None),
    x_correlation_id: str | None = Header(default=None),
):
    identity = await authenticate(settings, authorization)
    if body.caller_module != identity.module:
        raise HTTPException(status_code=403, detail="access forbidden")
    if body.organization_id != identity.organization_id:
        raise HTTPException(status_code=403, detail="access forbidden")
    return await pipeline.run(body, identity, x_correlation_id)
