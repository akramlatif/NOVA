"""FastAPI Server for NOVA — Localhost only.

Provides REST and WebSocket endpoints for NOVA's React & Tauri desktop application.
"""

import os
from pathlib import Path
import json
import time
from local_agent.llm.provider import LLMError
from local_agent.memory.privacy import PrivacyViolationError
from local_agent.voice.stt import SpeechRecognitionError
import logging
from typing import Any, Dict, List, Optional
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, BackgroundTasks, status, Request, Depends, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from backend.models import (
    HealthResponse,
    SystemStatusResponse,
    ChatRequest,
    ChatResponse,
    CreateConversationRequest,
    ConversationSummary,
    TaskSubmitRequest,
    TaskStatusResponse,
    ApprovalItem,
    ApprovalDecisionRequest,
    MemoryEntryRequest,
    PreferenceRequest,
    SpeakRequest,
    ListenRequest,
    WakeWordToggleRequest,
    SettingsResponse,
    LoginRequest,
    LoginResponse,
    RegisterRequest,
    PairingCodeResponse,
    PairConfirmRequest,
    PairConfirmResponse,
    DeviceModel,
    RemoteTaskRequest,
    RemoteTaskResponse,
)
from backend.state import state
from backend import execution

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("nova.backend")

app = FastAPI(
    title="NOVA Local Assistant API",
    description="Localhost-only API for NOVA Desktop and Web UI",
    version="2.0.0",
)

@app.exception_handler(PrivacyViolationError)
async def blocked_memory(request, exc):
    return JSONResponse(status_code=400, content={"detail": "Sensitive memory rejected"})


def did_speak(result):
    return result.get("spoken", False) if isinstance(result, dict) else bool(result)


security_bearer = HTTPBearer(auto_error=False)


def get_client_ip(request: Request) -> str:
    return request.client.host if request.client else "127.0.0.1"


def check_rate_limit(request: Request):
    ip = get_client_ip(request)
    if not state.rate_limiter.is_allowed(ip):
        state.audit_logger.log("RATE_LIMIT_EXCEEDED", "unknown", ip, False, {"path": request.url.path})
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please wait a moment.",
        )


def require_auth(credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_bearer)) -> Dict[str, Any]:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication credentials",
        )
    payload = state.token_manager.verify_token(credentials.credentials)
    if payload and payload.get("role") == "user":
        account = state.accounts.lookup(payload["sub"])
        if not account or account["account_id"] != payload.get("account_id"):
            payload = None
    if payload and payload.get("role") == "paired_device":
        if not state.device_manager.get_device(payload["sub"]):
            payload = None
    if not payload or payload.get("role") not in {"user", "paired_device"}:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid, expired, or tampered access token",
        )
    return payload
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
        "tauri://localhost",
        "http://tauri.localhost",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# 1. System & Health
# ---------------------------------------------------------------------------

@app.get("/api/health", response_model=HealthResponse)
def get_health():
    """Health check endpoint."""
    ollama_ok = state.engine.is_ready()
    return HealthResponse(
        status="ok",
        app="NOVA",
        version="2.0.0",
        ollama_ready=ollama_ok,
    )


@app.get("/api/system/status", response_model=SystemStatusResponse)
def get_system_status():
    """Fetch real-time CPU, RAM, Disk, and agent activity."""
    return state.get_system_status()


# ---------------------------------------------------------------------------
# 2. Conversations & Chat
# ---------------------------------------------------------------------------

@app.get("/api/conversations", response_model=List[ConversationSummary])
def list_conversations():
    """List all stored conversations with message counts."""
    rows = state.engine.store._conn.execute(
        """
        SELECT c.id, c.title, c.created_at, c.updated_at, COUNT(m.id) as msg_count
        FROM conversations c
        LEFT JOIN messages m ON c.id = m.conversation_id
        GROUP BY c.id
        ORDER BY c.updated_at DESC
        """
    ).fetchall()

    results = []
    for r in rows:
        results.append(
            ConversationSummary(
                id=r["id"],
                title=r["title"] or "Untitled Conversation",
                created_at=r["created_at"],
                updated_at=r["updated_at"],
                message_count=r["msg_count"],
            )
        )
    return results


@app.post("/api/conversations", response_model=ConversationSummary)
def create_conversation(req: CreateConversationRequest):
    """Start a new conversation thread."""
    conv_id = state.engine.store.new_conversation(title=req.title or "New Conversation")
    now = datetime.now(timezone.utc).isoformat()
    return ConversationSummary(
        id=conv_id,
        title=req.title or "New Conversation",
        created_at=now,
        updated_at=now,
        message_count=0,
    )


