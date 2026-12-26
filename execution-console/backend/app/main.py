from contextlib import asynccontextmanager

from fastapi import Body, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse, PlainTextResponse
from starlette.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.models import (
    AuthLoginRequest,
    AuthStatusResponse,
    CompleteRunRequest,
    CompleteRunResponse,
    CompressRunRequest,
    CompressRunResponse,
    CreateArtifactRequest,
    CreateDecisionRecordRequest,
    CreateFollowUpRunRequest,
    CreateRunRequest,
    ConversationThreadResponse,
    DecisionRecord,
    ExportJsonResponse,
    ExportMarkdownResponse,
    FanoutRequest,
    FanoutResponse,
    HealthResponse,
    OpsPreflightResponse,
    ArtifactRecord,
    ImplementationTaskRequest,
    ImplementationTaskResponse,
    ProviderCapability,
    ProviderPolicyRequest,
    ProviderPolicyResponse,
    ProvidersReadinessResponse,
    ProviderSmokeTestRequest,
    ProviderSmokeTestResponse,
    ProviderRunRecord,
    RunReviewResponse,
    SaveImplementationTaskRequest,
    RunRecord,
    ReframeRequest,
    ReframeResponse,
    SynthesisRequest,
    SynthesisResponse,
)
from app.db import initialize_database
from app.providers.registry import list_provider_capabilities
from app.providers.local_provider import (LocalSettingsRequest, LocalState, LocalTestRequest, LocalTestResult, get_local_state, save_local_settings, discover_local_models, test_local_model)
from app.services.activity_store import AgentActivityResponse, get_activity
from app.services.deliberation import DeliberationState, OrchestrateRequest, get_deliberation, execute_orchestration
from app.services.execution_control import cancel_run
from app.services.conversation_store import delete_conversation, export_conversation_markdown
from app.services.monitoring import monitor
from app.services.compression_service import compress_run
from app.services.fanout_service import execute_fanout
from app.services.implementation_handoff import build_implementation_task
from app.services.prompt_reframer import reframe_prompt
from app.services.provider_run_store import list_provider_runs
from app.services.run_store import (
    create_artifact,
    create_follow_up_run,
    create_run,
    export_run_json,
    export_run_markdown,
    get_conversation_thread,
    get_run,
    list_artifacts,
    list_runs,
    save_implementation_task,
    update_run_compression,
    update_run_reframe,
)
from app.services.decision_store import (
    complete_run,
    create_decision_record,
    get_run_review,
    list_decision_records,
)
from app.services.provider_policy import evaluate_provider_policy
from app.services.auth_service import (
    auth_config_error,
    create_session_token,
    get_auth_status,
    require_auth,
    verify_password,
)
from app.services.ops_preflight import run_ops_preflight
from app.services.provider_readiness_service import build_providers_readiness, execute_provider_smoke_test
from app.services.synthesis_service import execute_synthesis


@asynccontextmanager
async def lifespan(_: FastAPI):
    initialize_database()
    yield


app = FastAPI(
    title=get_settings().api_title,
    version=get_settings().api_version,
    lifespan=lifespan,
)

_cors = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors.cors_origins,
    allow_credentials=_cors.cors_allow_credentials,
    allow_methods=["*"],
    allow_headers=["*"],
)

_PUBLIC_PATHS: tuple[tuple[str, str], ...] = (
    ("GET", "/health"),
    ("GET", "/auth/status"),
    ("POST", "/auth/login"),
    ("POST", "/auth/logout"),
)


@app.middleware("http")
async def auth_gate(request: Request, call_next):
    settings = get_settings()
    if settings.auth_enabled and request.method != "OPTIONS":
        allowed = any(
            request.method == method and request.url.path == path
            for method, path in _PUBLIC_PATHS
        )
        if not allowed:
            try:
                require_auth(request)
            except HTTPException as exc:
                return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
    return await call_next(request)


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(service=get_settings().service_name)


@app.get("/ops/monitor")
async def ops_monitor():
    return await monitor()


@app.get("/ops/preflight", response_model=OpsPreflightResponse)
def ops_preflight() -> OpsPreflightResponse:
    ready, checks, warnings, recommendations = run_ops_preflight()
    return OpsPreflightResponse(
        ready_for_vps_trial=ready,
        checks=checks,
        warnings=warnings,
        recommendations=recommendations,
    )


@app.get("/auth/status", response_model=AuthStatusResponse)
def auth_status(request: Request) -> AuthStatusResponse:
    return get_auth_status(request)


