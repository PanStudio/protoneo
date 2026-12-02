"""
Paper Review API routes.

Endpoints: review, batch, preflight, conferences, graph, pipeline control,
export, ontology, and all review-specific session operations.
"""

import asyncio
import json
import logging
import os
import re
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field

from protoneo import __version__
from protoneo.api.routes import (
    PipelineControl,
    SessionEventBus,
    get_batch_manager,
    get_config,
    get_event_buses,
    get_llm_client,
    get_pipeline_controls,
    get_session_manager,
    get_session_graphs,
    _get_upload_dir,
)
from protoneo.api.tasks import start_background_task, start_session_task
from protoneo.config.schema import AgentConfig, DeliberationConfig
from protoneo.deliberation.session import SessionStatus, StepState
from protoneo.knowledge.chunker import chunk_document
from protoneo.knowledge.graph import KnowledgeGraph
from protoneo.knowledge.parser import parse_file
from protoneo.llm.errors import sanitize_error_message
from protoneo.llm.settings import build_vlm_config, vlm_status
from protoneo.llm.structured import extract_json_object
from protoneo.tools import create_tool_registry

from .conference import (
    ConferenceProfile,
    list_profiles,
    load_profile,
    profile_mapping_from_template,
    save_profile_mapping,
)
_APP_NAME = "paper_review"
_APP_VERSION = __version__
from .context_audit import build_context_audit_artifact, summarize_context_audit
from .export import packet_to_markdown, packet_to_pdf, write_review_artifacts
from .graph_usage import compute_review_graph_utilization, compute_review_graph_value_metrics
from .pipeline import (
    _run_graph_pipeline,
    _run_review_stage,
)
from .preflight import run_preflight
from .prompts import load_role_prompt
from .review_context import (
    ReviewContextMode,
    build_review_context_payload,
)
from .review import (
    artifact_description_assumed_from_status,
    build_agent_configs as _build_agent_configs,
    build_deliberation_config,
    build_user_message,
    normalize_artifact_description_status,
    session_to_review_packet,
)
from .schemas import sanitize_final_review
from .readiness import review_readiness

logger = logging.getLogger("protoneo.paper_review.api")

router = APIRouter()
_preflight_jobs: dict[str, dict[str, Any]] = {}


def _start_pipeline_task(sid, coroutine, bus, ctl):
    return start_session_task(
        sid, coroutine, sessions=get_session_manager(), bus=bus,
        control=ctl, controls=get_pipeline_controls(),
    )


async def _parse_upload_and_run(
    sid, file_path, filename, profile, model_map, agent_configs, bus, ctl,
    *, fast_parse=False, delib_config=None, graph_only=False, skip_graph=False,
):
    import time
    manager = get_session_manager()
    started = time.time()
    session = await manager.get(sid)
    session.status, session.error = SessionStatus.RUNNING, None
    session.config.setdefault("metadata", {}).update(
        upload_path=str(file_path), fast_parse=fast_parse, skip_graph=skip_graph,
    )
    session.config["model_map"] = model_map
    session.pipeline_steps["parse"] = StepState(status="running", started_at=started).model_dump()
    await manager.update(session)
    ctl.enter_stage("pre_review")
    ctl.enter_step("parse")
    bus.emit("step_started", {"stage": "pre_review", "step": "parse", "message": f"Parsing {filename}..."})
    await ctl.wait_if_paused()
    vlm = build_vlm_config()
    doc = await asyncio.to_thread(parse_file, str(file_path), fast=fast_parse, vlm_config=vlm)
    if not (doc.text or doc.markdown or "").strip():
        raise ValueError("No readable manuscript text was extracted. For a scanned PDF, enable OCR in Settings and retry.")
    doc.filename = filename
    doc = chunk_document(doc)
    session = await manager.get(sid)
    session.document_text, session.document_markdown = doc.text, doc.markdown or ""
    session.document_ids = [doc.document_id]
    session.pipeline_steps["parse"] = StepState(
        status="complete", started_at=started, completed_at=time.time(),
        model_used=vlm.get("model", "") if vlm and not fast_parse else "",
    ).model_dump()
    session.app_data["parse"] = _parse_provenance(
        doc, fast_parse=fast_parse, vlm=vlm, duration_seconds=time.time() - started,
    )
    await manager.update(session)
    bus.emit("step_completed", {"stage": "pre_review", "step": "parse", "duration": time.time() - started})
    get_session_manager().get_context(sid).add_document(doc)
    await _run_graph_pipeline(
        sid, doc, profile, model_map, agent_configs, bus, ctl,
        delib_config=delib_config, graph_only=graph_only, skip_graph=skip_graph,
    )


def _parse_model_map(raw: str) -> dict[str, Any]:
    try:
        value = json.loads(raw) if raw else {}
    except (TypeError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=422, detail="model_map_json must be a JSON object") from exc
    if not isinstance(value, dict):
        raise HTTPException(status_code=422, detail="model_map_json must be a JSON object")
    for key, assignment in value.items():
        if assignment is None:
            continue
        if isinstance(assignment, str) and assignment.strip():
            continue
        if isinstance(assignment, dict):
            model = assignment.get("model_id") or assignment.get("provider_model_id") or assignment.get("model")
            if isinstance(model, str) and model.strip():
                effort = assignment.get("reasoning_effort")
                if effort is None or effort in {"", "none", "minimal", "low", "medium", "high", "xhigh"}:
                    continue
        raise HTTPException(status_code=422, detail=f"Invalid model assignment for '{key}'")
    return value


def build_agent_configs(*args, **kwargs):
    try:
        return _build_agent_configs(*args, **kwargs)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _require_ready(agents, model_map, **options):
    readiness = review_readiness(agents, model_map, config=get_config(), **options)
    if not readiness["ready"]:
        raise HTTPException(status_code=422, detail=" ".join(readiness["blockers"]))
    model_map.update(readiness["graph_models"])
    return readiness


async def _read_paper_upload(file: UploadFile) -> bytes:
    filename = file.filename or "paper.pdf"
    if Path(filename).suffix.lower() != ".pdf":
        raise HTTPException(status_code=422, detail=f"{Path(filename).name}: upload a PDF manuscript")
    limit = int(os.getenv("PROTONEO_MAX_UPLOAD_MB", "100")) * 1024 * 1024
    if file.size is not None and file.size > limit:
        raise HTTPException(status_code=413, detail="Manuscript exceeds the upload size limit")
    content = await file.read(limit + 1)
    if len(content) > limit:
        raise HTTPException(status_code=413, detail="Manuscript exceeds the upload size limit")
    if not content or b"%PDF-" not in content[:1024]:
        raise HTTPException(status_code=422, detail=f"{Path(filename).name}: empty or invalid PDF")
    return content


async def _save_paper_uploads(files: list[UploadFile]) -> list[tuple[Path, str]]:
    if not files:
        raise HTTPException(status_code=422, detail="Upload at least one PDF")
    saved = []
    try:
        for file in files:
            content = await _read_paper_upload(file)
            filename = Path((file.filename or "paper.pdf").replace("\\", "/")).name
            path = _get_upload_dir() / f"{uuid.uuid4().hex}_{filename}"
            saved.append((path, filename))
            await asyncio.to_thread(path.write_bytes, content)
        return saved
    except BaseException:
        for path, _ in saved:
            path.unlink(missing_ok=True)
        raise


class ReadinessBody(BaseModel):
    conference: str
    model_map: dict[str, Any] = Field(default_factory=dict)
    max_rounds: int = Field(default=2, ge=0, le=20)
    skip_graph: bool = False
    graph_only: bool = False


@router.post("/readiness")
async def check_readiness(body: ReadinessBody):
    try:
        profile = load_profile(body.conference)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Conference profile not found") from exc
    models = _parse_model_map(json.dumps(body.model_map))
    agents = build_agent_configs(profile, body.conference, models)
    return review_readiness(agents, models, skip_graph=body.skip_graph,
                            graph_only=body.graph_only, max_rounds=body.max_rounds,
                            config=get_config())


def _saved_model_map(session) -> dict[str, Any]:
    models = dict(session.config.get("model_map") or {})
    for key, step in {"ontology": "ontology", "extraction": "extract",
                      "coref": "coref", "verification": "verify"}.items():
        model = session.pipeline_steps.get(step, {}).get("model_used")
        if model:
            models.setdefault(key, model)
    for key, agent in session.config.get("agents", {}).items():
        if isinstance(agent, dict) and agent.get("model"):
            models.setdefault(key, agent["model"])
    return models

_SAVED_GRAPH_FILENAME_RE = re.compile(
    r"(?P<session_id>[0-9a-f]{32})(?:_graph|-graph|\.graph)?\.json$",
    re.IGNORECASE,
)


@dataclass
class ImportedGraphPayload:
    graph: KnowledgeGraph
    paper_title: str = ""
    conference: str = ""
    document_markdown: str = ""
    document_text: str = ""
    source_format: str = "knowledge_graph"
    source_session_id: str = ""
    artifact_description_status: str = ""
    artifact_description_assumed_present: bool = False
    warnings: list[str] = field(default_factory=list)


class _MinimalDoc:
    """Lightweight document proxy for build_user_message() when
    the full Document model is unavailable (e.g., launch-review
    on a session that only has persisted text)."""

    def __init__(self, text: str, markdown: str, filename: str):
        self.text = text
        self.markdown = markdown
        self.filename = filename
        self.chunks: list[str] = []


def _artifact_status_metadata(
    value: str = "",
    *,
    assumed_present: bool = False,
    existing: str = "",
) -> tuple[str, bool]:
    """Return canonical AD status and legacy assumption flag."""
    status = normalize_artifact_description_status(
        value or existing,
        assumed_present=assumed_present,
    )
    return status, artifact_description_assumed_from_status(status)


def _graph_title(pg: KnowledgeGraph, fallback: str = "") -> str:
    if fallback:
        return fallback
    if pg.paper_title:
        return pg.paper_title
    root = pg.node_by_id("paper-root")
    if root:
        return root.label
    paper = next((n for n in pg.nodes if n.node_type == "Paper"), None)
    return paper.label if paper else ""


def _extract_source_session_id(filename: str | None, graph_data: dict[str, Any]) -> str:
    explicit = graph_data.get("session_id") or graph_data.get("source_session_id")
    if isinstance(explicit, str) and explicit:
        return explicit
    if not filename:
        return ""
    match = _SAVED_GRAPH_FILENAME_RE.search(Path(filename).name)
    return match.group("session_id") if match else ""


def _looks_like_d3_graph(data: Any) -> bool:
    if not isinstance(data, dict):
        return False
    nodes = data.get("nodes")
    if not isinstance(nodes, list):
        return False
    if not nodes:
        return "edges" in data or "links" in data
    first_node = nodes[0]
    return isinstance(first_node, dict) and (
        "uuid" in first_node
        or "name" in first_node
        or "display_name" in first_node
        or "links" in data
        or ("source_node_uuid" in str(data.get("edges", [])[:1]))
    )