@app.get("/api/conversations/{conv_id}")
def get_conversation(conv_id: str):
    """Get full message history of a conversation."""
    if not state.engine.store.exists(conv_id):
        raise HTTPException(status_code=404, detail="Conversation not found")

    conv_row = state.engine.store._conn.execute(
        "SELECT id, title, created_at, updated_at FROM conversations WHERE id = ?",
        (conv_id,),
    ).fetchone()
    msg_rows = state.engine.store._conn.execute(
        "SELECT id, role, content, created_at FROM messages WHERE conversation_id = ? ORDER BY id ASC",
        (conv_id,),
    ).fetchall()

    messages = [
        {
            "id": str(r["id"]),
            "role": r["role"],
            "content": r["content"],
            "created_at": r["created_at"],
        }
        for r in msg_rows
    ]

    return {
        "id": conv_row["id"],
        "title": conv_row["title"],
        "created_at": conv_row["created_at"],
        "updated_at": conv_row["updated_at"],
        "messages": messages,
    }


@app.delete("/api/conversations/{conv_id}")
def delete_conversation(conv_id: str):
    """Delete a conversation."""
    if not state.engine.store.exists(conv_id):
        raise HTTPException(status_code=404, detail="Conversation not found")
    state.engine.store.delete_conversation(conv_id)
    return {"status": "deleted", "id": conv_id}


