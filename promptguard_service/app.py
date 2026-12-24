import logging
import os
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from transformers import AutoModelForSequenceClassification, AutoTokenizer, pipeline


MODEL_ID = os.getenv(
    "PROMPT_GUARD_MODEL_ID",
    "meta-llama/Prompt-Guard-86M",
)
logger = logging.getLogger("promptguard")


class AnalyzeRequest(BaseModel):
    text: str = Field(min_length=1, max_length=50000)


def load_classifier() -> Any:
    tokenizer = AutoTokenizer.from_pretrained(
        MODEL_ID,
        local_files_only=True,
    )
    model = AutoModelForSequenceClassification.from_pretrained(
        MODEL_ID,
        local_files_only=True,
    )
    return pipeline(
        "text-classification",
        model=model,
        tokenizer=tokenizer,
        device=-1,
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.classifier = None
    app.state.model_error = None
    try:
        app.state.classifier = load_classifier()
    except Exception as error:
        app.state.model_error = type(error).__name__
        logger.error(
            "Local Prompt Guard model could not be loaded (%s); inference is disabled",
            app.state.model_error,
        )
    yield


app = FastAPI(
    title="Local Prompt Guard inference service",
    version="1.0",
    lifespan=lifespan,
)


@app.get("/health")
def health() -> dict[str, str]:
    if app.state.classifier is None:
        raise HTTPException(status_code=503, detail="local model unavailable")
    return {
        "status": "ok",
        "model": MODEL_ID,
        "device": "cpu",
        "mode": "local",
    }


@app.post("/analyze")
def analyze(request: AnalyzeRequest) -> dict[str, Any]:
    classifier = app.state.classifier
    if classifier is None:
        raise HTTPException(status_code=503, detail="local model unavailable")

    predictions = classifier(
        request.text,
        truncation=True,
        max_length=512,
        top_k=None,
    )
    if predictions and isinstance(predictions[0], list):
        predictions = predictions[0]
    if not predictions:
        raise HTTPException(status_code=503, detail="model returned no classifications")

    prediction = max(predictions, key=lambda result: result["score"])
    label = str(prediction["label"])
    score = float(prediction["score"])
    normalized_label = label.casefold().replace("-", "_").replace(" ", "_")

    unsafe = any(
        marker in normalized_label
        for marker in ("unsafe", "injection", "malicious", "jailbreak")
    )
    safe = any(marker in normalized_label for marker in ("safe", "benign"))
    if normalized_label == "label_1":
        unsafe = True
    elif normalized_label == "label_0":
        safe = True
    if not unsafe and not safe:
        raise HTTPException(
            status_code=503,
            detail="model returned an unsupported classification label",
        )

    return {
        "risk": "high" if unsafe else "low",
        "score": score,
        "label": label,
        "source": "PROMPT_GUARD_LOCAL",
    }