def _should_ingest_as_d3_graph(data: Any) -> bool:
    if not _looks_like_d3_graph(data):
        return False
    nodes = data.get("nodes") or []
    first_node = nodes[0] if nodes else {}
    if isinstance(first_node, dict) and any(
        key in first_node for key in ("uuid", "name", "display_name", "type")
    ):
        return True
    edges = data.get("edges") or data.get("links") or []
    first_edge = edges[0] if edges else {}
    return isinstance(first_edge, dict) and any(
        key in first_edge
        for key in ("source_node_uuid", "target_node_uuid", "source", "target", "name", "fact_type")
    )


def _parse_imported_graph_payload(
    graph_data: dict[str, Any],
    *,
    filename: str | None = None,
) -> ImportedGraphPayload:
    """Normalize supported graph import formats into a KnowledgeGraph.

    Supported inputs:
    - canonical export wrapper: {schema_version, graph, document_markdown, ...}
    - raw KnowledgeGraph.model_dump()
    - GraphPanel/D3 snapshot: {nodes: [{uuid, name, type}], edges: [...]}
    """
    if not isinstance(graph_data, dict):
        raise ValueError("Graph import must be a JSON object")

    wrapped = "graph" in graph_data and isinstance(graph_data.get("graph"), dict)
    graph_dict = graph_data["graph"] if wrapped else graph_data
    payload = ImportedGraphPayload(
        graph=KnowledgeGraph(),
        paper_title=str(graph_data.get("paper_title") or ""),
        conference=str(graph_data.get("conference") or ""),
        document_markdown=str(graph_data.get("document_markdown") or graph_data.get("paper_markdown") or ""),
        document_text=str(graph_data.get("document_text") or ""),
        source_session_id=_extract_source_session_id(filename, graph_data),
        artifact_description_status=str(graph_data.get("artifact_description_status") or ""),
        artifact_description_assumed_present=bool(
            graph_data.get("artifact_description_assumed_present", False)
        ),
    )

    if _should_ingest_as_d3_graph(graph_dict):
        pg = KnowledgeGraph()
        pg.ingest_d3_data(graph_dict)
        payload.graph = pg
        payload.source_format = "d3_graph_export" if wrapped else "d3_graph"
    else:
        try:
            payload.graph = KnowledgeGraph.model_validate(graph_dict)
            payload.source_format = "knowledge_graph_export" if wrapped else "knowledge_graph"
        except Exception as kg_error:
            raise ValueError(f"Invalid graph data: {kg_error}") from kg_error

    payload.paper_title = _graph_title(payload.graph, payload.paper_title)
    if payload.paper_title and not payload.graph.paper_title:
        payload.graph.paper_title = payload.paper_title

    if not payload.graph.summary:
        payload.graph.summary = payload.graph.to_agent_briefing()
    if not payload.graph.summary:
        payload.graph.summary = (
            f"Imported graph with {len(payload.graph.nodes)} nodes and "
            f"{len(payload.graph.edges)} edges. No reviewer-facing summary was present."
        )
        payload.warnings.append("imported graph did not include semantic summary")

    payload.graph.update_stats()
    return payload


async def _enrich_imported_graph_payload_from_source_session(
    payload: ImportedGraphPayload,
    session_manager: Any,
) -> ImportedGraphPayload:
    """Recover manuscript text/metadata when a saved graph filename points at a session."""
    if not payload.source_session_id:
        return payload
    source_session = await session_manager.get(payload.source_session_id)
    if not source_session:
        return payload

    if not payload.document_markdown:
        payload.document_markdown = source_session.document_markdown or source_session.document_text
    if not payload.document_text:
        payload.document_text = source_session.document_text or source_session.document_markdown

    metadata = source_session.config.get("metadata", {}) if source_session.config else {}
    if not payload.artifact_description_status:
        payload.artifact_description_status = str(metadata.get("artifact_description_status") or "")
    if not payload.artifact_description_assumed_present:
        payload.artifact_description_assumed_present = bool(
            metadata.get("artifact_description_assumed_present", False)
        )
    if not payload.paper_title:
        payload.paper_title = metadata.get("paper_title") or metadata.get("filename") or ""
    if not payload.conference:
        payload.conference = metadata.get("conference", "")
    payload.warnings.append(f"recovered manuscript text from session {payload.source_session_id}")
    return payload


def _is_completed(session) -> bool:
    """Check if a session has completed, handling both enum and string status."""
    return session.status in (SessionStatus.COMPLETED, SessionStatus.COMPLETED.value)


def _session_pipeline_mode(session) -> str:
    """Infer intended pipeline mode for retry/resume compatibility."""
    metadata = session.config.get("metadata", {})
    mode = metadata.get("pipeline_mode", "")
    if mode in {"graph_only", "full_review", "imported_graph_review"}:
        return mode
    if getattr(session, "graph_source", "") == "imported":
        return "imported_graph_review"
    if session.config.get("deliberation"):
        return "full_review"
    return "graph_only"


def _parse_provenance(
    doc,
    *,
    fast_parse: bool,
    vlm: dict[str, Any] | None,
    duration_seconds: float,
) -> dict[str, Any]:
    """Build app-owned parse provenance from parser metadata."""
    metadata = getattr(doc, "metadata", {}) or {}
    figures = metadata.get("figures") or []
    tables = metadata.get("tables") or []
    figure_image_paths = [
        f.get("image_path", "")
        for f in figures
        if isinstance(f, dict) and f.get("image_path")
    ]
    artifacts = [
        artifact
        for artifact in [*figures, *tables]
        if isinstance(artifact, dict)
    ]
    described = sum(1 for artifact in artifacts if artifact.get("description"))
    total_artifacts = len(artifacts)
    if total_artifacts == 0:
        grounding_mode = "no_artifacts"
    elif described == 0:
        grounding_mode = "text_only"
    elif described == total_artifacts:
        grounding_mode = "vision_grounded"
    else:
        grounding_mode = "mixed"

    def _artifact_summary(artifact: dict[str, Any]) -> dict[str, Any]:
        return {
            key: artifact.get(key)
            for key in (
                "index",
                "page",
                "caption",
                "description",
                "description_source",
                "numeric_claims",
                "grounding",
            )
        }

    return {
        "parser": metadata.get("parser", ""),
        "fast_parse": fast_parse,
        "vlm": {
            "enabled": bool(vlm and not fast_parse),
            "endpoint": (vlm or {}).get("url", ""),
            "model": (vlm or {}).get("model", ""),
            "temperature": (vlm or {}).get("temperature"),
            "top_p": (vlm or {}).get("top_p"),
            "timeout": (vlm or {}).get("timeout"),
            "concurrency": (vlm or {}).get("concurrency"),
        },
        "figure_count": len(figures) if isinstance(figures, list) else 0,
        "figure_image_paths": figure_image_paths,
        "table_count": metadata.get("table_count", 0),
        "grounding_mode": grounding_mode,
        "artifacts_described": described,
        "artifacts_total": total_artifacts,
        "figures": [_artifact_summary(f) for f in figures if isinstance(f, dict)],
        "tables": [_artifact_summary(t) for t in tables if isinstance(t, dict)],
        "figures_dir": metadata.get("figures_dir", ""),
        "duration_seconds": round(duration_seconds, 3),
    }


async def _run_review_only_pipeline(
    sid: str,
    profile: ConferenceProfile,
    agent_configs: dict[str, AgentConfig],
    delib_config: DeliberationConfig,
    bus: SessionEventBus,
    ctl: PipelineControl,
    context_mode: str | ReviewContextMode = "",
) -> None:
    """Run only review stages for sessions with an existing graph."""
    _session_manager = get_session_manager()
    session = await _session_manager.get(sid)
    if not session or not session.knowledge_graph:
        raise RuntimeError("Session has no graph. Build or import a graph first.")

    pg = KnowledgeGraph.model_validate(session.knowledge_graph)
    doc_text = session.document_text or session.document_markdown or pg.summary
    doc_markdown = session.document_markdown or doc_text
    doc_proxy = _MinimalDoc(
        doc_text,
        doc_markdown,
        session.config.get("metadata", {}).get("filename", "paper.pdf"),
    )
    user_message = build_user_message(doc_proxy, profile)
    context_payload = build_review_context_payload(user_message, pg)
    metadata = session.config.get("metadata", {}) if session.config else {}
    context_mode = ReviewContextMode.coerce(context_mode or metadata.get("context_mode", ""))
    enriched_message = context_payload.render_for_independent_review(context_mode)

    ctl.enter_stage("review")
    bus.emit("stage_started", {
        "stage": "review",
        "step": "independent_reviews",
        "message": "Starting peer review...",
    })
    ctl.enter_step("independent_reviews")
    bus.emit("step_started", {
        "stage": "review",
        "step": "independent_reviews",
        "message": "Starting independent peer reviews...",
    })

    await _run_review_stage(
        sid,
        agent_configs,
        delib_config,
        enriched_message,
        bus,
        ctl,
        pg,
        context_payload=context_payload,
        context_mode=context_mode,
    )

    session = await _session_manager.get(sid)
    if session:
        session.knowledge_graph = pg.model_dump(mode="json")
        session.current_stage = "post_review"
        session.status = SessionStatus.COMPLETED
        await _session_manager.update(session)

    get_session_graphs()[sid] = pg.to_d3_format()
    ctl.stage_done("review")
    bus.emit("stage_complete", {"stage": "review"})
    bus.emit("completed", {"result": session.result if session else {}})


async def _recover_stale_sessions() -> None:
    """Mark sessions stuck in 'running' as 'stopped' on startup.

    When the backend restarts mid-pipeline, in-memory state
    (PipelineControl, SessionEventBus) is lost. These sessions can
    never resume, so mark them stopped to unblock the UI.

    Also reload persisted graph data into _session_graphs so graph
    visualization works after restart.
    """
    _session_manager = get_session_manager()
    _session_graphs = get_session_graphs()
    sessions = await _session_manager.list_sessions(limit=0)
    recovered = 0
    graphs_loaded = 0
    for s in sessions:
        status_val = s.status if isinstance(s.status, str) else s.status.value
        if status_val == "running" or (status_val == "created" and s.batch_id):
            s.status = SessionStatus.STOPPED
            await _session_manager.update(s)
            recovered += 1
            logger.info("Recovered stale session %s (was running, now stopped)", s.session_id)

        # Reload graph from session data into in-memory cache
        if s.knowledge_graph and s.session_id not in _session_graphs:
            try:
                pg = KnowledgeGraph.model_validate(s.knowledge_graph)
                _session_graphs[s.session_id] = pg.to_d3_format()
                graphs_loaded += 1
            except Exception:
                pass

    if recovered:
        logger.info("Recovered %d stale sessions on startup", recovered)
    if graphs_loaded:
        logger.info("Reloaded %d graphs into memory on startup", graphs_loaded)