@app.post("/api/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    """Send a user message to NOVA's AI engine."""
    conv_id = req.conversation_id
    created = not conv_id or not state.engine.store.exists(conv_id)
    if created:
        conv_id = state.engine.store.new_conversation(
            title=req.message[:30] + ("..." if len(req.message) > 30 else "")
        )

    # Engine chat execution with persistent memory integration
    try:
        nova_resp = state.engine.chat(conversation_id=conv_id, user_message=req.message)
    except LLMError as exc:
        if created and not state.engine.store.message_count(conv_id):
            state.engine.store.delete_conversation(conv_id)
        raise HTTPException(503, "Check that Ollama is running and the configured model is installed.") from exc
    spoken = False

    msg_text = nova_resp.display_text()

    if req.speak_response and msg_text:
        spoken = did_speak(state.voice_controller.speak(msg_text))

    return ChatResponse(
        conversation_id=conv_id,
        message=msg_text,
        response_type=nova_resp.response_type.value if hasattr(nova_resp.response_type, "value") else str(nova_resp.response_type),
        detected_intent=nova_resp.detected_intent.value if hasattr(nova_resp.detected_intent, "value") else str(nova_resp.detected_intent),
        required_tools=nova_resp.required_tools,
        execution_plan=nova_resp.execution_plan,
        requires_confirmation=nova_resp.requires_confirmation,
        spoken=spoken,
    )


# ---------------------------------------------------------------------------
# 3. Tasks & Orchestration
# ---------------------------------------------------------------------------

@app.post("/api/tasks", response_model=TaskStatusResponse)
def submit_task(req: TaskSubmitRequest, bg: BackgroundTasks):
    """Submit a complex goal for task planning and execution."""
    task_id = execution.enqueue(req.instruction)

    if req.auto_execute:
        bg.add_task(execution.execute, task_id)

    return TaskStatusResponse(
        task_id=task_id,
        instruction=req.instruction,
        status="queued",
        current_step=0,
        total_steps=0,
    )


@app.get("/api/tasks", response_model=List[TaskStatusResponse])
def list_tasks():
    """List recent tasks."""
    return [
        TaskStatusResponse(
            task_id=t["task_id"],
            instruction=t["instruction"],
            status=t["status"],
            current_step=t["current_step"],
            total_steps=t["total_steps"],
            steps=t.get("steps", []),
            result=t.get("result"),
            error=t.get("error"),
        )
        for t in reversed(list(state.active_tasks.values()))
    ]


@app.get("/api/tasks/{task_id}", response_model=TaskStatusResponse)
def get_task(task_id: str):
    """Fetch status and steps for a specific task."""
    if task_id not in state.active_tasks:
        raise HTTPException(status_code=404, detail="Task not found")
    t = state.active_tasks[task_id]
    return TaskStatusResponse(
        task_id=t["task_id"],
        instruction=t["instruction"],
        status=t["status"],
        current_step=t["current_step"],
        total_steps=t["total_steps"],
        steps=t.get("steps", []),
        result=t.get("result"),
        error=t.get("error"),
    )


@app.post("/api/tasks/{task_id}/cancel")
def cancel_task(task_id: str):
    """Cancel an ongoing task."""
    if task_id not in state.active_tasks:
        raise HTTPException(status_code=404, detail="Task not found")
    execution.cancel(task_id)
    return {"status": "cancelled", "task_id": task_id}


# ---------------------------------------------------------------------------
# 4. Approvals (Human-in-the-loop)
# ---------------------------------------------------------------------------

@app.get("/api/approvals", response_model=List[ApprovalItem])
def list_pending_approvals():
    """List all actions awaiting human approval."""
    return [
        ApprovalItem(
            id=a["id"],
            task_id=a.get("task_id"),
            action_type=a["action_type"],
            description=a["description"],
            payload=a.get("payload", {}),
            created_at=a["created_at"],
        )
        for a in state.pending_approvals.copy().values()
        if a.get("status") == "pending"
    ]


@app.post("/api/approvals/{approval_id}/decision")
def submit_approval_decision(approval_id: str, req: ApprovalDecisionRequest, bg: BackgroundTasks):
    """Approve or reject a pending security/automation action."""
    if approval_id not in state.pending_approvals:
        raise HTTPException(status_code=404, detail="Approval request not found")
    resolved = execution.decide(approval_id, req.approved, bg)
    return {"approval_id": approval_id, "resolved": resolved, "decision": req.approved}


# ---------------------------------------------------------------------------
# 5. Memory & Preferences
# ---------------------------------------------------------------------------

@app.get("/api/memory")
def get_memories(query: Optional[str] = None, category: Optional[str] = None):
    """Search or list memories."""
    if query:
        memories = state.memory_manager.recall(query, category=category)
    else:
        memories = state.memory_manager.inspect_memories(category=category)
    return memories


@app.post("/api/memory")
def add_memory(req: MemoryEntryRequest):
    """Explicitly store a new memory."""
    success = state.memory_manager.remember(
        key=req.key,
        content=req.content,
        category=req.category,
        confidence=req.confidence,
    )
    if not success:
        raise HTTPException(status_code=400, detail="Memory rejected (possibly blocked by privacy scrubber)")
    return {"status": "stored", "key": req.key}


@app.delete("/api/memory/{key}")
def delete_memory(key: str, category: str = "preference"):
    """Forget a specific memory key."""
    deleted = state.memory_manager.forget_key(category=category, key=key)
    return {"status": "deleted" if deleted else "not_found", "key": key}


@app.get("/api/preferences")
def get_preferences(category: Optional[str] = None):
    """Retrieve saved preferences."""
    prefs = state.memory_manager.list_preferences(category=category)
    return [{"key": k, "value": v} for k, v in prefs.items()]


@app.post("/api/preferences")
def set_preference(req: PreferenceRequest):
    """Set a user preference."""
    state.memory_manager.set_preference(
        key=req.key,
        value=req.value,
        category=req.category,
    )
    return {"status": "saved", "key": req.key, "value": req.value}


# ---------------------------------------------------------------------------
# 6. Voice Controls
# ---------------------------------------------------------------------------

@app.get("/api/voice/status")
def voice_status():
    """Retrieve speech recognition and TTS engine status."""
    return state.voice_controller.get_status()


@app.post("/api/voice/speak")
def voice_speak(req: SpeakRequest):
    """Speak text aloud using SAPI5."""
    if req.rate:
        state.voice_controller.tts.set_rate(req.rate)
    if req.voice_index is not None:
        voices = state.voice_controller.tts.list_voices()
        if not 0 <= req.voice_index < len(voices):
            raise HTTPException(422, "Unknown voice")
        state.voice_controller.tts.set_voice(voices[req.voice_index]["id"])
    success = state.voice_controller.speak(req.text)
    return {"success": did_speak(success), "text": req.text}


@app.post("/api/voice/listen")
def voice_listen(req: ListenRequest):
    """Listen for speech from microphone."""
    try:
        result = state.voice_controller.listen(timeout=req.duration, phrase_time_limit=req.duration,
                                               adjust_noise=req.adjust_noise)
    except SpeechRecognitionError as exc:
        raise HTTPException(503, str(exc)) from exc
    text = result.get("text", "").strip()
    detector = state.voice_controller.wakeword
    if detector.enabled:
        text = detector.extract_command(text) if detector.is_wake_word(text) else ""
    return {"transcript": text, "has_text": bool(text)}


@app.post("/api/voice/wakeword")
def toggle_wakeword(req: WakeWordToggleRequest):
    """Enable or disable wake-word listening with explicit consent."""
    if req.enabled:
        try:
            state.voice_controller.wakeword.enable_with_consent(consent=req.consent)
            return {"status": "enabled", "listening": state.voice_controller.is_listening}
        except Exception as e:
            raise HTTPException(status_code=400, detail=str(e))
    else:
        state.voice_controller.wakeword.disable()
        return {"status": "disabled", "listening": False}


# ---------------------------------------------------------------------------
# 7. Downloads & Settings
# ---------------------------------------------------------------------------

@app.get("/api/downloads")
def list_downloads():
    """List completed or active downloads."""
    downloads = []
    for path in Path(state.download_dir).iterdir():
        if path.is_symlink() or not path.is_file() or path.suffix in {".part", ".crdownload", ".tmp"}:
            continue
        try:
            info = path.stat()
        except FileNotFoundError:
            continue
        downloads.append(dict(filename=path.name, size_bytes=info.st_size, modified=info.st_mtime))
    return sorted(downloads, key=lambda item: item["modified"], reverse=True)[:100]


@app.get("/api/settings", response_model=SettingsResponse)
def get_settings():
    """Retrieve assistant settings."""
    return SettingsResponse(
        ollama_url=str(state.config.llm.host),
        model_name=state.config.llm.model_name,
        data_dir=str(state.data_dir),
        download_dir=str(state.download_dir),
        voice_enabled=True,
        memory_enabled=state.memory_manager.enabled,
        auto_execute_tasks=True,
    )


@app.post("/api/settings")
def update_settings(req: Dict[str, Any]):
    """Update runtime settings."""
    if "memory_enabled" in req:
        if req["memory_enabled"]:
            state.memory_manager.enable()
        else:
            state.memory_manager.disable()
    return {"status": "updated", "settings": req}


# ---------------------------------------------------------------------------
# 8. Authentication & Accounts (Phase 10)
# ---------------------------------------------------------------------------

@app.post("/api/auth/register", response_model=LoginResponse)
def register_user(req: RegisterRequest, request: Request):
    """Register a new dashboard user account."""
    check_rate_limit(request)
    client_ip = get_client_ip(request)
    if not request.client or client_ip not in {"127.0.0.1", "::1"}:
        raise HTTPException(status_code=403, detail="Create accounts on the NOVA computer")
    username = req.username.strip()
    if not 1 <= len(username) <= 64 or not username.isprintable():
        raise HTTPException(status_code=400, detail="Use a username of 1 to 64 printable characters")
    if not 12 <= len(req.password) <= 256 or not req.password.strip():
        raise HTTPException(status_code=400, detail="Use a password of 12 to 256 characters")

    account_id = state.accounts.register(username, state.password_hasher.hash_password(req.password))
    if not account_id:
        state.audit_logger.log("REGISTER_FAILED", username, client_ip, False, {"reason": "username_taken"})
        raise HTTPException(status_code=400, detail="Username already exists")
    state.audit_logger.log("REGISTER_SUCCESS", username, client_ip, True)
    return dashboard_session(username, account_id)


def dashboard_session(username: str, account_id: str) -> LoginResponse:
    token = state.token_manager.create_token({"sub": username, "role": "user", "account_id": account_id})
    return LoginResponse(access_token=token, token_type="bearer", expires_in=3600, username=username)


@app.post("/api/auth/login", response_model=LoginResponse)
def login_user(req: LoginRequest, request: Request):
    """Authenticate against the local dashboard account store."""
    check_rate_limit(request)
    client_ip = get_client_ip(request)
    username = req.username.strip()
    user = state.accounts.lookup(username)
    if not user or len(req.password) > 256 or not state.password_hasher.verify_password(req.password, user["password_hash"]):
        state.audit_logger.log("LOGIN_FAILED", username, client_ip, False)
        raise HTTPException(status_code=401, detail="Invalid username or password")

    state.audit_logger.log("LOGIN_SUCCESS", username, client_ip, True)
    return dashboard_session(username, user["account_id"])


@app.get("/api/auth/me")
def get_current_user(user: Dict[str, Any] = Depends(require_auth)):
    """Fetch current authenticated user profile."""
    return {"username": user.get("sub"), "role": user.get("role", "user"), "authenticated": True}


# ---------------------------------------------------------------------------
# 9. Device Pairing & Remote Access (Phase 10)
# ---------------------------------------------------------------------------

@app.post("/api/devices/pair/request", response_model=PairingCodeResponse)
def request_pairing_code(request: Request, user: Dict[str, Any] = Depends(require_auth)):
    """Generate a temporary 5-minute pairing code on the Windows machine."""
    check_rate_limit(request)
    if user["role"] != "user" or not request.client or request.client.host not in {"127.0.0.1", "::1"}:
        raise HTTPException(status_code=403, detail="Sign in on the NOVA computer to issue a pairing code")
    code = state.device_manager.generate_pairing_code(device_name="Windows 11 PC")
    return PairingCodeResponse(
        code=code,
        expires_in_seconds=300,
        device_name="Windows 11 PC",
    )


@app.post("/api/devices/pair/confirm", response_model=PairConfirmResponse)
def confirm_pairing(req: PairConfirmRequest, request: Request):
    """Confirm pairing code from a remote phone/browser dashboard."""
    check_rate_limit(request)
    client_ip = get_client_ip(request)
    result = state.device_manager.confirm_pairing(req.code, client_ip)
    if not result:
        raise HTTPException(status_code=400, detail="Invalid, expired, or already used pairing code")

    device_info, token = result
    return PairConfirmResponse(
        device_id=device_info["device_id"],
        device_name=device_info["device_name"],
        status=device_info["status"],
        access_token=token,
    )


@app.get("/api/devices", response_model=List[DeviceModel])
def list_devices():
    """List paired devices and their live online/offline status."""
    return state.device_manager.list_devices()


@app.post("/api/devices/{device_id}/heartbeat")
def device_heartbeat(device_id: str):
    """Record heartbeat ping from a paired agent."""
    updated = state.device_manager.record_heartbeat(device_id)
    if not updated:
        raise HTTPException(status_code=404, detail="Device not found")
    return {"status": "ok", "device_id": device_id, "online": True}


@app.post("/api/remote/task", response_model=RemoteTaskResponse)
def submit_remote_task(req: RemoteTaskRequest, request: Request, bg: BackgroundTasks, user: Dict[str, Any] = Depends(require_auth)):
    """Forward a remote instruction (e.g. from phone) to the paired Windows PC."""
    check_rate_limit(request)
    client_ip = get_client_ip(request)
    device = state.device_manager.get_device(req.device_id or "local-agent-win11")
    if not device:
        raise HTTPException(status_code=404, detail="Paired device not found")
    if device.get("status") != "online":
        raise HTTPException(status_code=503, detail="Paired device is currently offline")

    task_id = execution.enqueue(req.instruction, source="remote_dashboard", actor=user.get("sub", "remote_user"))

    state.audit_logger.log("REMOTE_TASK_DISPATCHED", user.get("sub", "remote"), client_ip, True, {
        "task_id": task_id,
        "device_id": device["device_id"],
        "instruction": req.instruction,
    })

    if req.auto_execute:
        bg.add_task(execution.execute, task_id)

    return RemoteTaskResponse(
        task_id=task_id,
        device_id=device["device_id"],
        instruction=req.instruction,
        status="queued",
        dispatched_at=datetime.now(timezone.utc).isoformat(),
    )


# ---------------------------------------------------------------------------
# 10. WebSocket Event Hub (Phase 10)
# ---------------------------------------------------------------------------

@app.websocket("/ws/{client_id}")
async def websocket_endpoint(websocket: WebSocket, client_id: str):
    """Bidirectional WebSocket for live task streaming, heartbeats, and approvals."""
    await state.ws_hub.connect(websocket, client_id)
    try:
        # Welcome message
        await websocket.send_json({
            "event": "connected",
            "data": {"client_id": client_id, "timestamp": datetime.now(timezone.utc).isoformat()}
        })

        while True:
            data = await websocket.receive_text()
            try:
                msg = json.loads(data)
                # Handle client ping/heartbeat
                if msg.get("action") == "ping":
                    await websocket.send_json({"event": "pong", "data": {"time": time.time()}})
                elif msg.get("action") == "heartbeat" and "device_id" in msg:
                    state.device_manager.record_heartbeat(msg["device_id"])
                    await websocket.send_json({"event": "heartbeat_ack", "data": {"status": "online"}})
            except Exception:
                # Raw text ignore or pass
                pass
    except WebSocketDisconnect:
        state.ws_hub.disconnect(websocket, client_id)
    except Exception as e:
        logger.debug(f"WebSocket error for {client_id}: {e}")
        state.ws_hub.disconnect(websocket, client_id)


# ---------------------------------------------------------------------------
# 8. Static Frontend Assets Mount (for Desktop Webview & Local UI)
# ---------------------------------------------------------------------------
frontend_dist = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend", "dist"))
if os.path.exists(frontend_dist):
    assets_dir = os.path.join(frontend_dist, "assets")
    if os.path.exists(assets_dir):
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}")
    async def serve_frontend(full_path: str):
        if full_path.startswith("api"):
            raise HTTPException(status_code=404, detail="Endpoint not found")
        index_file = os.path.join(frontend_dist, "index.html")
        if os.path.exists(index_file):
            return FileResponse(index_file)
        raise HTTPException(status_code=404, detail="Frontend index not found")
