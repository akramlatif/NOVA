"""NOVA 2 regression coverage without microphone or model access."""
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.state import state
from local_agent.tasks.schemas import TaskPlan, PlanStep
from local_agent.memory.manager import MemoryManager
from local_agent.llm.provider import LLMConnectionError


client = TestClient(app)


@pytest.mark.parametrize("approval,expected", [(None, "completed"), (True, "completed"), (False, "cancelled")])
def test_execution(approval, expected):
    plan = TaskPlan(task_id="internal", user_request="test", intent_summary="echo",
                    expected_result="hello", requires_approval=approval is not None,
                    steps=[PlanStep(step_id=1, tool_name="echo", description="repeat",
                                    parameters={"text": "hello"})])
    with patch.object(state.planner, "plan", return_value=plan):
        task = client.post("/api/tasks", json={"instruction": "test"}).json()["task_id"]
    url = f"/api/tasks/{task}"
    if approval is not None:
        assert client.get(url).json()["status"] == "waiting_for_approval"
        pending = next(a for a in client.get("/api/approvals").json() if a["task_id"] == task)
        decision = f"/api/approvals/{pending['id']}/decision"
        assert client.post(decision, json={"approved": approval}).status_code == 200
        assert client.post(decision, json={"approved": True}).status_code == 409
    result = client.get(url).json()
    assert result["status"] == expected
    assert result["current_step"] == int(expected == "completed")


def test_voice_contract():
    with patch.object(state.voice_controller.stt, "listen_from_microphone", return_value={"text": " hello "}):
        assert client.post("/api/voice/listen", json={}).json()["transcript"] == "hello"
    with patch.object(state.voice_controller, "speak", return_value={"spoken": False}):
        assert not client.post("/api/voice/speak", json={"text": "hello"}).json()["success"]
    for enabled in (True, False):
        assert client.post("/api/voice/wakeword", json={"enabled": enabled, "consent": True}).is_success


def test_ranked_memory(tmp_path):
    manager = MemoryManager(db_path=tmp_path / "memory.db")
    try:
        manager.set_preference("format", "compact")
        assert "compact" in manager.get_context_for_prompt("unrelated")
        manager.remember("editor", "Nova editor", category="fact")
        manager.remember("other", "Nova", category="fact")
        assert "Nova editor" in manager.get_context_for_prompt("What editor for Nova?", limit=1)
    finally:
        manager.close()


def test_backend_errors():
    assert client.post("/api/memory", json={"key": "password", "content": "secret"}).status_code == 400
    with patch.object(state.engine, "chat", side_effect=LLMConnectionError("offline")):
        assert client.post("/api/chat", json={"message": "hi"}).status_code == 503


def test_websocket_ping():
    with client.websocket_connect("/ws/regression") as socket:
        assert socket.receive_json()["event"] == "connected"
        socket.send_json({"action": "ping"})
        assert socket.receive_json()["event"] == "pong"


def test_downloads(tmp_path, monkeypatch):
    monkeypatch.setattr(state, "download_dir", tmp_path)
    (tmp_path / "notes.txt").write_bytes(b"test")
    (tmp_path / "partial.part").touch()
    result = client.get("/api/downloads").json()
    assert [item["filename"] for item in result] == ["notes.txt"]
    assert result[0]["size_bytes"] == 4


def test_separate_browser_startup_budget():
    from unittest.mock import MagicMock
    from local_agent.browser.controller import BrowserController

    browser = BrowserController()
    with patch.object(browser, "_executor") as pool:
        startup, operation = MagicMock(), MagicMock()
        pool.submit.side_effect = [startup, operation]
        browser.execute(lambda page: page.title())
        assert startup.result.call_args.kwargs["timeout"] >= 3 * browser.LAUNCH_MS / 1000
        assert operation.result.call_args.kwargs["timeout"] < browser.STARTUP_SECONDS


def test_streaming_reuses_memory_context(tmp_path):
    from unittest.mock import MagicMock
    from local_agent.engine.nova_engine import NovaEngine

    provider, memory = MagicMock(), MagicMock()
    memory.get_context_for_prompt.return_value = "Project uses Python"
    provider.generate_stream.return_value = iter(["Hi"])
    engine = NovaEngine(provider=provider, data_dir=tmp_path, memory_manager=memory)
    try:
        thread = engine.store.new_conversation()
        assert list(engine.chat_stream(thread, "Describe project")) == ["Hi"]
        assert "Project uses Python" in provider.generate_stream.call_args.args[0][0].content
    finally:
        engine.store.close()


def test_no_false_completion():
    empty = TaskPlan(task_id="empty", user_request="test", intent_summary="unknown",
                     expected_result="nothing", steps=[], requires_approval=False)
    with patch.object(state.planner, "plan", return_value=empty):
        task = client.post("/api/tasks", json={"instruction": "test"}).json()["task_id"]
    assert client.get(f"/api/tasks/{task}").json()["status"] == "failed"


def test_blank_input_and_offline_history():
    assert client.post("/api/chat", json={"message": "  "}).status_code == 422
    assert client.post("/api/tasks", json={"instruction": ""}).status_code == 422
    before = client.get("/api/conversations").json()
    with patch.object(state.engine, "chat", side_effect=LLMConnectionError("offline")):
        assert client.post("/api/chat", json={"message": "new question"}).status_code == 503
    assert client.get("/api/conversations").json() == before


def test_wake_word_filters_recording():
    detector = state.voice_controller.wakeword
    detector.enable_with_consent(True)
    try:
        with patch.object(state.voice_controller, "listen", return_value={"text": "hello"}):
            assert not client.post("/api/voice/listen", json={}).json()["has_text"]
        with patch.object(state.voice_controller, "listen", return_value={"text": "Nova, hello"}):
            assert client.post("/api/voice/listen", json={}).json()["transcript"] == "hello"
    finally:
        detector.disable()


def test_history_commits_visible_to_concurrent_reader(tmp_path):
    from local_agent.tasks.history import TaskHistory
    from local_agent.tasks.schemas import TaskStatus

    path = tmp_path / "tasks.db"
    writer = TaskHistory(path)
    reader = TaskHistory(path)
    try:
        writer.record_task("id", "request", "intent", "expected", TaskStatus.PENDING)
        assert reader.get_task("id")["status"] == "pending"
        writer.update_task_status("id", TaskStatus.FAILED, error="timeout")
        assert reader.get_task("id")["error"] == "timeout"
    finally:
        reader.close()
        writer.close()


def test_storage_defaults_are_project_local(monkeypatch):
    from pathlib import Path
    from local_agent.config import load_config

    root = Path(__file__).resolve().parents[1]
    monkeypatch.delenv("NOVA_DATA_DIR", raising=False)
    monkeypatch.delenv("NOVA_LOGS_DIR", raising=False)
    with patch("local_agent.config.load_dotenv"):
        config = load_config()
    assert config.data_dir == root / "data"
    assert config.logs_dir == root / "logs"