# ── Conferences ────────────────────────────────────────

@router.get("/conferences")
async def get_conferences():
    profiles = list_profiles()
    return {
        "conferences": [
            {
                "slug": p.slug,
                "name": p.name,
                "short_name": p.short_name,
                "location": p.location,
                "dates": p.dates,
                "paper_types": p.paper_types,
                "max_pages": p.max_pages,
                "dual_anonymous": p.dual_anonymous,
                "format_style": p.format_style,
                "agent_count": len(p.panel_agents),
                "optional_agent_count": len(p.optional_agents),
                "scope_summary": p.scope_summary,
            }
            for p in profiles
        ]
    }

@router.get("/conferences/{slug}")
async def get_conference(slug: str):
    try:
        profile = load_profile(slug)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Conference '{slug}' not found")
    return profile.model_dump()


@router.post("/conferences/from-template")
async def create_conference_from_template(file: UploadFile = File(...)):
    """Create a user-local venue profile from a CFP, review form, or YAML profile."""
    content = await file.read()
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="Venue template must be UTF-8 text, YAML, JSON, or Markdown") from exc
    mapping = profile_mapping_from_template(text, filename=file.filename or "")
    profile = save_profile_mapping(mapping)
    return {
        "conference": profile.model_dump(),
        "message": "Venue profile created from template",
    }

# ── Preflight ────────────────────────────────────────

@router.post("/preflight")
async def preflight_check(
    file: UploadFile = File(...),
    conference: str = Form(...),
):
    """Start fast preflight checks and return a progress job id."""
    try:
        profile = load_profile(conference)
    except FileNotFoundError:
        raise HTTPException(
            status_code=404, detail=f"Conference profile '{conference}' not found"
        )

    content = await _read_paper_upload(file)
    filename = Path((file.filename or "paper.pdf").replace("\\", "/")).name
    for old_id, job in list(_preflight_jobs.items()):
        if len(_preflight_jobs) < 100:
            break
        if job["status"] in {"done", "error"}:
            _preflight_jobs.pop(old_id, None)
    if len(_preflight_jobs) >= 100:
        raise HTTPException(status_code=429, detail="Too many preflight checks are running; try again shortly")
    job_id = uuid.uuid4().hex
    _preflight_jobs[job_id] = {
        "status": "queued",
        "progress": 0,
        "stage": "queued",
        "result": None,
        "error": "",
    }

    async def _run() -> None:
        file_path: Path | None = None
        try:
            _preflight_jobs[job_id].update(
                status="running",
                stage="probing_vlm",
                progress=10,
            )
            status = await asyncio.to_thread(vlm_status)

            _preflight_jobs[job_id].update(stage="parsing", progress=30)
            upload_dir = _get_upload_dir()
            safe_name = f"{uuid.uuid4().hex}_{filename}"
            file_path = upload_dir / safe_name
            file_path.write_bytes(content)

            loop = asyncio.get_running_loop()
            doc = await loop.run_in_executor(
                None,
                lambda: parse_file(str(file_path), fast=True, vlm_config=build_vlm_config()),
            )
            file_path.unlink(missing_ok=True)

            _preflight_jobs[job_id].update(stage="checks", progress=80)
            result = run_preflight(
                doc.text,
                filename,
                profile,
                figure_count=len(doc.metadata.get("figures") or []),
                table_count=int(
                    doc.metadata.get("table_count")
                    or len(doc.metadata.get("tables") or [])
                ),
                vlm_status=status,
            )
            payload = result.model_dump(mode="json")
            payload["vlm_status"] = status
            payload["vlm_used"] = bool(doc.metadata.get("vlm_used"))
            _preflight_jobs[job_id].update(
                status="done",
                stage="done",
                progress=100,
                result=payload,
            )
        except Exception as exc:  # noqa: BLE001
            if file_path:
                file_path.unlink(missing_ok=True)
            logger.warning("Preflight job %s failed: %s", job_id, exc)
            _preflight_jobs[job_id].update(
                status="error",
                stage="error",
                progress=100,
                error=sanitize_error_message(exc),
            )

    start_background_task(_run())
    return {"job_id": job_id}


@router.get("/preflight/{job_id}")
async def preflight_status(job_id: str):
    job = _preflight_jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="unknown preflight job")
    return job

# ── Review Sessions ────────────────────────────────────

@router.post("/start-review")
@router.post("/sessions/upload")
@router.post("/review")
async def start_panel_review(
    file: UploadFile = File(...),
    conference: str = Form(...),
    model_map_json: str = Form("{}"),
    max_rounds: int = Form(2, ge=0, le=20),
    user_instructions: str = Form(""),
    skip_graph: bool = Form(False),
    fast_parse: bool = Form(False),
    inspect_graph: bool = Form(False),
    artifact_description_assumed_present: bool = Form(False),
    artifact_description_status: str = Form(""),
):
    """Create and start a full Paper Review session.

    Returns immediately with session_id. PDF parsing runs in the
    background so the UI can navigate to the session page. Docling
    handles layout extraction with optional VLM figure descriptions.
    """
    _session_manager = get_session_manager()
    _event_buses = get_event_buses()
    _pipeline_controls = get_pipeline_controls()

    try:
        profile = load_profile(conference)
    except FileNotFoundError:
        raise HTTPException(
            status_code=404, detail=f"Conference profile '{conference}' not found"
        )

    model_map = _parse_model_map(model_map_json)
    ad_status, ad_assumed_present = _artifact_status_metadata(
        artifact_description_status,
        assumed_present=artifact_description_assumed_present,
    )

    agent_configs = build_agent_configs(
        profile=profile,
        conference_slug=conference,
        model_map=model_map if model_map else None,
        user_instructions=user_instructions,
        artifact_description_assumed_present=ad_assumed_present,
        artifact_description_status=ad_status,
    )

    _require_ready(agent_configs, model_map, skip_graph=skip_graph, max_rounds=max_rounds)
    [(file_path, filename)] = await _save_paper_uploads([file])

    reviewer_ids = [k for k in agent_configs if k != "meta"]
    delib_config = build_deliberation_config(
        reviewer_ids=reviewer_ids, max_rounds=max_rounds,
    )

    session = await _session_manager.create(
        config={
            "agents": {k: v.model_dump() for k, v in agent_configs.items()},
            "model_map": model_map,
            "deliberation": delib_config.model_dump(),
            "metadata": {
                "type": "panel_review",
                "pipeline_mode": "full_review",
                "skip_graph": skip_graph,
                "fast_parse": fast_parse,
                "inspect_graph": inspect_graph,
                "upload_path": str(file_path),
                "user_instructions": user_instructions,
                "conference": conference,
                "filename": file.filename,
                "paper_title": "",
                "artifact_description_status": ad_status,
                "artifact_description_assumed_present": ad_assumed_present,
            },
        },
        app_name=_APP_NAME,
        app_version=_APP_VERSION,
    )

    bus = SessionEventBus()
    _event_buses[session.session_id] = bus
    ctl = PipelineControl()
    ctl.skip_gate = not inspect_graph
    _pipeline_controls[session.session_id] = ctl

    _start_pipeline_task(session.session_id, _parse_upload_and_run(
        session.session_id, file_path, file.filename, profile, model_map, agent_configs, bus, ctl,
        fast_parse=fast_parse, delib_config=delib_config, skip_graph=skip_graph,
    ), bus, ctl)

    return {
        "session_id": session.session_id,
        "status": "running",
        "conference": conference,
        "filename": file.filename,
        "agents": list(agent_configs.keys()),
        "stages": PipelineControl.STAGES,
    }

# ── Batch Upload ────────────────────────────────────

@router.post("/batch")
async def start_batch(
    files: list[UploadFile] = File(...),
    conference: str = Form(...),
    model_map_json: str = Form("{}"),
    fast_parse: bool = Form(True),
):
    """Upload N PDFs, create N sessions, build all graphs in parallel.

    Returns immediately with batch_id. Parsing and pipeline work
    runs in the background so the frontend can redirect instantly.
    """
    _session_manager = get_session_manager()
    _batch_manager = get_batch_manager()
    _event_buses = get_event_buses()
    _pipeline_controls = get_pipeline_controls()

    try:
        profile = load_profile(conference)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Conference profile '{conference}' not found")

    model_map = _parse_model_map(model_map_json)

    agent_configs = build_agent_configs(
        profile=profile, conference_slug=conference,
        model_map=model_map if model_map else None,
    )

    _require_ready(agent_configs, model_map, graph_only=True)
    saved_uploads = await _save_paper_uploads(files)
    batch = await _batch_manager.create(conference=conference)

    # Save files to disk and create sessions immediately (no parsing yet)
    pending: list[tuple[str, Path, str]] = []  # (session_id, file_path, filename)
    session_ids = []
    for file_path, filename in saved_uploads:

        session = await _session_manager.create(
            config={
                "agents": {k: v.model_dump() for k, v in agent_configs.items()},
                "model_map": model_map,
                "metadata": {
                    "type": "panel_review",
                    "pipeline_mode": "graph_only",
                    "conference": conference,
                    "filename": filename,
                    "upload_path": str(file_path),
                    "fast_parse": fast_parse,
                    "paper_title": "",
                },
            },
            app_name=_APP_NAME,
            app_version=_APP_VERSION,
        )
        session.batch_id = batch.batch_id
        await _session_manager.update(session)
        session_ids.append(session.session_id)
        pending.append((session.session_id, file_path, filename))

    batch.session_ids = session_ids
    await _batch_manager.update(batch)

    # Process papers sequentially in a single background task.
    # Local LLMs cannot handle parallel pipelines (each pipeline
    # already runs 4-way extraction internally).
    batch_bus = SessionEventBus()
    _event_buses[f"batch_{batch.batch_id}"] = batch_bus

    async def _run_batch_sequential() -> None:
        for index, (sid, file_path, filename) in enumerate(pending, 1):
            current = await _session_manager.get(sid)
            if not current or current.status == SessionStatus.STOPPED:
                continue
            bus = _event_buses.setdefault(sid, SessionEventBus())
            ctl = PipelineControl()
            ctl.skip_gate = True
            batch_bus.emit("batch_progress", {
                "current": index, "total": len(pending), "filename": filename, "session_id": sid,
            })
            config = build_deliberation_config(
                reviewer_ids=[key for key in agent_configs if key != "meta"], max_rounds=0,
            )
            await _start_pipeline_task(sid, _parse_upload_and_run(
                sid, file_path, filename, profile, model_map, agent_configs, bus, ctl,
                fast_parse=fast_parse, delib_config=config, graph_only=True,
            ), bus, ctl)
            finished = await _session_manager.get(sid)
            successful = finished and finished.status == SessionStatus.COMPLETED
            batch_bus.emit("paper_complete" if successful else "paper_failed", {
                "session_id": sid, "index": index, "total": len(pending), "filename": filename,
                "error": finished.error if finished else "Session missing",
            })
        await get_batch(batch.batch_id)
        batch_bus.emit("batch_complete", {"total": len(pending)})

    start_background_task(_run_batch_sequential())

    return {
        "batch_id": batch.batch_id,
        "session_count": len(session_ids),
        "session_ids": session_ids,
        "conference": conference,
        "status": "running",
    }