@app.post("/auth/login", response_model=AuthStatusResponse)
def auth_login(payload: AuthLoginRequest, response: Response) -> AuthStatusResponse:
    settings = get_settings()
    if not settings.auth_enabled:
        return AuthStatusResponse(
            auth_enabled=False,
            authenticated=True,
            username=settings.auth_username,
            mode="disabled",
        )
    err = auth_config_error(settings)
    if err:
        raise HTTPException(status_code=500, detail=err)
    assert settings.auth_username is not None
    assert settings.auth_password_hash is not None
    if payload.username != settings.auth_username or not verify_password(
        payload.password, settings.auth_password_hash
    ):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = create_session_token(settings.auth_username)
    response.set_cookie(
        key=settings.session_cookie_name,
        value=token,
        max_age=max(1, settings.session_ttl_hours) * 3600,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )
    return AuthStatusResponse(
        auth_enabled=True,
        authenticated=True,
        username=settings.auth_username,
        mode="enabled",
    )


@app.post("/auth/logout", response_model=dict[str, str])
def auth_logout(response: Response) -> dict[str, str]:
    settings = get_settings()
    response.delete_cookie(
        key=settings.session_cookie_name,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        path="/",
    )
    return {"status": "ok"}


@app.get("/local-models", response_model=LocalState)
def local_model_state() -> LocalState:
    return get_local_state()


