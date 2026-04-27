from fastapi import FastAPI

from app.config import settings
from app.models import (
    CompressRunRequest,
    CompressRunResponse,
    HealthResponse,
    ImplementationTaskRequest,
    ImplementationTaskResponse,
    ReframeRequest,
    ReframeResponse,
)
from app.services.compression_service import compress_run
from app.services.implementation_handoff import build_implementation_task
from app.services.prompt_reframer import reframe_prompt

app = FastAPI(title=settings.api_title, version=settings.api_version)


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(service=settings.service_name)


@app.post("/prompts/reframe", response_model=ReframeResponse)
def prompts_reframe(payload: ReframeRequest) -> ReframeResponse:
    return reframe_prompt(payload)


@app.post("/implementation-task", response_model=ImplementationTaskResponse)
def implementation_task(payload: ImplementationTaskRequest) -> ImplementationTaskResponse:
    return build_implementation_task(payload)


@app.post("/runs/compress", response_model=CompressRunResponse)
def runs_compress(payload: CompressRunRequest) -> CompressRunResponse:
    return compress_run(payload)