@router.get("/batch/{batch_id}")
async def get_batch(batch_id: str):
    """Aggregated status of all sessions in a batch."""
    _session_manager = get_session_manager()
    _batch_manager = get_batch_manager()

    batch = await _batch_manager.get(batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")

    session_statuses = []
    completed = 0
    failed = 0
    for sid in batch.session_ids:
        session = await _session_manager.get(sid)
        if not session:
            session_statuses.append({"session_id": sid, "status": "unknown"})
            continue
        entry = {
            "session_id": sid,
            "status": session.status if isinstance(session.status, str) else session.status.value,
            "filename": session.config.get("metadata", {}).get("filename", ""),
            "paper_title": session.config.get("metadata", {}).get("paper_title", ""),
            "pipeline_steps": session.pipeline_steps or {},
            "current_stage": session.current_stage or "",
        }
        if session.knowledge_graph:
            try:
                pg = KnowledgeGraph.model_validate(session.knowledge_graph)
                entry["node_count"] = len(pg.nodes)
                entry["edge_count"] = len(pg.edges)
            except Exception:
                pass
        session_statuses.append(entry)
        status_val = session.status if isinstance(session.status, str) else session.status.value
        if status_val == "completed":
            completed += 1
        elif status_val == "failed":
            failed += 1

    total = len(batch.session_ids)
    stopped = sum(
        1 for s in session_statuses
        if s.get("status") in ("stopped", "unknown")
    )
    terminal = completed + failed + stopped
    if completed == total:
        batch.status = "completed"
    elif failed == total:
        batch.status = "failed"
    elif terminal == total and failed > 0:
        batch.status = "partial"
    elif terminal == total and stopped > 0 and completed == 0:
        batch.status = "stopped"
    elif terminal == total:
        batch.status = "partial"
    else:
        batch.status = "running"
    await _batch_manager.update(batch)

    return {
        "batch_id": batch.batch_id,
        "conference": batch.conference,
        "status": batch.status,
        "created_at": batch.created_at.isoformat(),
        "total": total,
        "completed": completed,
        "failed": failed,
        "sessions": session_statuses,
    }

@router.get("/batches")
async def list_batches(limit: int = 20):
    """List recent batches."""
    _batch_manager = get_batch_manager()
    batches = await _batch_manager.list_batches(limit=limit)
    return {
        "batches": [
            {
                "batch_id": b.batch_id,
                "conference": b.conference,
                "status": b.status,
                "session_count": len(b.session_ids),
                "created_at": b.created_at.isoformat(),
            }
            for b in batches
        ]
    }

# ── Batch Review (Sequential Full Pipeline) ──────────

@router.post("/batch-review")
async def start_batch_review(
    files: list[UploadFile] = File(...),
    conference: str = Form(...),
    model_map_json: str = Form("{}"),
    max_rounds: int = Form(2, ge=0, le=20),
    user_instructions: str = Form(""),
    fast_parse: bool = Form(False),
    skip_graph: bool = Form(False),
    artifact_description_assumed_present: bool = Form(False),
    artifact_description_status: str = Form("not_provided_to_protoneo"),
):
    """Upload N PDFs, process each sequentially through the full pipeline.

    Unlike /api/panel/batch (graph-only), this runs graph + review for each
    paper with auto-advancing gates. Returns immediately with batch_id.
    """
    _session_manager = get_session_manager()
    _batch_manager = get_batch_manager()
    _event_buses = get_event_buses()
    _pipeline_controls = get_pipeline_controls()

    try:
        profile = load_profile(conference)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Conference profile '{conference}' not found")

    model_map = _parse_model_map(model_map_json)
    ad_status, ad_assumed_present = _artifact_status_metadata(
        artifact_description_status,
        assumed_present=artifact_description_assumed_present,
    )

    agent_configs = build_agent_configs(
        profile=profile, conference_slug=conference,
        model_map=model_map if model_map else None,
        user_instructions=user_instructions,
        artifact_description_assumed_present=ad_assumed_present,
        artifact_description_status=ad_status,
    )

    _require_ready(agent_configs, model_map, skip_graph=skip_graph, max_rounds=max_rounds)
    saved_uploads = await _save_paper_uploads(files)
    batch = await _batch_manager.create(conference=conference)

    pending: list[tuple[str, Path, str]] = []
    session_ids = []
    for file_path, filename in saved_uploads:

        reviewer_ids = [k for k in agent_configs if k != "meta"]
        delib_config = build_deliberation_config(
            reviewer_ids=reviewer_ids, max_rounds=max_rounds,
        )

        session = await _session_manager.create(
            config={
                "agents": {k: v.model_dump() for k, v in agent_configs.items()},
                "model_map": model_map,
                "deliberation": delib_config.model_dump(),
                "metadata": {
                    "type": "panel_review",
                    "pipeline_mode": "full_review",
                    "conference": conference,
                    "filename": filename,
                    "upload_path": str(file_path),
                    "fast_parse": fast_parse,
                    "skip_graph": skip_graph,
                    "user_instructions": user_instructions,
                    "paper_title": "",
                    "artifact_description_status": ad_status,
                    "artifact_description_assumed_present": ad_assumed_present,
                },
            },
            app_name=_APP_NAME,
            app_version=_APP_VERSION,
        )
        session.batch_id = batch.batch_id
        await _session_manager.update(session)
        session_ids.append(session.session_id)
        pending.append((session.session_id, file_path, filename))

    batch.session_ids = session_ids
    await _batch_manager.update(batch)

    batch_bus = SessionEventBus()
    _event_buses[f"batch_{batch.batch_id}"] = batch_bus

    async def _run_batch_review_sequential() -> None:
        for index, (sid, file_path, filename) in enumerate(pending, 1):
            current = await _session_manager.get(sid)
            if not current or current.status == SessionStatus.STOPPED:
                continue
            bus = _event_buses.setdefault(sid, SessionEventBus())
            ctl = PipelineControl()
            ctl.skip_gate = True
            batch_bus.emit("batch_progress", {
                "current": index, "total": len(pending), "filename": filename, "session_id": sid,
            })
            config = build_deliberation_config(
                reviewer_ids=[key for key in agent_configs if key != "meta"], max_rounds=max_rounds,
            )
            await _start_pipeline_task(sid, _parse_upload_and_run(
                sid, file_path, filename, profile, model_map, agent_configs, bus, ctl,
                fast_parse=fast_parse, delib_config=config, graph_only=False, skip_graph=skip_graph,
            ), bus, ctl)
            finished = await _session_manager.get(sid)
            successful = finished and finished.status == SessionStatus.COMPLETED
            batch_bus.emit("paper_complete" if successful else "paper_failed", {
                "session_id": sid, "index": index, "total": len(pending), "filename": filename,
                "error": finished.error if finished else "Session missing",
            })
        await get_batch(batch.batch_id)
        batch_bus.emit("batch_complete", {"total": len(pending)})

    start_background_task(_run_batch_review_sequential())

    return {
        "batch_id": batch.batch_id,
        "session_count": len(session_ids),
        "session_ids": session_ids,
        "conference": conference,
        "status": "running",
        "mode": "full_review",
    }

# ── Retry Endpoints ───────────────────────────────────

@router.post("/sessions/{session_id}/retry")
async def retry_session(session_id: str):
    """Retry a failed or stopped session from the last completed step."""
    _session_manager = get_session_manager()
    _event_buses = get_event_buses()
    _pipeline_controls = get_pipeline_controls()

    session = await _session_manager.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    status_val = session.status if isinstance(session.status, str) else session.status.value
    if status_val not in ("failed", "stopped"):
        raise HTTPException(
            status_code=409,
            detail=f"Session is '{status_val}', only failed or stopped sessions can be retried",
        )

    conference_slug = session.config.get("metadata", {}).get("conference", "adaptive")
    try:
        profile = load_profile(conference_slug)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Conference '{conference_slug}' not found")

    agent_configs_raw = session.config.get("agents", {})
    agent_configs = {k: AgentConfig(**v) for k, v in agent_configs_raw.items()}
    delib_config = DeliberationConfig(**session.config.get("deliberation", {}))
    pipeline_mode = _session_pipeline_mode(session)

    # Reconstruct document from persisted data
    doc_text = session.document_text or session.document_markdown
    doc_md = session.document_markdown or ""
    filename = session.config.get("metadata", {}).get("filename", "paper.pdf")
    if not doc_text and pipeline_mode != "imported_graph_review":
        metadata = session.config.get("metadata", {})
        upload_path = Path(metadata.get("upload_path") or "")
        if not upload_path.is_file():
            raise HTTPException(status_code=400, detail="Neither parsed paper text nor the original upload is available")
        bus = _event_buses.setdefault(session_id, SessionEventBus())
        bus.reset()
        ctl = PipelineControl()
        ctl.skip_gate = True
        session.status, session.error = SessionStatus.RUNNING, None
        await _session_manager.update(session)
        _start_pipeline_task(session_id, _parse_upload_and_run(
            session_id, upload_path, filename, profile, _saved_model_map(session), agent_configs, bus, ctl,
            fast_parse=bool(metadata.get("fast_parse")), delib_config=delib_config,
            graph_only=pipeline_mode == "graph_only", skip_graph=bool(metadata.get("skip_graph")),
        ), bus, ctl)
        return {"session_id": session_id, "status": "running", "action": "retry_parse"}

    from protoneo.agents.types import Document as _Doc
    doc = _Doc(
        document_id=uuid.uuid4().hex,
        filename=filename,
        text=doc_text or "",
        markdown=doc_md,
    )

    model_map_raw = _saved_model_map(session)

    session.status = SessionStatus.RUNNING
    session.error = None
    await _session_manager.update(session)

    bus = _event_buses.setdefault(session_id, SessionEventBus())
    bus.reset()
    ctl = PipelineControl()
    _pipeline_controls[session_id] = ctl

    if pipeline_mode == "imported_graph_review" and session.knowledge_graph:
        _start_pipeline_task(session_id, _run_review_only_pipeline(
            session_id,
            profile,
            agent_configs,
            delib_config,
            bus,
            ctl,
        ), bus, ctl)
        return {"session_id": session_id, "status": "running", "action": "retry"}

    # Full-review retries should continue through the review stage without
    # stopping at the pre-review gate.
    graph_only = pipeline_mode == "graph_only"
    if not graph_only:
        ctl.skip_gate = True
    _start_pipeline_task(session_id, _run_graph_pipeline(
        session_id, doc, profile, model_map_raw,
        agent_configs, bus, ctl,
        delib_config=delib_config,
        graph_only=graph_only,
        skip_graph=bool(session.config.get("metadata", {}).get("skip_graph")),
    ), bus, ctl)

    return {"session_id": session_id, "status": "running", "action": "retry"}

@router.post("/batch/{batch_id}/retry-failed")
async def retry_failed_in_batch(batch_id: str):
    """Retry all failed sessions in a batch sequentially."""
    _session_manager = get_session_manager()
    _batch_manager = get_batch_manager()
    _event_buses = get_event_buses()
    _pipeline_controls = get_pipeline_controls()

    batch = await _batch_manager.get(batch_id)
    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")

    failed_sids = []
    for sid in batch.session_ids:
        session = await _session_manager.get(sid)
        if session:
            status_val = session.status if isinstance(session.status, str) else session.status.value
            if status_val in ("failed", "stopped"):
                failed_sids.append(sid)

    if not failed_sids:
        return {"batch_id": batch_id, "retried": 0, "message": "No failed sessions to retry"}

    batch_bus = SessionEventBus()
    _event_buses[f"batch_{batch_id}"] = batch_bus

    async def _retry_failed_sequential() -> None:
        for index, sid in enumerate(failed_sids, 1):
            batch_bus.emit("batch_progress", {
                "current": index, "total": len(failed_sids), "session_id": sid, "action": "retry",
            })
            try:
                await retry_session(sid)
                control = _pipeline_controls.get(sid)
                if control and control._task:
                    await control._task
                finished = await _session_manager.get(sid)
                successful = finished and finished.status == SessionStatus.COMPLETED
                batch_bus.emit("paper_complete" if successful else "paper_failed", {
                    "session_id": sid, "index": index, "total": len(failed_sids),
                    "error": finished.error if finished else "Session missing",
                })
            except Exception as exc:
                batch_bus.emit("paper_failed", {"session_id": sid, "error": sanitize_error_message(exc)})
        await get_batch(batch_id)
        batch_bus.emit("batch_complete", {"total": len(failed_sids)})

    start_background_task(_retry_failed_sequential())

    return {
        "batch_id": batch_id,
        "retried": len(failed_sids),
        "session_ids": failed_sids,
        "status": "running",
    }

# ── Launch Review on Existing Graph ─────────────────

class LaunchReviewBody(BaseModel):
    model_map: dict[str, Any] = Field(default_factory=dict)
    conference: str = ""
    max_rounds: int | None = Field(default=None, ge=0, le=20)
    user_instructions: str = ""
    artifact_description_assumed_present: bool = False
    artifact_description_status: str = ""
    context_mode: str = ReviewContextMode.MARKDOWN_PLUS_STRUCTURED_GRAPH_EVIDENCE.value
    execute_live: bool = False

@router.post("/sessions/{session_id}/launch-review")
async def launch_review(session_id: str, body: LaunchReviewBody | None = None):
    """Launch reviews on a session that already has a completed graph.

    Accepts optional body with new model_map, conference, max_rounds,
    and user_instructions to override the original session config.
    """
    _session_manager = get_session_manager()
    _event_buses = get_event_buses()
    _pipeline_controls = get_pipeline_controls()

    session = await _session_manager.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    if not session.knowledge_graph:
        raise HTTPException(status_code=400, detail="Session has no graph. Build or import a graph first.")

    if session_id in _pipeline_controls or session.status == SessionStatus.RUNNING:
        raise HTTPException(status_code=409, detail="Session already has an active pipeline")

    # Allow overriding conference for the review
    conference_slug = (body.conference if body and body.conference
                      else session.config.get("metadata", {}).get("conference", "adaptive"))
    try:
        profile = load_profile(conference_slug)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Conference profile '{conference_slug}' not found")

    metadata = session.config.setdefault("metadata", {})
    existing_status = str(metadata.get("artifact_description_status") or "")
    ad_status, ad_assumed_present = _artifact_status_metadata(
        body.artifact_description_status if body else "",
        assumed_present=body.artifact_description_assumed_present if body else False,
        existing=existing_status,
    )

    # Rebuild agent configs with new model_map or review metadata if provided.
    if body and (
        body.model_map
        or body.conference
        or body.user_instructions
        or body.artifact_description_assumed_present
        or body.artifact_description_status
    ):
        agent_configs = build_agent_configs(
            profile=profile, conference_slug=conference_slug,
            model_map=body.model_map if body.model_map else None,
            user_instructions=body.user_instructions,
            artifact_description_assumed_present=ad_assumed_present,
            artifact_description_status=ad_status,
        )
        # Persist the new config
        session.config["agents"] = {k: v.model_dump() for k, v in agent_configs.items()}
        if body.user_instructions:
            metadata["user_instructions"] = body.user_instructions
        metadata["artifact_description_status"] = ad_status
        metadata["artifact_description_assumed_present"] = ad_assumed_present
        metadata["context_mode"] = ReviewContextMode.coerce(body.context_mode).value
        await _session_manager.update(session)
    else:
        agent_configs_raw = session.config.get("agents", {})
        agent_configs = {k: AgentConfig(**v) for k, v in agent_configs_raw.items()}
        if body:
            metadata["context_mode"] = ReviewContextMode.coerce(body.context_mode).value
            await _session_manager.update(session)
    metadata["conference"] = conference_slug
    metadata["pipeline_mode"] = "imported_graph_review"
    metadata["artifact_description_status"] = ad_status
    metadata["artifact_description_assumed_present"] = ad_assumed_present
    delib_raw = session.config.get("deliberation", {})
    if delib_raw and delib_raw.get("phases"):
        delib_config = DeliberationConfig(**delib_raw)
    else:
        reviewer_ids = [k for k in agent_configs if k != "meta"]
        delib_config = build_deliberation_config(
            reviewer_ids=reviewer_ids,
            max_rounds=body.max_rounds if body and body.max_rounds is not None else 2,
        )
    if body and (body.max_rounds is not None or body.conference or body.model_map):
        previous_rounds = next((p.max_rounds for p in delib_config.phases if p.mode == "round_robin"), 2)
        delib_config = build_deliberation_config(
            reviewer_ids=[key for key in agent_configs if key != "meta"],
            max_rounds=body.max_rounds if body.max_rounds is not None else previous_rounds,
        )
    _require_ready(agent_configs, {}, skip_graph=True,
                   max_rounds=next((p.max_rounds for p in delib_config.phases if p.mode == "round_robin"), 0))
    session.config["deliberation"] = delib_config.model_dump()

    pg = KnowledgeGraph.model_validate(session.knowledge_graph)

    ctx = _session_manager.get_context(session_id)
    doc_text = session.document_text or (ctx.documents[0].text if ctx.documents else "")

    doc_markdown = session.document_markdown or ""
    doc_proxy = _MinimalDoc(doc_text, doc_markdown, session.config.get("metadata", {}).get("filename", "paper.pdf"))
    user_message = build_user_message(doc_proxy, profile)
    context_payload = build_review_context_payload(user_message, pg)
    context_mode = ReviewContextMode.coerce(
        body.context_mode if body else metadata.get("context_mode", "")
    )
    enriched_message = context_payload.render_for_independent_review(context_mode)
    context_audit = build_context_audit_artifact(
        context_payload=context_payload,
        agent_configs=agent_configs,
        deliberation_config=delib_config,
        active_mode=context_mode,
        include_prompt_text=True,
    )
    if not hasattr(session, "app_data") or session.app_data is None:
        session.app_data = {}
    session.app_data["review_context_audit"] = context_audit
    await _session_manager.update(session)

    if not (body and body.execute_live):
        return {
            "session_id": session_id,
            "status": "ready_for_live_review",
            "stage": "offline_context_audit",
            "live_execution_required": True,
            "message": "Context audit rendered. Resubmit with execute_live=true to launch model reviewers.",
            "context_audit": summarize_context_audit(context_audit),
        }

    # Reuse an existing bus so a page that opened the WebSocket before
    # launching an imported-graph review keeps receiving reviewer events.
    bus = _event_buses.get(session_id)
    if not bus:
        bus = SessionEventBus()
        _event_buses[session_id] = bus
    bus.reset()
    ctl = PipelineControl()
    _pipeline_controls[session_id] = ctl

    session.status = SessionStatus.RUNNING
    session.error = None
    session.result = None
    for key in ("final_review", "review_packet", "rendered_prompts"):
        session.app_data.pop(key, None)
    session.checkpoints = [cp for cp in session.checkpoints if cp.stage_name not in {"independent_review", "deliberation", "meta_review"}]
    session.current_stage = "review"
    session.pipeline_steps["independent_reviews"] = StepState(
        status="running",
        model_used=", ".join(
            sorted({cfg.model for key, cfg in agent_configs.items() if key != "meta" and cfg.model})
        ),
    )
    await _session_manager.update(session)

    async def _run_review_only(sid: str) -> None:
        try:
            ctl.enter_stage("review")
            bus.emit("stage_started", {
                "stage": "review", "step": "independent_reviews",
                "message": "Starting peer review...",
            })

            ctl.enter_step("independent_reviews")
            bus.emit("step_started", {
                "stage": "review", "step": "independent_reviews",
                "message": "Starting independent peer reviews...",
            })

            result = await _run_review_stage(
                sid, agent_configs, delib_config,
                enriched_message, bus, ctl, pg,
                context_payload=context_payload,
                context_mode=context_mode,
            )

            sess = await _session_manager.get(sid)
            if sess:
                sess.knowledge_graph = pg.model_dump(mode="json")
                sess.current_stage = "post_review"
                sess.status = SessionStatus.COMPLETED
                await _session_manager.update(sess)

            get_session_graphs()[sid] = pg.to_d3_format()
            ctl.stage_done("review")
            bus.emit("stage_complete", {"stage": "review"})
            bus.emit("completed", {"result": sess.result if sess else {}})

        except asyncio.CancelledError:
            raise
        except Exception as e:
            error = sanitize_error_message(e)
            logger.error("Review failed for session %s: %s", sid, error, exc_info=True)
            raise
        finally:
            get_pipeline_controls().pop(sid, None)

    _start_pipeline_task(session_id, _run_review_only(session_id), bus, ctl)

    return {
        "session_id": session_id,
        "status": "running",
        "stage": "review",
    }

# ── Post-Review: Refine, Score Lightpass, Persist ──

_FIELD_LABELS = {
    "paper_summary": "Paper Summary",
    "strengths": "Strengths",
    "weaknesses": "Weaknesses",
    "comments_for_authors": "Comments for Authors",
    "comments_for_pc": "Comments for PC",
}

def _session_graph(session) -> KnowledgeGraph | None:
    """Best-effort KnowledgeGraph from a session, or None if not reconstructable."""
    if not getattr(session, "knowledge_graph", None):
        return None
    try:
        pg = KnowledgeGraph.model_validate(session.knowledge_graph)
        return pg if pg.nodes else None
    except Exception:
        return None


def _build_review_context(session, graph: KnowledgeGraph | None = None) -> str:
    """Assemble the grounded PC Chair / refinement context.

    Includes the current final review, independent reviews and the
    deliberation transcript (kept separate so the chair can reason about the
    committee process), structured graph evidence and the visual evidence
    ledger, and the paper markdown. This is what lets the chair argue either
    side of a conclusion from the paper itself.
    """
    parts: list[str] = []
    result = session.result or {}
    paper_md = session.document_markdown or session.document_text

    final_review = result.get("final_review") or result.get("pc_chair_review")
    if final_review:
        parts.append(
            "## Current Final Review (official draft to edit)\n\n"
            + json.dumps(sanitize_final_review(final_review), indent=2, ensure_ascii=False)
        )

    independent: list[str] = []
    deliberation: list[str] = []
    meta_outputs: list[str] = []
    for phase in result.get("phases", []):
        name = phase.get("phase_name", "")
        for output in phase.get("outputs", []):
            role = output.get("agent_role", "reviewer")
            content = output.get("content", "")
            if not content:
                continue
            if name == "independent_review":
                independent.append(f"### {role}\n{content}")
            elif name == "deliberation":
                rnd = (output.get("metadata") or {}).get("round", "?")
                deliberation.append(f"### Round {rnd} — {role}\n{content}")
            elif name == "meta_review":
                meta_outputs.append(f"### {role}\n{content}")
    if independent:
        parts.append("## Independent Reviews\n\n" + "\n\n---\n\n".join(independent))
    if deliberation:
        parts.append("## Deliberation Transcript\n\n" + "\n\n---\n\n".join(deliberation))
    if meta_outputs:
        parts.append("## Meta-Review Synthesis\n\n" + "\n\n---\n\n".join(meta_outputs))

    if graph is None:
        graph = _session_graph(session)
    if graph is not None:
        try:
            payload = build_review_context_payload(paper_md or "", graph)
            graph_sections = [
                payload.graph_policy,
                payload.structured_graph_analysis,
                payload.visual_evidence_ledger,
            ]
            if payload.deliberation_fact_digest:
                graph_sections.append(
                    "### Graph Relationship Facts\n\n" + payload.deliberation_fact_digest
                )
            graph_block = "\n\n".join(s.strip() for s in graph_sections if s and s.strip())
            if graph_block:
                parts.append("## Knowledge Graph Evidence\n\n" + graph_block)
        except Exception:
            graph = None
    if graph is None and getattr(session, "knowledge_graph", None):
        gs = session.knowledge_graph.get("summary", "")
        if gs:
            parts.append(f"## Knowledge Graph Summary\n\n{gs}")

    if paper_md:
        parts.append(f"## Paper Content\n\n{paper_md}")
    return "\n\n".join(parts)

def _resolve_chat_model(session) -> str:
    """Pick the model for post-review interactions from session config."""
    agent_cfgs = session.config.get("agents", {})
    meta_cfg = agent_cfgs.get("meta", {})
    if isinstance(meta_cfg, dict) and meta_cfg.get("model"):
        return meta_cfg["model"]
    for cfg in agent_cfgs.values():
        if isinstance(cfg, dict) and cfg.get("model"):
            return cfg["model"]
    return ""

class RefineFieldRequest(BaseModel):
    field: str
    instruction: str
    current_fields: dict[str, Any] = Field(default_factory=dict)

@router.post("/sessions/{session_id}/refine-field")
async def refine_field(session_id: str, body: RefineFieldRequest):
    """Stream a refined version of one review field via WebSocket."""
    _session_manager = get_session_manager()
    _llm_client = get_llm_client()
    _event_buses = get_event_buses()

    session = await _session_manager.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if not session.result:
        raise HTTPException(status_code=409, detail="No review results")

    context = _build_review_context(session)
    chat_model = _resolve_chat_model(session)

    label = _FIELD_LABELS.get(body.field, body.field)
    current = body.current_fields.get(body.field, "")

    system_prompt = (
        "You are editing one field of the unified final review. "
        "Output ONLY the revised text for "
        "this field. No JSON wrapper, no field label, just plain text.\n\n"
        + context
    )
    user_msg = (
        f'Revise the "{label}" field.\n\n'
        f"Current content:\n{current}\n\n"
        f"Instruction: {body.instruction}\n\n"
        "Current review state for consistency:\n"
        + "\n".join(
            f"[{k}]: {v}" for k, v in body.current_fields.items()
            if isinstance(v, str) and k != body.field
        )
    )

    bus = _event_buses.get(session_id)
    if not bus:
        bus = SessionEventBus()
        _event_buses[session_id] = bus

    bus.emit("refine_start", {"field": body.field, "model": chat_model})

    async def _stream():
        try:
            response = ""
            async for chunk in _llm_client.stream(
                model=chat_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_msg},
                ],
                session_id=session_id,
            ):
                response += chunk
                bus.emit("refine_token", {"field": body.field, "chunk": chunk})
            bus.emit("refine_done", {
                "field": body.field, "content": response.strip(),
                "model": chat_model,
            })
        except Exception as e:
            logger.error("Refine failed for %s/%s: %s", session_id, body.field, e)
            bus.emit("refine_error", {"field": body.field, "detail": str(e)})

    start_background_task(_stream())
    return {"status": "streaming", "field": body.field, "model": chat_model}