@app.put("/local-models/settings", response_model=LocalState)
def local_model_settings(payload: LocalSettingsRequest) -> LocalState:
    try:
        return save_local_settings(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None


@app.post("/local-models/discover", response_model=LocalState)
async def local_model_discover() -> LocalState:
    return await discover_local_models()


@app.post("/local-models/test", response_model=LocalTestResult)
async def local_model_test(payload: LocalTestRequest) -> LocalTestResult:
    return await test_local_model(payload.provider_id)


@app.get("/providers", response_model=list[ProviderCapability])
def providers_list() -> list[ProviderCapability]:
    return list_provider_capabilities()


@app.get("/providers/readiness", response_model=ProvidersReadinessResponse)
def providers_readiness() -> ProvidersReadinessResponse:
    return build_providers_readiness()


@app.post("/providers/smoke-test", response_model=ProviderSmokeTestResponse)
async def providers_smoke_test(payload: ProviderSmokeTestRequest) -> ProviderSmokeTestResponse:
    return await execute_provider_smoke_test(payload)


@app.post("/prompts/reframe", response_model=ReframeResponse)
def prompts_reframe(payload: ReframeRequest) -> ReframeResponse:
    return reframe_prompt(payload)


@app.post("/implementation-task", response_model=ImplementationTaskResponse)
def implementation_task(payload: ImplementationTaskRequest) -> ImplementationTaskResponse:
    return build_implementation_task(payload)


@app.post("/runs/compress", response_model=CompressRunResponse)
def runs_compress(payload: CompressRunRequest) -> CompressRunResponse:
    return compress_run(payload)


@app.post("/runs", response_model=RunRecord)
def runs_create(payload: CreateRunRequest) -> RunRecord:
    return create_run(payload.raw_ask, payload.run_type, payload.sensitivity)


@app.post("/runs/{run_id}/follow-up", response_model=RunRecord)
def runs_follow_up(run_id: str, payload: CreateFollowUpRunRequest) -> RunRecord:
    return create_follow_up_run(run_id, payload.message, payload.run_type, payload.sensitivity)


@app.delete("/conversations/{conversation_id}")
def conversations_delete(conversation_id: str) -> dict[str, bool]:
    return delete_conversation(conversation_id)


@app.get("/conversations/{conversation_id}/export/markdown", response_class=PlainTextResponse)
def conversations_export(conversation_id: str) -> PlainTextResponse:
    return PlainTextResponse(export_conversation_markdown(conversation_id), headers={"Cache-Control": "no-store"})


@app.get("/runs/{run_id}/conversation-thread", response_model=ConversationThreadResponse)
def runs_conversation_thread(run_id: str) -> ConversationThreadResponse:
    return get_conversation_thread(run_id)


@app.get("/runs", response_model=list[RunRecord])
def runs_list() -> list[RunRecord]:
    return list_runs()


@app.get("/runs/{run_id}", response_model=RunRecord)
def runs_get(run_id: str) -> RunRecord:
    return get_run(run_id)


@app.post("/runs/{run_id}/reframe", response_model=ReframeResponse)
def runs_reframe(run_id: str) -> ReframeResponse:
    run = get_run(run_id)
    reframed = reframe_prompt(
        ReframeRequest(raw_ask=run.raw_ask, run_type=run.run_type, sensitivity=run.sensitivity)
    )
    update_run_reframe(run_id, reframed.reframed_prompt)
    return reframed


@app.post("/runs/{run_id}/compress", response_model=CompressRunResponse)
def runs_compress_persisted(run_id: str) -> CompressRunResponse:
    run = get_run(run_id)
    result = compress_run(
        CompressRunRequest(
            run_type=run.run_type,
            input_text=run.reframed_prompt if run.reframed_prompt else run.raw_ask,
        )
    )
    update_run_compression(run_id, result)
    return result


@app.post("/runs/{run_id}/implementation-task", response_model=ImplementationTaskResponse)
def runs_implementation_task(
    run_id: str, payload: SaveImplementationTaskRequest
) -> ImplementationTaskResponse:
    run = get_run(run_id)
    source_prompt = run.reframed_prompt if run.reframed_prompt else run.raw_ask
    result = build_implementation_task(
        ImplementationTaskRequest(reframed_prompt=source_prompt, target=payload.target)
    )
    save_implementation_task(run_id, payload.target, result.implementation_prompt)
    create_artifact(
        run_id=run_id,
        artifact_type="implementation_prompt",
        title=f"Implementation Prompt ({payload.target})",
        content_markdown=result.implementation_prompt,
    )
    return result


@app.post("/runs/{run_id}/provider-policy", response_model=ProviderPolicyResponse)
def runs_provider_policy(run_id: str, payload: ProviderPolicyRequest) -> ProviderPolicyResponse:
    run = get_run(run_id)
    return evaluate_provider_policy(run, payload.selected_providers)


@app.post("/runs/{run_id}/orchestrate", response_model=DeliberationState)
async def orchestrate(run_id: str, payload: OrchestrateRequest) -> DeliberationState:
    return await execute_orchestration(run_id, payload)


@app.get("/runs/{run_id}/deliberation", response_model=DeliberationState)
def deliberation_state(run_id: str) -> DeliberationState:
    return get_deliberation(run_id)


@app.post("/runs/{run_id}/cancel")
async def cancel(run_id: str) -> dict[str, bool]:
    get_run(run_id)
    return {"cancelled": cancel_run(run_id)}


@app.post("/runs/{run_id}/fanout", response_model=FanoutResponse)
async def runs_fanout(run_id: str, payload: FanoutRequest) -> FanoutResponse:
    return await execute_fanout(run_id, payload)


@app.get("/runs/{run_id}/activity", response_model=AgentActivityResponse)
def run_activity(run_id: str) -> AgentActivityResponse:
    return get_activity(run_id)


@app.get("/runs/{run_id}/provider-runs", response_model=list[ProviderRunRecord])
def runs_list_provider_runs(run_id: str) -> list[ProviderRunRecord]:
    return list_provider_runs(run_id)


@app.post("/runs/{run_id}/synthesize", response_model=SynthesisResponse)
def runs_synthesize(
    run_id: str,
    payload: SynthesisRequest | None = Body(default=None),
) -> SynthesisResponse:
    return execute_synthesis(run_id, payload or SynthesisRequest())


@app.post("/runs/{run_id}/artifacts", response_model=ArtifactRecord)
def runs_create_artifact(run_id: str, payload: CreateArtifactRequest) -> ArtifactRecord:
    return create_artifact(
        run_id=run_id,
        artifact_type=payload.artifact_type,
        title=payload.title,
        content_markdown=payload.content_markdown,
    )


@app.get("/runs/{run_id}/artifacts", response_model=list[ArtifactRecord])
def runs_list_artifacts(run_id: str) -> list[ArtifactRecord]:
    return list_artifacts(run_id)


@app.get("/runs/{run_id}/export/markdown", response_model=ExportMarkdownResponse)
def runs_export_markdown(run_id: str) -> ExportMarkdownResponse:
    return export_run_markdown(run_id)


@app.get("/runs/{run_id}/export/json", response_model=ExportJsonResponse)
def runs_export_json(run_id: str) -> ExportJsonResponse:
    return export_run_json(run_id)


@app.get("/runs/{run_id}/review", response_model=RunReviewResponse)
def runs_review(run_id: str) -> RunReviewResponse:
    return get_run_review(run_id)


@app.post("/runs/{run_id}/decision-records", response_model=DecisionRecord)
def runs_create_decision_record(
    run_id: str, payload: CreateDecisionRecordRequest
) -> DecisionRecord:
    return create_decision_record(run_id, payload)


@app.get("/runs/{run_id}/decision-records", response_model=list[DecisionRecord])
def runs_list_decision_records(run_id: str) -> list[DecisionRecord]:
    return list_decision_records(run_id)


@app.post("/runs/{run_id}/complete", response_model=CompleteRunResponse)
def runs_complete(run_id: str, payload: CompleteRunRequest) -> CompleteRunResponse:
    return complete_run(run_id, payload)