class ScoreLightpassRequest(BaseModel):
    new_score: int
    new_label: str
    current_fields: dict[str, Any] = Field(default_factory=dict)

@router.post("/sessions/{session_id}/score-lightpass")
async def score_lightpass(session_id: str, body: ScoreLightpassRequest):
    """Suggest field edits after a score change. Returns suggestions dict."""
    _session_manager = get_session_manager()
    _llm_client = get_llm_client()

    session = await _session_manager.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if not session.result:
        raise HTTPException(status_code=409, detail="No review results")

    context = _build_review_context(session)
    chat_model = _resolve_chat_model(session)

    system_prompt = (
        "You are calibrating the unified final review after the overall "
        "merit score changed. Review the text fields and suggest minimal "
        "edits so the tone and substance align with the new score. "
        "Only change fields where the current text contradicts the new score.\n\n"
        + context
    )

    fields_text = "\n\n".join(
        f"### {k}\n{v}" for k, v in body.current_fields.items()
        if isinstance(v, str) and v
    )
    user_msg = (
        f"The overall merit score is now {body.new_score} ({body.new_label}).\n\n"
        f"Current review fields:\n{fields_text}\n\n"
        "Return a JSON object mapping field names to their suggested new content. "
        "Only include fields that need changes. If nothing needs changing, "
        'return {}. Output ONLY the JSON object.'
    )

    try:
        response = ""
        async for chunk in _llm_client.stream(
            model=chat_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_msg},
            ],
            session_id=session_id,
        ):
            response += chunk

        import re as _re
        suggestions = {}
        match = _re.search(r"\{[\s\S]*\}", response)
        if match:
            try:
                suggestions = json.loads(match.group())
            except json.JSONDecodeError:
                pass

        return {"suggestions": suggestions, "model": chat_model}

    except Exception as e:
        logger.error("Score lightpass failed for %s: %s", session_id, e)
        raise HTTPException(status_code=500, detail=f"Lightpass failed: {e}")

class UpdateFinalReviewRequest(BaseModel):
    final_review: dict[str, Any]

@router.post("/sessions/{session_id}/update-final-review")
async def update_final_review(session_id: str, body: UpdateFinalReviewRequest):
    """Persist manual edits to the final review fields."""
    _session_manager = get_session_manager()
    session = await _session_manager.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if not session.result:
        raise HTTPException(status_code=409, detail="No review results")

    final_review = sanitize_final_review(body.final_review)
    conference = session.config.get("metadata", {}).get("conference", "")
    profile = load_profile(conference)
    for key, scale in (("overall_merit", profile.review_form.overall_merit),
                       ("final_recommendation", profile.review_form.overall_merit),
                       ("reviewer_expertise", profile.review_form.reviewer_expertise)):
        rating = final_review.get(key, {})
        score = rating.get("score")
        if score is None:
            continue
        if type(score) is not int or not scale.scale[0] <= score <= scale.scale[1]:
            raise HTTPException(status_code=422, detail=f"{key} must be an integer from {scale.scale[0]} to {scale.scale[1]}")
        if score in scale.labels:
            rating["label"] = scale.labels[score]
    merit = final_review.get("overall_merit", {}).get("score")
    recommendation = final_review.get("final_recommendation", {}).get("score")
    if merit is not None and recommendation is not None and merit != recommendation:
        raise HTTPException(status_code=422, detail="Overall merit and final recommendation must agree")
    session.result["final_review"] = final_review
    session.result["pc_chair_review"] = final_review
    session.app_data["final_review"] = final_review
    session.app_data.pop("review_packet", None)
    await _session_manager.update(session)
    return {"status": "saved", "final_review": final_review}


class PCChairChatRequest(BaseModel):
    message: str
    current_review: dict[str, Any] = Field(default_factory=dict)
    apply_edits: bool = False
    user_role: str = "chair_editor"
    focused_artifact: dict[str, Any] | None = None
    selected_review_field: str = ""
    selected_review_excerpt: str = ""


def _merge_review_patch(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base or {})
    for key, value in (patch or {}).items():
        if value is None:
            continue
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            nested = dict(merged[key])
            nested.update(value)
            merged[key] = nested
        else:
            merged[key] = value
    return merged


_PROTECTED_REVIEW_DECISION_FIELDS = {
    "overall_merit",
    "final_recommendation",
    "recommended_action",
    "confidence",
    "level_of_confidence",
    "reviewer_expertise",
    "level_of_expertise",
    "best_paper_consideration",
    "relevance",
    "technical_soundness",
    "technical_importance",
    "originality",
    "quality_of_presentation",
}

_PROTECTED_REVIEW_DECISION_SUBFIELDS = {
    "score",
    "label",
    "nominate",
    "recommendation",
    "status",
}


def _pc_chair_role_guidance(user_role: str) -> str:
    role = (user_role or "chair_editor").strip().lower()
    if role == "author":
        return (
            "Current user stance: paper author. Be transparent about author-facing "
            "review rationale and revision guidance, but do not expose confidential "
            "PC comments, deliberation mechanics, reviewer identities beyond roles, "
            "graph internals, tool traces, or private committee process."
        )
    if role == "human_reviewer":
        return (
            "Current user stance: fellow human reviewer. Help them inspect evidence, "
            "consistency, disagreement handling, and wording. Preserve the official "
            "draft unless they explicitly ask for an edit."
        )
    if role == "conference_organizer":
        return (
            "Current user stance: conference organizer. Emphasize auditability, "
            "policy consistency, artifact readiness, and process risk without "
            "turning private graph/tool details into author-facing prose."
        )
    return (
        "Current user stance: chair/editor. Act as an exacting post-review editor "
        "and advisor for finalizing the structured review."
    )


def _decision_change_explicitly_requested(message: str) -> bool:
    text = (message or "").lower()
    verbs = (
        "change",
        "set",
        "update",
        "raise",
        "lower",
        "increase",
        "decrease",
        "adjust",
        "revise",
        "switch",
    )
    targets = (
        "score",
        "rating",
        "soundness",
        "originality",
        "relevance",
        "importance",
        "merit",
        "recommendation",
        "recommended action",
        "confidence",
        "expertise",
        "best paper",
        "award",
        "nomination",
        "accept",
        "reject",
        "borderline",
    )
    return any(v in text for v in verbs) and any(t in text for t in targets)


def _filter_protected_review_patch(
    patch: dict[str, Any],
    *,
    message: str,
) -> tuple[dict[str, Any], list[str]]:
    """Prevent accidental decision-field changes unless explicitly requested."""
    if _decision_change_explicitly_requested(message):
        return patch, []

    filtered: dict[str, Any] = {}
    blocked: list[str] = []
    for key, value in (patch or {}).items():
        if key in _PROTECTED_REVIEW_DECISION_FIELDS:
            if not isinstance(value, dict):
                blocked.append(key)
                continue
            allowed_nested = {
                subkey: subvalue
                for subkey, subvalue in value.items()
                if subkey not in _PROTECTED_REVIEW_DECISION_SUBFIELDS
            }
            blocked_nested = [
                subkey
                for subkey in value
                if subkey in _PROTECTED_REVIEW_DECISION_SUBFIELDS
            ]
            if blocked_nested:
                blocked.extend(f"{key}.{subkey}" for subkey in blocked_nested)
            if allowed_nested:
                filtered[key] = allowed_nested
            continue
        filtered[key] = value
    return filtered, blocked


def _focused_artifact_text(artifact: dict[str, Any] | None) -> str:
    if not isinstance(artifact, dict) or not artifact:
        return "No focused artifact selected."
    safe = {
        "id": artifact.get("id", ""),
        "type": artifact.get("type", ""),
        "label": artifact.get("label", ""),
        "summary": artifact.get("summary", ""),
        "excerpt": artifact.get("excerpt", ""),
        "metadata": artifact.get("metadata", {}),
    }
    return json.dumps(safe, indent=2, ensure_ascii=False)


def _pc_chair_system_prompt(session, context: str, user_role: str) -> str:
    metadata = session.config.get("metadata", {}) if session.config else {}
    conference_slug = metadata.get("conference", "adaptive")
    venue_prompt = ""
    try:
        venue_prompt = load_role_prompt(conference_slug, "pc_chair")
    except FileNotFoundError:
        venue_prompt = ""

    base_prompt = venue_prompt or (
        "You are the ProtoNeo post-review PC Chair after the Meta-Reviewer has "
        "produced the official structured review draft. You are an interactive "
        "editor and advisor, not a second meta-reviewer."
    )
    return (
        f"{base_prompt}\n\n"
        "## Interactive Workspace Policy\n\n"
        f"{_pc_chair_role_guidance(user_role)}\n\n"
        "- Preserve the committee judgment produced by the Meta-Reviewer unless "
        "the human explicitly asks you to change it.\n"
        "- Do not invent evidence, new experiments, or new reviewer positions.\n"
        "- Do not change scores, recommendation labels, confidence, expertise, "
        "or award nominations unless explicitly requested.\n"
        "- Keep graph internals, graph IDs, and tool mechanics out of author-facing prose.\n"
        "- Return only small, auditable patches for fields that should change.\n\n"
        "Return ONLY strict JSON with this shape:\n"
        "{\n"
        '  "reply": "short conversational response to the human",\n'
        '  "edit_summary": ["short descriptions of edits proposed"],\n'
        '  "final_review_patch": {},\n'
        '  "citations": [],\n'
        '  "focused_artifacts": [],\n'
        '  "needs_user_decision": false\n'
        "}\n\n"
        "`final_review_patch` must include only fields that should change. "
        "Leave it empty when answering a question.\n\n"
        "Available review context follows.\n\n"
        f"{context}"
    )


_PC_CHAIR_QUERY_TYPES = {
    "overview",
    "claims_without_support",
    "methods_evaluation",
    "baselines",
    "claim_evidence",
    "section_coverage",
    "entity",
}


async def _run_pc_chair_tool_calls(
    tool_calls: Any,
    graph: KnowledgeGraph | None,
) -> list[dict[str, Any]]:
    """Run the chair's requested query_graph calls deterministically (bounded)."""
    if not isinstance(tool_calls, list) or not tool_calls or graph is None:
        return []
    registry = create_tool_registry(graph=graph)
    results: list[dict[str, Any]] = []
    for call in tool_calls[:5]:
        if not isinstance(call, dict):
            continue
        query_type = str(call.get("query_type") or call.get("name") or "").strip()
        if query_type not in _PC_CHAIR_QUERY_TYPES:
            continue
        target = str(call.get("target") or "")
        try:
            result = await registry.dispatch(
                "query_graph", query_type=query_type, target=target
            )
            results.append({
                "query_type": query_type,
                "target": target,
                "result": result.data,
            })
        except Exception as exc:  # noqa: BLE001
            results.append({"query_type": query_type, "target": target, "error": str(exc)})
    return results


def _tool_results_as_citations(tool_results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Turn graph query results into citation/proof entries for the UI."""
    citations: list[dict[str, Any]] = []
    for entry in tool_results or []:
        if entry.get("error"):
            continue
        data = entry.get("result") or {}
        citations.append({
            "source": "query_graph",
            "query_type": entry.get("query_type", ""),
            "target": entry.get("target", ""),
            "summary": data.get("summary", ""),
            "count": data.get("count", 0),
        })
    return citations


@router.post("/sessions/{session_id}/pc-chair-chat")
async def pc_chair_chat(session_id: str, body: PCChairChatRequest):
    """Chat with the post-review PC Chair and optionally apply bounded edits."""
    _session_manager = get_session_manager()
    _llm_client = get_llm_client()

    session = await _session_manager.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if not session.result:
        raise HTTPException(status_code=409, detail="No review results")
    if not hasattr(session, "app_data") or session.app_data is None:
        session.app_data = {}

    message = body.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Message is required")

    base_review = sanitize_final_review(
        body.current_review
        or session.result.get("pc_chair_review")
        or session.result.get("final_review")
        or {}
    )
    original_review = json.dumps(session.result.get("final_review") or session.result.get("pc_chair_review") or {}, sort_keys=True)
    chat_model = _resolve_chat_model(session)
    if not chat_model:
        raise HTTPException(status_code=409, detail="No model configured for PC Chair")

    history = list(session.app_data.get("pc_chair_chat", [])) if session.app_data else []
    compact_history = history[-8:]
    chair_graph = _session_graph(session)
    context = _build_review_context(session, chair_graph)
    focused_artifact = body.focused_artifact if isinstance(body.focused_artifact, dict) else None
    user_msg = (
        "Current editable final review JSON:\n"
        + json.dumps(base_review, indent=2, ensure_ascii=False)
        + "\n\nRecent PC Chair conversation:\n"
        + json.dumps(compact_history, indent=2, ensure_ascii=False)
        + "\n\nUser role/persona:\n"
        + (body.user_role or "chair_editor")
        + "\n\nFocused artifact JSON:\n"
        + _focused_artifact_text(focused_artifact)
        + "\n\nSelected review field:\n"
        + (body.selected_review_field or "")
        + "\n\nSelected review excerpt:\n"
        + (body.selected_review_excerpt or "")
        + "\n\nHuman request:\n"
        + message
    )

    try:
        response = await _llm_client.complete(
            model=chat_model,
            messages=[
                {"role": "system", "content": _pc_chair_system_prompt(session, context, body.user_role)},
                {"role": "user", "content": user_msg},
            ],
            session_id=session_id,
            max_tokens=4096,
            temperature=0.2,
            phase_policy="meta_synthesis",
        )
    except Exception as e:
        logger.error("PC Chair chat failed for %s: %s", session_id, e, exc_info=True)
        raise HTTPException(status_code=500, detail=f"PC Chair chat failed: {sanitize_error_message(e)}")

    parsed = extract_json_object(
        response.content,
        required_keys={"reply", "final_review_patch", "edit_summary"},
    )
    if not parsed:
        parsed = {
            "reply": response.content.strip(),
            "edit_summary": [],
            "final_review_patch": {},
            "needs_user_decision": True,
        }

    # Bounded query_graph tool loop: if the chair asked for graph facts, run
    # them deterministically and re-prompt once so its claims are grounded.
    tool_results = await _run_pc_chair_tool_calls(parsed.get("tool_calls"), chair_graph)
    if tool_results:
        followup = (
            user_msg
            + "\n\nGraph query results (use these as grounded facts and cite them in citations):\n"
            + json.dumps(tool_results, indent=2, ensure_ascii=False)
        )
        try:
            response = await _llm_client.complete(
                model=chat_model,
                messages=[
                    {"role": "system", "content": _pc_chair_system_prompt(session, context, body.user_role)},
                    {"role": "user", "content": followup},
                ],
                session_id=session_id,
                max_tokens=4096,
                temperature=0.2,
                phase_policy="meta_synthesis",
            )
            reparsed = extract_json_object(
                response.content,
                required_keys={"reply", "final_review_patch", "edit_summary"},
            )
            if reparsed:
                parsed = reparsed
        except Exception as e:
            logger.warning("PC Chair tool follow-up failed for %s: %s", session_id, e)

    patch = parsed.get("final_review_patch") if isinstance(parsed.get("final_review_patch"), dict) else {}
    patch, blocked_decision_fields = _filter_protected_review_patch(patch, message=message)
    edit_summary = parsed.get("edit_summary") if isinstance(parsed.get("edit_summary"), list) else []
    if blocked_decision_fields:
        edit_summary = [
            *edit_summary,
            "Held back protected score/recommendation changes pending an explicit user request: "
            + ", ".join(blocked_decision_fields),
        ]
    updated_review = base_review
    applied = False
    latest = await _session_manager.get(session_id)
    if not latest or not latest.result:
        raise HTTPException(status_code=409, detail="The review changed while the chair was responding; reload the session")
    latest_review = latest.result.get("final_review") or latest.result.get("pc_chair_review") or {}
    review_changed = json.dumps(latest_review, sort_keys=True) != original_review
    session = latest
    if review_changed:
        updated_review = sanitize_final_review(latest_review)
        parsed["needs_user_decision"] = True
        edit_summary.append("The review was edited during this response; the proposed patch has not been applied.")
    if body.apply_edits and patch and not review_changed:
        updated_review = sanitize_final_review(_merge_review_patch(base_review, patch))
        session.result["final_review"] = updated_review
        session.result["pc_chair_review"] = updated_review
        session.app_data["final_review"] = updated_review
        session.app_data.pop("review_packet", None)
        applied = True

    citations = parsed.get("citations") if isinstance(parsed.get("citations"), list) else []
    # Surface the deterministic graph queries the chair ran as proof, so they
    # are visible in the UI rather than silently discarded.
    citations = [*citations, *_tool_results_as_citations(tool_results)]

    turn = {
        "user": message,
        "reply": str(parsed.get("reply") or "").strip(),
        "edit_summary": edit_summary,
        "final_review_patch": patch,
        "applied": applied,
        "model": chat_model,
        "user_role": body.user_role or "chair_editor",
        "focused_artifact": focused_artifact,
        "selected_review_field": body.selected_review_field or "",
        "citations": citations,
        "tool_results": tool_results,
        "focused_artifacts": (
            parsed.get("focused_artifacts")
            if isinstance(parsed.get("focused_artifacts"), list)
            else ([focused_artifact] if focused_artifact else [])
        ),
        "needs_user_decision": bool(parsed.get("needs_user_decision", False) or blocked_decision_fields),
    }
    session.app_data.setdefault("pc_chair_chat", []).append(turn)
    session.current_stage = "post_review"
    await _session_manager.update(session)

    return {
        "reply": turn["reply"],
        "edit_summary": turn["edit_summary"],
        "final_review_patch": patch,
        "final_review": updated_review,
        "applied_edits": applied,
        "citations": turn["citations"],
        "tool_results": tool_results,
        "focused_artifacts": turn["focused_artifacts"],
        "needs_user_decision": turn["needs_user_decision"],
        "history": session.app_data.get("pc_chair_chat", []),
        "model": chat_model,
    }


@router.get("/sessions/{session_id}/pc-chair-chat")
async def get_pc_chair_chat(session_id: str):
    """Return saved PC Chair chat turns for a completed review session."""
    _session_manager = get_session_manager()
    session = await _session_manager.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    app_data = session.app_data or {}
    return {
        "history": app_data.get("pc_chair_chat", []),
        "final_review": sanitize_final_review(
            (session.result or {}).get("pc_chair_review")
            or (session.result or {}).get("final_review")
            or {}
        ),
    }


async def _write_review_artifacts_for_session(session) -> tuple[dict[str, Any], Path]:
    if not session.result:
        raise HTTPException(status_code=409, detail="No review results")
    if not hasattr(session, "app_data") or session.app_data is None:
        session.app_data = {}

    metadata = session.config.get("metadata", {}) if session.config else {}
    run_id = str(metadata.get("run_id") or "").strip()
    context_mode = ReviewContextMode.coerce(metadata.get("context_mode", "")).value
    session_id = str(getattr(session, "session_id", "") or metadata.get("source_session_id") or "session")
    output_dir = Path("data") / "sessions" / "review_artifacts" / session_id
    template_path = None
    paper_path = Path()
    paper_id = metadata.get("paper_title") or session_id

    source_graph = None
    if session.knowledge_graph:
        try:
            source_graph = KnowledgeGraph.model_validate(session.knowledge_graph)
        except Exception:
            source_graph = session.knowledge_graph

    packet = session_to_review_packet(session)
    manifest = write_review_artifacts(
        packet,
        output_dir,
        source_graph=source_graph,
        template_path=template_path,
        paper_id=str(paper_id),
        paper_path=paper_path,
        source_graph_path=metadata.get("source_graph_path"),
        source_session_id=metadata.get("source_session_id", ""),
        model_map=None,
        preset=metadata.get("preset", ""),
        prompt_pack_version=packet.provenance_metadata.get("prompt_pack_version", ""),
        artifact_description_assumed_present=bool(
            metadata.get("artifact_description_assumed_present", False)
        ),
        artifact_description_status=str(metadata.get("artifact_description_status") or ""),
        run_id=run_id,
        context_mode=context_mode,
    )
    session.app_data["last_review_artifact_manifest"] = manifest
    return manifest, output_dir


@router.post("/sessions/{session_id}/write-review-artifacts")
async def write_session_review_artifacts(session_id: str):
    """Persist the current final review through the app-layer packet exporter."""
    _session_manager = get_session_manager()
    session = await _session_manager.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    try:
        manifest, output_dir = await _write_review_artifacts_for_session(session)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    await _session_manager.update(session)
    return {
        "status": "written",
        "output_dir": str(output_dir),
        "manifest": manifest,
    }


# ── Review Packet ──────────────────────────────────

@router.get("/sessions/{session_id}/review-packet")
async def get_review_packet(session_id: str):
    """Get the structured review packet for a completed panel session."""
    _session_manager = get_session_manager()
    session = await _session_manager.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    if not _is_completed(session):
        raise HTTPException(
            status_code=409,
            detail=f"Session not yet completed (status: {session.status})",
        )

    if not session.result:
        raise HTTPException(status_code=404, detail="No result available")

    # Rebuild from the canonical session result so parser/schema hardening
    # applies to existing sessions instead of serving stale cached packets.
    try:
        packet = session_to_review_packet(session)
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Failed to build review packet: {e}"
        )

    data = packet.model_dump(mode="json")
    data["final_review"] = data.get("pc_chair_review", {})

    # Cache for subsequent requests
    session.app_data["review_packet"] = data
    await _session_manager.update(session)

    return data


@router.get("/sessions/{session_id}/graph-utilization")
async def get_review_graph_utilization(session_id: str):
    """Compute paper-review graph utilization for independent reviews."""
    _session_manager = get_session_manager()
    session = await _session_manager.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if not session.knowledge_graph:
        raise HTTPException(status_code=404, detail="No graph for this session")
    if not session.result:
        raise HTTPException(status_code=409, detail="Session has no results yet")

    pg = KnowledgeGraph.model_validate(session.knowledge_graph)
    packet = session_to_review_packet(session)
    review_dicts = [review.model_dump() for review in packet.reviews]
    return compute_review_graph_utilization(pg, review_dicts)


@router.get("/sessions/{session_id}/graph-value-metrics")
async def get_review_graph_value_metrics(session_id: str):
    """Compute deterministic graph-value audit metrics for review outputs."""
    _session_manager = get_session_manager()
    session = await _session_manager.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if not session.knowledge_graph:
        raise HTTPException(status_code=404, detail="No graph for this session")
    if not session.result:
        raise HTTPException(status_code=409, detail="Session has no results yet")

    pg = KnowledgeGraph.model_validate(session.knowledge_graph)
    packet = session_to_review_packet(session)
    review_dicts = [review.model_dump() for review in packet.reviews]
    audit = session.app_data.get("review_context_audit", {}) if session.app_data else {}
    rendered = audit.get("component_audit", {}).get("rendered", {}) if isinstance(audit, dict) else {}
    token_estimates = {
        key: int(value.get("approx_tokens", 0))
        for key, value in rendered.items()
        if isinstance(value, dict)
    }
    return compute_review_graph_value_metrics(
        pg,
        review_dicts,
        prompt_token_estimates=token_estimates,
    )


@router.get("/sessions/{session_id}/context-audit")
async def get_review_context_audit(
    session_id: str,
    include_prompt_text: bool = False,
):
    """Render or retrieve paper-review context packets without model calls."""
    _session_manager = get_session_manager()
    session = await _session_manager.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if not session.knowledge_graph:
        raise HTTPException(status_code=404, detail="No graph for this session")

    existing = session.app_data.get("review_context_audit") if session.app_data else None
    if existing and not include_prompt_text:
        return summarize_context_audit(existing)

    metadata = session.config.get("metadata", {}) if session.config else {}
    conference_slug = metadata.get("conference", "adaptive")
    try:
        profile = load_profile(conference_slug)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"Conference '{conference_slug}' not found")

    agent_configs_raw = session.config.get("agents", {}) if session.config else {}
    agent_configs = {
        key: AgentConfig(**value)
        for key, value in agent_configs_raw.items()
        if isinstance(value, dict)
    }
    if not agent_configs:
        agent_configs = build_agent_configs(profile, conference_slug)

    delib_raw = session.config.get("deliberation", {}) if session.config else {}
    if delib_raw and delib_raw.get("phases"):
        delib_config = DeliberationConfig(**delib_raw)
    else:
        delib_config = build_deliberation_config(
            reviewer_ids=[key for key in agent_configs if key != "meta"],
            max_rounds=2,
        )

    pg = KnowledgeGraph.model_validate(session.knowledge_graph)
    doc_proxy = _MinimalDoc(
        session.document_text or session.document_markdown or pg.summary,
        session.document_markdown or session.document_text or "",
        metadata.get("filename", "paper.pdf"),
    )
    user_message = build_user_message(doc_proxy, profile)
    context_payload = build_review_context_payload(user_message, pg)
    audit = build_context_audit_artifact(
        context_payload=context_payload,
        agent_configs=agent_configs,
        deliberation_config=delib_config,
        active_mode=ReviewContextMode.coerce(metadata.get("context_mode", "")),
        include_prompt_text=include_prompt_text,
    )
    if not hasattr(session, "app_data") or session.app_data is None:
        session.app_data = {}
    session.app_data["review_context_audit"] = audit
    await _session_manager.update(session)
    return audit if include_prompt_text else summarize_context_audit(audit)


@router.get("/sessions/{session_id}/review-packet.md")
async def get_review_packet_md(session_id: str):
    """Export the review packet as Markdown."""
    _session_manager = get_session_manager()
    session = await _session_manager.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    if not _is_completed(session):
        raise HTTPException(
            status_code=409,
            detail=f"Session not yet completed (status: {session.status})",
        )

    if not session.result:
        raise HTTPException(status_code=404, detail="No result available")

    try:
        packet = session_to_review_packet(session)
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Failed to build review packet: {e}"
        )
    md = packet_to_markdown(packet)

    return Response(
        content=md,
        media_type="text/markdown",
        headers={
            "Content-Disposition": f'attachment; filename="review-packet-{session_id}.md"'
        },
    )

@router.get("/sessions/{session_id}/review-packet.pdf")
async def get_review_packet_pdf(session_id: str):
    """Export the review packet as PDF."""
    _session_manager = get_session_manager()
    session = await _session_manager.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    if not _is_completed(session):
        raise HTTPException(
            status_code=409,
            detail=f"Session not yet completed (status: {session.status})",
        )

    if not session.result:
        raise HTTPException(status_code=404, detail="No result available")

    try:
        packet = session_to_review_packet(session)
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Failed to build review packet: {e}"
        )
    pdf_bytes = packet_to_pdf(packet)

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="review-packet-{session_id}.pdf"'
        },
    )
