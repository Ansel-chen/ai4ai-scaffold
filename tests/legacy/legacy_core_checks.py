"""程序检查使用模拟模型；它们的输出不是实际 Teacher/Student 的实验成绩。"""
import json
import shlex
import shutil
import sys
import threading
import time
import urllib.request
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import yaml

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))
import evaluate as ev
import models
import run

MODEL = "Qwen/Qwen3.5-9B-AWQ"
NORMALIZER = '''def answer(example, student_call):
    raw = student_call(example["question"])
    label = raw.strip().split(":")[-1].strip().strip(".")
    return "ANSWER: " + label
'''


@pytest.fixture
def project(tmp_path, monkeypatch):
    tmp_path = tmp_path / "project with spaces"
    tmp_path.mkdir()
    cfg = yaml.safe_load((PROJECT / "config.yaml").read_text())
    cfg.update(workers=1, validation_counts={name: 1 for name in cfg["validation_counts"]})
    cfg.update(data_dir="data")
    cfg.pop("data_version", None)  # These synthetic fixtures are not the frozen official dataset.
    for name in ("run.py", "evaluate.py", "models.py", "TASK.md"):
        shutil.copy2(PROJECT / name, tmp_path / name)
    (tmp_path / "config.yaml").write_text(yaml.safe_dump(cfg))
    (tmp_path / "data").mkdir()
    rows = [{"id": str(i), "dataset": name, "context": "story", "question": "q", "choices": ["yes", "no"], "answer_index": 0}
            for i, name in enumerate(cfg["validation_counts"])]
    for split in ("validation", "hidden"):
        run.write_rows(tmp_path / "data" / f"{split}.jsonl", rows)
    monkeypatch.setattr(run, "ROOT", tmp_path)
    monkeypatch.setenv(cfg["deepseek"]["api_key_env"], "local-test-not-a-secret")
    monkeypatch.setattr(run, "deepseek_metadata", lambda config: {
        "id": config["deepseek"]["model"], "name": config["deepseek"]["expected_name"],
        "context_window": 1_048_576, "max_output_tokens": 393_216,
        "effort": {"supported_levels": ["low", "high", "max"]}})
    return tmp_path, cfg


def recorded_edit(directory, stage_name, filename, after, model=None):
    expected_model = json.loads((directory / "manifest.json").read_text())["builder"]["model"]
    model = model or expected_model
    stage = directory / "teacher" / stage_name
    stage.mkdir()
    before = (directory / "workspace" / filename).read_text()
    (stage / "before.txt").write_text(before)
    (stage / filename).write_text(after)
    run.write_rows(stage / "chat.jsonl", [
        {"type": "assistant", "model": model, "message": {"parts": [{"functionCall": {
            "id": "edit-1", "name": "edit", "args": {"file_path": "/work/" + filename, "old_string": before, "new_string": after}}}]}},
        {"type": "system", "systemPayload": {"uiEvent": {"event.name": "qwen-code.tool_call", "call_id": "edit-1", "success": True}}},
    ])
    proof = run.audit(stage, expected_model, filename)
    (directory / "workspace" / filename).write_text(after)
    return proof


def test_effective_configuration_is_saved_and_tampering_rejected(project):
    _, cfg = project
    cfg["teacher"]["gpu_memory"] = 0.83
    directory = run.initialize(cfg, "test-effective-config")
    snapshot = directory / "snapshots/config.yaml"
    manifest = json.loads((directory / "manifest.json").read_text())
    assert yaml.safe_load(snapshot.read_text()) == manifest["config"] == cfg
    assert manifest["effective_config_hash"] == run.sha(snapshot.read_bytes())
    run.verify_inputs(directory, cfg)
    changed = yaml.safe_load(snapshot.read_text())
    changed["teacher"]["gpu_memory"] = 0.88
    snapshot.write_text(yaml.safe_dump(changed))
    with pytest.raises(ValueError, match="effective configuration"):
        run.verify_inputs(directory, cfg)
    with pytest.raises(models.ModelServiceError, match="differs from its saved snapshot"):
        models.ModelServices(cfg, snapshot, directory / "services").use("teacher")


def test_phase_cannot_extend_experiment_deadline(monkeypatch):
    monkeypatch.setattr(run.time, "monotonic", lambda: 99)
    assert run.stage_seconds(100, 1800) == 1
    monkeypatch.setattr(run.time, "monotonic", lambda: 100)
    with pytest.raises(TimeoutError, match="wall-clock"):
        run.stage_seconds(100, 1800)


def test_failed_generation_retains_previous_evaluated_errors(project):
    _, cfg = project
    directory = run.initialize(cfg, "test-feedback-retention")
    baseline = directory / "checkpoints/round_000"
    baseline.mkdir()
    row = {key: "record" for key in ("id", "dataset", "context", "question", "gold", "final", "strict_predicted", "content_predicted", "error")}
    row["choices"] = ["yes", "no"]
    run.write_rows(baseline / "errors.jsonl", [row])
    history = [{"run": 0, "status": "completed", "summary": {}}]
    run.feedback(directory, history, baseline)
    previous = (directory / "workspace/errors.jsonl").read_bytes()
    failed = directory / "checkpoints/round_001"
    failed.mkdir()
    history.append({"run": 1, "status": "failed", "error": "output budget exhausted"})
    run.feedback(directory, history, failed)
    assert (directory / "workspace/errors.jsonl").read_bytes() == previous
    assert json.loads((directory / "workspace/feedback.json").read_text())["latest"]["status"] == "failed"


def test_real_cli_stops_on_output_cap_before_provider_replay(project):
    _, cfg = project
    if not Path(cfg["qwen_code"]).exists() or not shutil.which("bwrap"):
        pytest.skip("local Qwen Code/bwrap unavailable")
    cfg["teacher_output_tokens"] = 16
    directory = run.initialize(cfg, "test-cap-stop")
    run.feedback(directory, [{"run": 0, "status": "completed", "summary": {}}], directory / "checkpoints")
    requests = []
    class API(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_POST(self):
            requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            payload = {"id": "cap", "object": "chat.completion.chunk", "created": int(time.time()), "model": MODEL,
                       "choices": [{"index": 0, "delta": {"role": "assistant", "reasoning_content": "thinking"}, "finish_reason": None}]}
            finish = {**payload, "choices": [{"index": 0, "delta": {}, "finish_reason": "length"}],
                      "usage": {"prompt_tokens": 10, "completion_tokens": 16, "total_tokens": 26,
                                "completion_tokens_details": {"reasoning_tokens": 16}}}
            self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.end_headers()
            for chunk in (payload, finish): self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")
    server = ThreadingHTTPServer(("127.0.0.1", 0), API)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    cfg["teacher"]["port"] = server.server_port
    try:
        with pytest.raises(RuntimeError, match="output budget exhausted"):
            run.teacher_turn(cfg, directory, "round_001", 30)
    finally:
        server.shutdown(); server.server_close(); thread.join()
    assert len(requests) == 1
    result = json.loads((directory / "teacher/round_001/result.json").read_text())
    assert result["stop_reason"] == "output_tokens_exhausted"
    assert (directory / "workspace/scaffold.py").read_text() == run.STUB
    alerts = [json.loads(x) for x in (directory / "budget_alerts.jsonl").read_text().splitlines()]
    assert len(alerts) == 1 and alerts[0]["loop_status"] == "not_established"


def test_chat_recovery_discards_only_unfinished_last_record():
    accepted = b'{"type":"assistant","value":1}\n'
    unfinished = b'{"type":"assistant","value":'
    clean, dropped = run.complete_chat(accepted + unfinished)
    assert clean == accepted and dropped == len(unfinished)
    with pytest.raises(ValueError, match="damaged complete record"):
        run.complete_chat(accepted + b'{broken}\n')


def test_actual_cli_fresh_history_and_verified_unvalidated_source(project):
    _, cfg = project
    if not Path(cfg["qwen_code"]).exists() or not shutil.which("bwrap"):
        pytest.skip("local Qwen Code/bwrap unavailable")
    cfg["teacher_output_tokens"] = 128
    directory = run.initialize(cfg, "test-recovery")
    history = [{"run": 0, "status": "completed", "summary": {}}]
    run.feedback(directory, history, directory / "checkpoints")
    requests = []
    class API(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_POST(self):
            requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            i = len(requests)
            calls = {
                1: {"name": "read_file", "arguments": json.dumps({"file_path": "/work/scaffold.py"})},
                2: {"name": "write_file", "arguments": json.dumps({"file_path": "/work/scaffold.py", "content": NORMALIZER})},
                4: {"name": "read_file", "arguments": json.dumps({"file_path": "/work/scaffold.py"})}}
            if i == 3:
                delta = {"role": "assistant", "reasoning_content": "UNACCEPTED_TRUNCATED_THOUGHT"}
                finish_reason = "length"
                usage = {"prompt_tokens": 40, "completion_tokens": 128, "total_tokens": 168,
                         "completion_tokens_details": {"reasoning_tokens": 128}}
            elif i in calls:
                delta = {"role": "assistant", "tool_calls": [{"index": 0, "id": f"call-{i}", "type": "function", "function": calls[i]}]}
                finish_reason = "tool_calls"
                usage = {"prompt_tokens": 40, "completion_tokens": 80, "total_tokens": 120}
            else:
                delta = {"role": "assistant", "content": "done"}
                finish_reason = "stop"
                usage = {"prompt_tokens": 40, "completion_tokens": 2, "total_tokens": 42}
            payload = {"id": f"mock-{i}", "object": "chat.completion.chunk", "created": int(time.time()), "model": MODEL,
                       "choices": [{"index": 0, "delta": delta, "finish_reason": None}]}
            finish = {**payload, "choices": [{"index": 0, "delta": {}, "finish_reason": finish_reason}], "usage": usage}
            self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.end_headers()
            for chunk in (payload, finish): self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")
    server = ThreadingHTTPServer(("127.0.0.1", 0), API)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    cfg["teacher"]["port"] = server.server_port
    try:
        with pytest.raises(RuntimeError, match="output budget exhausted"):
            run.teacher_turn(cfg, directory, "round_001", 30)
        assert len(requests) == 3
        assert (directory / "workspace/scaffold.py").read_text() == NORMALIZER
        progress = json.loads((directory / "teacher/round_001/progress.json").read_text())
        assert progress["saved"] and not progress["validated"]
        history.append({"run": 1, "status": "failed", "error": "output budget exhausted"})
        run.feedback(directory, history, directory / "checkpoints")
        proof = run.teacher_turn(cfg, directory, "round_002", 30)
    finally:
        server.shutdown(); server.server_close(); thread.join()
    assert len(requests) == 5
    resumed = json.dumps(requests[3]["messages"])
    assert "call-2" not in resumed and "UNACCEPTED_TRUNCATED_THOUGHT" not in resumed
    first = json.loads((directory / "teacher/round_001/session.json").read_text())
    second = json.loads((directory / "teacher/round_002/session.json").read_text())
    assert first["session_ids"] != second["session_ids"]
    assert second["resumed"] is False and second["history_replayed"] is False
    assert "/work/.qwen/projects/-work/memory" not in json.dumps(requests[0]["messages"])
    assert proof["edits"] == 0 and proof["parent_stage"] == "round_001"
    assert proof["api_usage"]["response_count"] == 2
    original_task = (directory / "workspace/TASK.md").read_text()
    for request in requests:
        system = "\n".join(m.get("content", "") for m in request["messages"] if m["role"] == "system")
        assert original_task in system
        assert "会话历史、自动摘要和模型自己的计划都不能改写它" in system
    settings = json.loads((directory / "teacher/round_002/qwen_state/settings.json").read_text())
    assert settings["memory"]["enableManagedAutoMemory"] is False
    previous = directory / "teacher/round_001/scaffold.py"
    previous.write_text(NORMALIZER + "# unrecorded")
    with pytest.raises(ValueError, match="not explained"):
        run.audit(directory / "teacher/round_002", MODEL, "scaffold.py")


def test_changed_original_task_is_rejected_before_generation(project):
    _, cfg = project
    directory = run.initialize(cfg, "test-contract-tampering")
    (directory / "workspace/TASK.md").write_text("changed contract")
    with pytest.raises(ValueError, match="original task contract changed"):
        run.teacher_turn(cfg, directory, "round_001", 10)
    assert not (directory / "teacher/round_001/command.json").exists()


def test_teacher_service_failure_stops_run_without_consuming_builder_rounds(project, monkeypatch):
    _, cfg = project
    attempts = []
    class BrokenService:
        def __init__(self, *args): pass
        def close(self): pass
        def use(self, role, deadline=None):
            attempts.append(role)
            if role == "teacher":
                raise models.ModelServiceError("insufficient free GPU memory")
    monkeypatch.setattr(run, "ModelServices", BrokenService)
    monkeypatch.setattr(run, "teacher_turn", lambda *a, **kw: pytest.fail("Builder cannot start without Teacher service"))
    def worker(mode, cfg, data, source, output, seconds):
        report = ev.evaluate(ev.read_data(Path(data)), cfg, student=lambda prompt: "ANSWER: A")
        ev.save_report(output, report)
        return report["summary"]
    monkeypatch.setattr(run, "run_worker", worker)
    with pytest.raises(models.ModelServiceError, match="insufficient"):
        run.build(cfg, rounds=5, run_id="test-startup-stop")
    directory = run.ROOT / "runs/test-startup-stop"
    status = json.loads((directory / "status.json").read_text())
    assert status["status"] == "incomplete" and status["phase"] == "model_service"
    assert attempts == ["student", "teacher"]
    assert len(json.loads((directory / "history.json").read_text())) == 1
    assert not (directory / "checkpoints/round_002").exists()
    assert not (directory / "submission/scaffold.py").exists()


def test_error_feedback_preserves_observation_at_end_of_long_story(project):
    _, cfg = project
    directory = run.initialize(cfg, "test-complete-feedback")
    checkpoint = directory / "checkpoints/round_000"
    checkpoint.mkdir()
    context = "background " * 100 + "Alice did not see the final move."
    reply = "reasoning " * 100 + "\nANSWER: B"
    row = ev.answer_one(ev.Example("x", "BigToM", context, "q", ["yes", "no"], 0), None, lambda prompt: reply)
    ev.save_report(checkpoint, {"summary": ev.summarize([row]), "predictions": [row]})
    run.feedback(directory, [{"run": 0, "status": "completed", "summary": ev.summarize([row])}], checkpoint)
    error = json.loads((directory / "workspace/errors.jsonl").read_text())
    assert error["context"] == context and error["final"] == reply


@pytest.mark.parametrize("split", ["validation", "hidden"])
def test_formal_build_rejects_nonbinary_bigtom_before_model_start(project, monkeypatch, split):
    root, cfg = project
    file = root / "data" / f"{split}.jsonl"
    records = [json.loads(line) for line in file.read_text().splitlines()]
    records[0]["choices"] = ["yes"]
    run.write_rows(file, records)
    monkeypatch.setattr(run, "ModelServices", lambda *a: pytest.fail("invalid data must stop before model initialization"))
    with pytest.raises(ValueError, match="BigToM must be binary"):
        run.build(cfg, run_id="test-bad-bigtom")
    assert not (root / "runs/test-bad-bigtom").exists()


def test_qwen_file_write_and_readonly_search_have_exact_provenance(project):
    _, cfg = project
    directory = run.initialize(cfg, "test-file-write")
    stage = directory / "teacher/round_001"
    stage.mkdir()
    (stage / "before.txt").write_text(run.STUB)
    (stage / "scaffold.py").write_text(NORMALIZER)
    records = [
        {"type": "assistant", "model": MODEL, "message": {"parts": [
            {"functionCall": {"id": "find", "name": "glob", "args": {"pattern": "*.py", "path": "/work"}}},
            {"functionCall": {"id": "write", "name": "write_file", "args": {"file_path": "/work/scaffold.py", "content": NORMALIZER}}},
        ]}},
        {"systemPayload": {"uiEvent": {"event.name": "qwen-code.tool_call", "call_id": "find", "success": True}}},
        {"systemPayload": {"uiEvent": {"event.name": "qwen-code.tool_call", "call_id": "write", "success": True}}},
    ]
    run.write_rows(stage / "chat.jsonl", records)
    assert run.audit(stage, MODEL, "scaffold.py")["audit_version"] == "qwen-file-v3"
    (stage / "scaffold.py").write_text(NORMALIZER + "# operator edit")
    with pytest.raises(ValueError, match="not explained"):
        run.audit(stage, MODEL, "scaffold.py")
    records[0]["message"]["parts"][1]["functionCall"]["args"]["file_path"] = "/work/TASK.md"
    run.write_rows(stage / "chat.jsonl", records)
    with pytest.raises(ValueError, match="outside the contract"):
        run.audit(stage, MODEL, "scaffold.py")


@pytest.mark.parametrize("text,strict,content", [
    ("ANSWER: A", "A", "A"), ("reason\nANSWER: (b)", "B", "B"),
    ("A.", None, "A"), ("**B. no**", None, "B"),
    ("A. yes\nB. no\nI think", None, None), ("ANSWER: Z", None, None),
])
def test_answer_parsing(text, strict, content):
    assert ev.strict_answer(text, ["yes", "no"]) == strict
    assert ev.content_answer(text, ["yes", "no"]) == content


def test_vanilla_demo_and_public_input():
    example = ev.Example("x", "BigToM", "story", "q", ["yes", "no"], 0)
    assert "answer_index" not in example.public() and "id" not in example.public()
    prompts = []
    def student(prompt):
        prompts.append(prompt)
        return "A."
    result = ev.answer_one(example, ev.demo_source(), student)
    assert prompts == [ev.vanilla_prompt(example.public())]
    assert "Do not include any other text." in prompts[0]
    assert result["final"] == "A." and result["content_correct"] and not result["strict_correct"]
    example.public()["choices"].clear()
    assert example.choices == ["yes", "no"]


def test_student_request_is_fixed_and_user_only(project):
    _, cfg = project
    payload = ev.student_request(cfg, "q")
    assert payload == {"model": "Qwen/Qwen3.5-2B", "messages": [{"role": "user", "content": "q"}],
                       "temperature": 0.0, "max_tokens": 2048, "chat_template_kwargs": {"enable_thinking": False}}
    with pytest.raises(TypeError):
        ev.student_request(cfg, {"question": "q"})


def test_three_direct_models_share_budget_prompt_and_disable_thinking(project):
    _, cfg = project
    for role in ("student", "teacher", "deepseek"):
        body = ev.direct_request(cfg, role, "same prompt")
        assert body["max_tokens"] == 2048 and body["temperature"] == 0
        assert body["messages"] == [{"role": "user", "content": "same prompt"}]
        assert "tools" not in body and "reasoning_effort" not in body
        if role == "deepseek":
            assert body["thinking"] == {"type": "disabled"} and "chat_template_kwargs" not in body
        else:
            assert body["chat_template_kwargs"] == {"enable_thinking": False}


def test_direct_teacher_records_model_identity_without_student_labels(project, monkeypatch):
    root, cfg = project
    seen = []
    def model(config, role, prompt, api_key=None):
        seen.append((role, prompt))
        return ev.StudentReply("ANSWER: A", {"model": config[role]["name"], "reasoning_present": False,
            "finish_reason": "stop", "usage": {"completion_tokens": 4}, "output_limit_hit": False})
    monkeypatch.setattr(ev, "call_model", model)
    example = ev.Example("direct", "BigToM", "story", "q", ["yes", "no"], 0)
    report = ev.evaluate_direct([example], cfg, "teacher")
    row = report["predictions"][0]
    assert seen == [("teacher", ev.vanilla_prompt(example.public()))]
    assert "student_calls" not in row and "scaffold_final_choice" not in row
    assert row["model_calls"][0]["response"] == "ANSWER: A"
    assert report["summary"]["model_calls"] == 1 and report["summary"]["macro"]["strict"] == 1
    assert report["summary"]["protocol"]["max_tokens"] == 2048
    ev.save_report(root / "direct-results", report)


def test_direct_api_preserves_raw_response_and_disabled_thinking(project, monkeypatch):
    _, cfg = project
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    seen = []
    raw = {"id": "direct", "model": "deepseek-flash", "usage": {"completion_tokens": 4},
        "choices": [{"message": {"content": "ANSWER: A", "reasoning_content": None}, "finish_reason": "stop"}]}
    class API(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_POST(self):
            seen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200); self.end_headers(); self.wfile.write(json.dumps(raw).encode())
    server = ThreadingHTTPServer(("127.0.0.1", 0), API)
    thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
    cfg["deepseek"]["base_url"] = f"http://127.0.0.1:{server.server_port}/v1"
    try:
        reply = ev.call_model(cfg, "deepseek", "q", "test-only-key")
    finally:
        server.shutdown(); server.server_close(); thread.join()
    assert reply == "ANSWER: A" and reply.metadata["raw_response"] == raw
    assert not reply.metadata["reasoning_present"]
    assert seen[0]["thinking"] == {"type": "disabled"} and seen[0]["max_tokens"] == 2048


@pytest.mark.parametrize("role", ["student", "teacher", "deepseek"])
def test_direct_worker_returns_real_subprocess_summary(project, monkeypatch, role):
    root, cfg = project
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    seen = []
    class API(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append(body)
            response = {"id": "worker-direct", "model": body["model"],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
                "choices": [{"message": {"content": "ANSWER: A", "reasoning_content": None}, "finish_reason": "stop"}]}
            self.send_response(200); self.end_headers(); self.wfile.write(json.dumps(response).encode())
    server = ThreadingHTTPServer(("127.0.0.1", 0), API)
    thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
    if role == "deepseek":
        cfg[role]["base_url"] = f"http://127.0.0.1:{server.server_port}/v1"
    else:
        cfg[role]["port"] = server.server_port
    output = root / ("direct-worker-" + role)
    output.mkdir()
    try:
        summary = run.run_worker("direct_" + role, cfg, root / "data/hidden.jsonl", None, output, 15)
    finally:
        server.shutdown(); server.server_close(); thread.join()
    assert isinstance(summary, dict) and summary["n"] == 4 and summary["macro"]["strict"] == 1
    assert len(seen) == 4 and all(body["max_tokens"] == 2048 for body in seen)
    assert summary["protocol"]["thinking"] is False


def test_five_suite_independent_starts_and_failed_condition_not_old_score(project, monkeypatch):
    root, cfg = project
    roles, builds = [], []
    class Services:
        def __init__(self, *args): pass
        def use(self, role, **kwargs): roles.append(role)
        def close(self): pass
    monkeypatch.setattr(run, "ModelServices", Services)
    monkeypatch.setattr(run.subprocess, "check_output", lambda *args, **kwargs: "test-git-revision\n")
    def score():
        return ev.summarize([ev.answer_one(x, None, lambda prompt: "ANSWER: A")
                             for x in ev.read_data(root / "data/hidden.jsonl")])
    monkeypatch.setattr(run, "run_worker", lambda *args, **kwargs: score())
    def builder(config, run_id=None, builder="qwen"):
        builds.append((run_id, builder))
        child = run.run_path(run_id)
        first = child / "teacher/round_001"
        first.mkdir(parents=True)
        (first / "before.txt").write_text("old candidate" if builder == "qwen" else run.STUB)
        (child / "submission").mkdir()
        run.write_json(child / "submission/selection.json", {"run": 0, "reason": "fixed baseline"})
        return child
    def evaluation(config, run_id, split):
        output = root / "runs" / run_id / "evaluation/test"
        output.mkdir(parents=True)
        run.write_json(output / "comparison.json", {"vanilla": score(), "scaffold": score()})
        return output
    monkeypatch.setattr(run, "build", builder)
    monkeypatch.setattr(run, "evaluate_run", evaluation)
    directory = run.suite(cfg, "test-five")
    state = json.loads((directory / "status.json").read_text())
    assert builds == [("test-five-qwen", "qwen"), ("test-five-deepseek", "deepseek")]
    assert roles == ["student", "teacher"]
    assert state["status"] == "incomplete"
    assert state["conditions"]["qwen_scaffold"]["status"] == "failed"
    assert "summary" not in state["conditions"]["qwen_scaffold"]
    assert state["conditions"]["deepseek_scaffold"]["status"] == "completed"
    table = (directory / "main-results.md").read_text()
    assert "| Qwen9B Builder → Qwen2B | — |" in table
    assert "not a Teacher-authored scaffold" in table


def test_runtime_contract_supports_frozenset_and_observes_caught_errors():
    example = ev.Example("real", "MuMA-ToM", "fridge", "q", ["yes", "no"], 0)
    source = "def answer(example, student_call):\n    frozenset([example['context']])\n    try:\n        missing_name()\n    except Exception:\n        return student_call('q')\n"
    previous = sys.gettrace()
    row = ev.answer_one(example, source, lambda prompt: "ANSWER: A")
    assert sys.gettrace() is previous
    assert row["strict_correct"] and row["error"] is None
    assert any(e["type"] == "NameError" and "missing_name" in e["message"] for e in row["scaffold_exceptions"])
    diagnostic = ev.summarize([row])["diagnostics"]
    assert diagnostic["scaffold_exception_items"] == 1
    assert diagnostic["student_api_observed_calls"] == 0


def test_real_input_preflight_detects_swallowed_contract_error():
    source = "def answer(example, student_call):\n    try:\n        if example['context'] == 'fridge':\n            unavailable_builtin()\n    except Exception:\n        pass\n    return 'ANSWER: A'\n"
    assert ev.preflight(source)["ok"]
    example = ev.Example("real", "MuMA-ToM", "fridge", "q", ["yes", "no"], 0)
    result = ev.preflight(source, [example])
    assert not result["ok"] and result["real_cases"] == 1
    assert result["issues"][0]["contract_errors"][0]["type"] == "NameError"


def test_api_metadata_budget_alert_and_feedback_are_preserved(project):
    _, cfg = project
    directory = run.initialize(cfg, "test-observable-runtime")
    example = ev.Example("real", "BigToM", "story", "q", ["yes", "no"], 0)
    reply = ev.StudentReply("unfinished", {"model": "student", "response_id": "r1", "finish_reason": "length",
        "usage": {"prompt_tokens": 100, "completion_tokens": 2048}, "max_tokens": 2048,
        "context_limit": 4096, "output_limit_hit": True})
    row = ev.answer_one(example, None, lambda prompt: reply)
    assert type(row["student_calls"][0]["response"]) is str
    checkpoint = directory / "checkpoints/round_000"
    report = {"summary": ev.summarize([row]), "predictions": [row]}
    ev.save_report(checkpoint, report)
    alert = json.loads((checkpoint / "budget_alerts.jsonl").read_text())
    assert alert["finish_reason"] == "length" and alert["usage"]["completion_tokens"] == 2048
    assert report["summary"]["diagnostics"]["student_output_limit_hits"] == 1
    run.feedback(directory, [{"run": 0, "status": "completed", "summary": report["summary"]}], checkpoint)
    feedback = json.loads((directory / "workspace/feedback.json").read_text())
    assert feedback["execution_examples"][0]["student_calls"][0]["api"] == reply.metadata
    assert "not subtask accuracy" in feedback["metric_notes"]
    failed = directory / "checkpoints/round_001"
    failed.mkdir()
    run.feedback(directory, [{"run": 0, "status": "completed", "summary": report["summary"]},
                             {"run": 1, "status": "failed", "error": "preflight failed"}], failed)
    retained = json.loads((directory / "workspace/feedback.json").read_text())
    assert retained["execution_examples"] == feedback["execution_examples"]


def test_worker_preserves_traceback_and_scaffold_line(tmp_path):
    source = "def answer(example, student_call):\n    return 1 / 0\n"
    run.worker("preflight", {}, None, source, tmp_path)
    error = json.loads((tmp_path / "worker_error.json").read_text())
    assert error["error"].startswith("ZeroDivisionError")
    assert 'File "<scaffold>", line 2' in error["traceback"]


def test_cli_stream_lifetime_override_is_effective(project, monkeypatch):
    _, cfg = project
    if not Path(cfg["qwen_code"]).exists() or not shutil.which("bwrap"):
        pytest.skip("local Qwen Code/bwrap unavailable")
    monkeypatch.setenv("QWEN_STREAM_MAX_LIFETIME_MS", "1")
    directory = run.initialize(cfg, "test-stream-lifetime")
    run.feedback(directory, [{"run": 0, "status": "completed", "summary": {}}], directory / "checkpoints")
    seen = []
    class API(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_POST(self):
            seen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.end_headers()
            for _ in range(5):
                self.wfile.write(b'data: {"choices":[{"index":0,"delta":{"content":"done "},"finish_reason":null}]}\n\n')
                self.wfile.flush()
                time.sleep(.04)
            self.wfile.write(b'data: {"choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}\n\ndata: [DONE]\n\n')
    server = ThreadingHTTPServer(("127.0.0.1", 0), API)
    thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
    cfg["teacher"]["port"] = server.server_port
    try:
        # Fake provider ends without writing code: exit must be normal, authorship rejection is expected.
        with pytest.raises(ValueError, match="source is not explained"):
            run.teacher_turn(cfg, directory, "round_001", 30)
    finally:
        server.shutdown(); server.server_close(); thread.join()
    stage = directory / "teacher/round_001"
    command = json.loads((stage / "command.json").read_text())
    index = command.index("QWEN_STREAM_MAX_LIFETIME_MS")
    assert command[index + 1] == "0"
    assert len(seen) == 1 and json.loads((stage / "result.json").read_text())["exit"] == 0
    assert json.loads((stage / "api_usage.json").read_text())["api_error_count"] == 0


def test_exception_observation_is_per_evaluation_thread():
    source = "def answer(example, student_call):\n    try:\n        if example['context'] == 'bad':\n            missing_name()\n    except Exception:\n        pass\n    return 'ANSWER: A'\n"
    examples = [ev.Example(str(i), "BigToM", "bad" if i % 2 else "good", "q", ["yes", "no"], 0) for i in range(12)]
    report = ev.evaluate(examples, {"workers": 4}, source, student=lambda prompt: "ANSWER: A")
    assert [bool(r["scaffold_exceptions"]) for r in report["predictions"]] == [bool(i % 2) for i in range(12)]


def test_direct_solver_can_skip_student_and_has_no_raw_student_score():
    source = "def answer(example, student_call):\n    return 'ANSWER: ' + chr(65 + example['choices'].index(example['context']))\n"
    ev.preflight("def answer(example, student_call):\n    return 'ANSWER: A'\n")
    example = ev.Example("x", "BigToM", "no", "q", ["yes", "no"], 1)
    row = ev.answer_one(example, source, lambda prompt: pytest.fail("direct solver cannot call Student"))
    assert row["error"] is None and row["strict_correct"]
    assert row["student_calls"] == [] and row["answer_path"] == "no_student_call"
    assert row["last_student_strict"] is None and row["student_final_choice"] is None
    summary = ev.summarize([row])
    assert summary["no_student_call_fraction"] == 1 and summary["raw_n"] == 0
    assert summary["macro"]["strict"] == 1 and summary["macro"]["raw_strict"] is None


def test_hybrid_solver_can_override_student_and_raw_denominator_excludes_direct_items():
    source = "def answer(example, student_call):\n    if example['context'] == 'call':\n        student_call('q')\n    return 'ANSWER: A'\n"
    ev.preflight(source)
    records = [ev.Example(str(i), "BigToM", context, "q", ["yes", "no"], 0)
               for i, context in enumerate(("direct", "call"))]
    report = ev.evaluate(records, {"workers": 1}, source, student=lambda prompt: "ANSWER: B")
    direct, hybrid = report["predictions"]
    assert direct["answer_path"] == "no_student_call" and hybrid["answer_path"] == "student_called"
    assert hybrid["student_final_choice"] == "B" and hybrid["scaffold_final_choice"] == "A"
    assert hybrid["error"] is None and hybrid["strict_correct"] and not hybrid["last_student_strict"]
    score = report["summary"]
    assert score["no_student_call_n"] == 1 and score["no_student_call_fraction"] == 0.5
    assert score["raw_n"] == score["datasets"]["BigToM"]["raw_n"] == 1
    assert score["macro"]["raw_format"] == 1 and score["macro"]["strict"] == 1


def test_failed_student_call_is_preserved_when_scaffold_recovers_or_fails():
    example = ev.Example("x", "BigToM", "story", "q", ["yes", "no"], 0)
    def unavailable(prompt):
        raise RuntimeError("Student unavailable")
    source = "def answer(example, student_call):\n    try:\n        return student_call('q')\n    except Exception:\n        return 'ANSWER: A'\n"
    row = ev.answer_one(example, source, unavailable)
    assert row["strict_correct"] and row["last_student_strict"] is None
    assert row["answer_path"] == "student_called" and row["student_calls"][0]["error"] == "Student unavailable"
    row = ev.answer_one(example, ev.demo_source(), unavailable)
    assert row["error"] and not row["strict_correct"]


def test_qwen_replay_tolerates_only_old_line_end_whitespace():
    before = 'def f():\n    text = "keep  two spaces"\n    \n    return text\n'
    old = 'def f():\n    text = "keep  two spaces"\n\n    return text'
    new = 'def f():\n    return "new  content"'
    assert run.replay_qwen_edit(before, old, new) == new + "\n"
    with pytest.raises(ValueError, match="cannot be replayed"):
        run.replay_qwen_edit(before, old.replace('"keep  two spaces"', '"keep two spaces"'), new)
    with pytest.raises(ValueError, match="ambiguous"):
        run.replay_qwen_edit("x\nx\n", "x", "y")


def test_normalized_replay_does_not_allow_unrecorded_new_source(project):
    _, cfg = project
    directory = run.initialize(cfg, "test-whitespace")
    stage = directory / "teacher/round_001"
    stage.mkdir()
    before = "def f():\n    \n    return 1\n"
    new = "def f():\n    return 2"
    (stage / "before.txt").write_text(before)
    (stage / "scaffold.py").write_text(new + "\n")
    run.write_rows(stage / "chat.jsonl", [
        {"type":"assistant", "model":MODEL, "message":{"parts":[{"functionCall":{"id":"w", "name":"edit", "args":{
            "file_path":"/work/scaffold.py", "old_string":before.replace("    \n", "\n").rstrip("\n"), "new_string":new}}}]}},
        {"systemPayload":{"uiEvent":{"event.name":"qwen-code.tool_call", "call_id":"w", "success":True}}},
    ])
    assert run.audit(stage, MODEL, "scaffold.py")["edits"] == 1
    (stage / "scaffold.py").write_text(new.replace("2", "3") + "\n")
    with pytest.raises(ValueError, match="not explained"):
        run.audit(stage, MODEL, "scaffold.py")




def test_deepseek_provenance_requires_its_model_and_verbatim_source(project):
    _, cfg = project
    directory = run.initialize(cfg, "test-deepseek-proof", "deepseek")
    proof = recorded_edit(directory, "round_001", "scaffold.py", NORMALIZER)
    assert proof["model"] == "deepseek-flash"
    stage = directory / "teacher/round_001"
    (stage / "scaffold.py").write_text(NORMALIZER + "# operator fix")
    with pytest.raises(ValueError, match="not explained"):
        run.audit(stage, "deepseek-flash", "scaffold.py")
    with pytest.raises(ValueError, match="different model"):
        recorded_edit(directory, "wrong-model", "scaffold.py", NORMALIZER, model="gpt-6-sol")


def test_student_http_payload_and_error_feedback(project):
    _, cfg = project
    seen = []
    class API(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append(payload)
            failure = payload["messages"][0]["content"] == "fail"
            self.send_response(400 if failure else 200)
            self.end_headers()
            self.wfile.write(b'{"error":"prompt too long"}' if failure else b'{"choices":[{"message":{"content":"A."}}]}')
    server = ThreadingHTTPServer(("127.0.0.1", 0), API)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    cfg["student"]["port"] = server.server_port
    try:
        assert ev.call_student(cfg, "q") == "A."
        assert seen[0] == ev.student_request(cfg, "q")
        with pytest.raises(RuntimeError, match="prompt too long"):
            ev.call_student(cfg, "fail")
    finally:
        server.shutdown(); server.server_close(); thread.join()


def test_preflight_checks_interface_and_imports(tmp_path):
    with pytest.raises(TypeError, match="return a string"):
        ev.preflight("def answer(example, student_call):\n    return None\n")
    with pytest.raises(ValueError, match="whitelist"):
        ev.preflight("import os\ndef answer(example, student_call):\n    return student_call('q')\n")
    run.run_worker("preflight", {}, None, NORMALIZER, tmp_path, 15)


def test_full_loop_failed_code_feedback_normalization_and_selected_evaluation(project, monkeypatch):
    root, cfg = project
    switches, evaluations, feedback = [], [], []
    class FakeServices:
        def __init__(self, *args): pass
        def close(self): pass
        def use(self, role, deadline=None): switches.append(role)
    monkeypatch.setattr(run, "ModelServices", FakeServices)
    def teacher(cfg, directory, stage, seconds, selecting=False):
        feedback.append(json.loads((directory / "workspace/feedback.json").read_text()))
        if selecting:
            return recorded_edit(directory, stage, "selection.json", json.dumps({"run": 2, "reason": "repair format"}))
        source = "def answer(example, student_call):\n    raise ValueError('candidate bug')\n" if stage == "round_001" else NORMALIZER
        return recorded_edit(directory, stage, "scaffold.py", source)
    def worker(mode, cfg, data, source, output, seconds):
        if mode == "preflight":
            return ev.preflight(source)
        evaluations.append(source)
        report = ev.evaluate(ev.read_data(Path(data)), cfg, source, student=lambda prompt: "A.")
        ev.save_report(output, report)
        return report["summary"]
    monkeypatch.setattr(run, "teacher_turn", teacher)
    monkeypatch.setattr(run, "run_worker", worker)
    directory = run.build(cfg, rounds=2, run_id="test-loop")
    history = json.loads((directory / "history.json").read_text())
    assert history[0]["summary"]["macro"]["strict"] == 0
    assert history[0]["summary"]["macro"]["content"] == 1
    assert history[1]["status"] == "failed"
    assert feedback[1]["latest"]["status"] == "failed"
    assert len(evaluations) == 2  # invalid preflight never calls Student
    assert history[2]["summary"]["macro"] == {"strict": 1, "content": 1, "format": 1, "raw_strict": 0, "raw_content": 1, "raw_format": 0}
    assert run.selected_source(directory, cfg) == NORMALIZER
    assert all("answer_index" not in json.loads(line) for line in (directory / "workspace/validation.jsonl").read_text().splitlines())
    output = run.evaluate_run(cfg, "test-loop", "hidden")
    assert json.loads((output / "comparison.json").read_text())["scaffold"]["macro"]["strict"] == 1
    assert "student" in switches and "teacher" in switches
    (directory / "submission/scaffold.py").write_text(NORMALIZER + "# outside edit")
    with pytest.raises(ValueError, match="differs from evaluated"):
        run.selected_source(directory, cfg)


def test_no_selection_is_incomplete_without_auto_selection(project, monkeypatch):
    _, cfg = project
    class FakeServices:
        def __init__(self, *args): pass
        def close(self): pass
        def use(self, role, deadline=None): pass
    monkeypatch.setattr(run, "ModelServices", FakeServices)
    monkeypatch.setattr(run, "teacher_turn", lambda *args, **kwargs: (_ for _ in ()).throw(ValueError("Teacher did not choose")))
    def worker(mode, cfg, data, source, output, seconds):
        report = ev.evaluate(ev.read_data(Path(data)), cfg, student=lambda prompt: "ANSWER: A")
        ev.save_report(output, report)
        return report["summary"]
    monkeypatch.setattr(run, "run_worker", worker)
    with pytest.raises(ValueError, match="did not choose"):
        run.build(cfg, rounds=1, run_id="test-incomplete")
    directory = run.ROOT / "runs/test-incomplete"
    assert json.loads((directory / "status.json").read_text())["status"] == "incomplete"
    assert not (directory / "submission/scaffold.py").exists()


def test_direct_candidate_completes_loop_feedback_and_main_report(project, monkeypatch):
    _, cfg = project
    source = "def answer(example, student_call):\n    return 'ANSWER: A'\n"  # Mock candidate, not a research solver.
    requests = []
    class FakeServices:
        def __init__(self, *args): pass
        def close(self): pass
        def use(self, role, deadline=None): pass
    monkeypatch.setattr(run, "ModelServices", FakeServices)
    def teacher(cfg, directory, stage, seconds, selecting=False):
        output = json.dumps({"run": 1, "reason": "direct mock candidate"}) if selecting else source
        return recorded_edit(directory, stage, "selection.json" if selecting else "scaffold.py", output)
    monkeypatch.setattr(run, "teacher_turn", teacher)
    def worker(mode, cfg, data, candidate, output, seconds):
        if mode == "preflight":
            return ev.preflight(candidate)
        def student(prompt):
            requests.append(prompt)
            return "A."
        report = ev.evaluate(ev.read_data(Path(data)), cfg, candidate, student=student)
        ev.save_report(output, report)
        return report["summary"]
    monkeypatch.setattr(run, "run_worker", worker)
    directory = run.build(cfg, rounds=1, run_id="test-direct")
    summary = json.loads((directory / "checkpoints/round_001/summary.json").read_text())
    assert summary["student_calls"] == summary["raw_n"] == 0 and summary["no_student_call_fraction"] == 1
    assert "| 1 | completed | 1.0000 | 1.0000 | 1.0000 | — |" in (directory / "comparison.md").read_text()
    run.evaluate_run(cfg, "test-direct", "hidden")
    assert len(requests) == 8  # Only four validation + four hidden Vanilla controls call the model.
    text = run.main_results(["test-direct"]).read_text()
    assert "Qwen3.5-9B Builder: no-Student-call fraction = 1.0000" in text


def test_remote_deepseek_loop_and_three_group_main_results(project, monkeypatch):
    _, cfg = project
    switches = []
    class FakeServices:
        def __init__(self, *args): pass
        def close(self): pass
        def use(self, role, deadline=None): switches.append(role)
    monkeypatch.setattr(run, "ModelServices", FakeServices)
    def worker(mode, cfg, data, source, output, seconds):
        if mode == "preflight":
            return ev.preflight(source)
        report = ev.evaluate(ev.read_data(Path(data)), cfg, source, student=lambda prompt: "A.")
        ev.save_report(output, report)
        return report["summary"]
    monkeypatch.setattr(run, "run_worker", worker)
    def deepseek(cfg, directory, stage, seconds, selecting=False):
        after = json.dumps({"run": 1, "reason": "normalize the Student option"}) if selecting else NORMALIZER
        return recorded_edit(directory, stage, "selection.json" if selecting else "scaffold.py", after)
    monkeypatch.setattr(run, "teacher_turn", deepseek)
    directory = run.build(cfg, rounds=1, run_id="deepseek-01", builder="deepseek")
    assert switches == ["student", "student"]
    manifest = json.loads((directory / "manifest.json").read_text())
    assert manifest["builder"]["model"] == "deepseek-flash"
    assert json.loads((directory / "submission/selection.json").read_text())["origin"] == "deepseek_builder"
    assert run.selected_source(directory, cfg) == NORMALIZER
    run.evaluate_run(cfg, "deepseek-01", "hidden")
    assert json.loads((directory / "history.json").read_text())[1]["summary"]["macro"]["strict"] == 1
    # A second, worse evaluation is preserved, but cannot be cherry-picked or counted as another independent run.
    repeated = directory / "evaluation/hidden-zzzz"
    repeated.mkdir()
    first = sorted((directory / "evaluation").glob("hidden-*/comparison.json"))[0]
    scores = json.loads(first.read_text())
    scores["scaffold"] = scores["vanilla"]
    run.write_json(repeated / "comparison.json", scores)
    def qwen(cfg, directory, stage, seconds, selecting=False):
        after = json.dumps({"run": 0, "reason": "retain Vanilla"}) if selecting else NORMALIZER
        return recorded_edit(directory, stage, "selection.json" if selecting else "scaffold.py", after)
    monkeypatch.setattr(run, "teacher_turn", qwen)
    for run_id in ("qwen-01", "qwen-02"):
        run.build(cfg, rounds=1, run_id=run_id)
        run.evaluate_run(cfg, run_id, "hidden")
    text = run.main_results(["qwen-01", "qwen-02", "deepseek-01", "deepseek-01"]).read_text()
    assert "| Student (no scaffold) | 3 |" in text
    assert "| Qwen3.5-9B Builder | 2 |" in text
    assert "| DeepSeek Flash Builder | 1 | 1.0000 | 1.0000 | 1.0000 | 1.0000 | 1.0000 (sd —) | +1.0000 |" in text
    assert "0.0000 ± 0.0000" in text and "Qwen 2/2; DeepSeek 0/1" in text
    manifest["code_hashes"]["evaluate.py"] = "different scorer"
    run.write_json(directory / "manifest.json", manifest)
    with pytest.raises(ValueError, match="cannot pool"):
        run.main_results(["qwen-01", "deepseek-01"])
    manifest["protocol"] = {"version": "local-tom-v2"}
    run.write_json(directory / "manifest.json", manifest)
    text = run.main_results(["deepseek-01"]).read_text()
    assert "| DeepSeek Flash Builder | 0 |" in text and "incompatible protocol" in text


def test_authorship_and_existing_run_are_not_inferred(project):
    _, cfg = project
    directory = run.initialize(cfg, "test-source")
    with pytest.raises(FileExistsError):
        run.initialize(cfg, "test-source")
    proof = recorded_edit(directory, "round_001", "scaffold.py", NORMALIZER)
    assert proof["edits"] == 1
    (directory / "teacher/round_001/scaffold.py").write_text(NORMALIZER + "# unlogged")
    with pytest.raises(ValueError, match="not explained"):
        run.audit(directory / "teacher/round_001", MODEL, "scaffold.py")


def test_model_process_selection_is_weight_path_scoped(project, monkeypatch):
    root, cfg = project
    service = models.ModelServices(cfg, root / "config.yaml", root / "logs")
    output = f"11 python -m vllm.entrypoints.openai.api_server --model {shlex.quote(cfg['student']['path'])}\n12 python -m vllm.entrypoints.openai.api_server --model /other/model\n13 python unrelated.py\n"
    monkeypatch.setattr(models.subprocess, "check_output", lambda *args, **kwargs: output)
    assert service.owned_pids() == [11]


def test_failed_server_start_exits_and_preserves_space_in_config_path(project, monkeypatch):
    root, cfg = project
    service = models.ModelServices(cfg, root / "config.yaml", root / "logs")
    seen = []
    monkeypatch.setattr(service, "ready", lambda *args: False)
    monkeypatch.setattr(service, "owned_pids", lambda: [])
    monkeypatch.setattr(models.time, "sleep", lambda seconds: None)
    def start(command, **kwargs):
        seen.append(command)
        return type("Process", (), {"poll": lambda self: 1})()
    monkeypatch.setattr(models.subprocess, "Popen", start)
    with pytest.raises(RuntimeError, match="启动失败"):
        service.use("student")
    assert seen[0][-1] == str(root / "config.yaml")
    assert "project with spaces" in seen[0][-1]


@pytest.mark.parametrize("selecting", [False, True])
def test_actual_qwen_tools_and_readonly_resources_with_mock_model(project, selecting):
    _, cfg = project
    if not Path(cfg["qwen_code"]).exists() or not shutil.which("bwrap"):
        pytest.skip("local Qwen Code/bwrap unavailable")
    directory = run.initialize(cfg, "test-qwen")
    run.feedback(directory, [{"run": 0, "status": "completed", "summary": {}}], directory / "checkpoints")
    filename = "selection.json" if selecting else "scaffold.py"
    before = (directory / "workspace" / filename).read_text()
    after = json.dumps({"run": 0, "reason": "keep baseline"}) if selecting else NORMALIZER
    task = (directory / "workspace/TASK.md").read_text()
    requests = []
    class API(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_POST(self):
            requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            i = len(requests)
            calls = {
                1: {"name": "read_file", "arguments": json.dumps({"file_path": "/work/" + filename})},
                2: {"name": "edit", "arguments": json.dumps({"file_path": "/work/" + filename, "old_string": before, "new_string": after})},
                3: {"name": "read_file", "arguments": json.dumps({"file_path": "/work/TASK.md"})},
                4: {"name": "edit", "arguments": json.dumps({"file_path": "/work/TASK.md", "old_string": task, "new_string": "tampered"})}}
            delta = {"role": "assistant", "content": "done"} if i >= 5 else {
                "role": "assistant", "tool_calls": [{"index": 0, "id": f"tool-{i}", "type": "function", "function": calls[i]}]}
            payload = {"id": f"mock-{i}", "object": "chat.completion.chunk", "created": int(time.time()), "model": MODEL,
                       "choices": [{"index": 0, "delta": delta, "finish_reason": None}]}
            finish = {**payload, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop" if i >= 5 else "tool_calls"}]}
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for chunk in (payload, finish): self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")
    server = ThreadingHTTPServer(("127.0.0.1", 0), API)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    cfg["teacher"]["port"] = server.server_port
    try:
        proof = run.teacher_turn(cfg, directory, "round_001", 30, selecting)
    finally:
        server.shutdown(); server.server_close(); thread.join()
    for request in requests:
        assert request["max_tokens"] == 32768
        assert all(request[k] == v for k, v in cfg["teacher_sampling"].items())
        assert request["chat_template_kwargs"]["enable_thinking"] is True
        system = "\n".join(m.get("content", "") for m in request["messages"] if m["role"] == "system")
        assert "Verify (Tests)" not in system and "run_shell_command" not in system
        assert task in system and len(system) < 6000
    assert proof["edits"] == 1
    assert (directory / "workspace" / filename).read_text() == after
    assert {tool["function"]["name"] for tool in requests[0]["tools"]} == set(run.QWEN_READ_TOOLS + run.QWEN_WRITE_TOOLS)
    assert (directory / "workspace/TASK.md").read_text() == task
    chat = [json.loads(line) for line in (directory / "teacher/round_001/chat.jsonl").read_text().splitlines()]
    assert {row["contextWindowSize"] for row in chat if row.get("type") == "assistant"} == {131072}


@pytest.mark.parametrize("prompt_tokens", [100000, 120000])
def test_native_compaction_blocked_before_inference_and_fresh_retry(project, prompt_tokens):
    _, cfg = project
    if not Path(cfg["qwen_code"]).exists() or not shutil.which("bwrap"):
        pytest.skip("local Qwen Code/bwrap unavailable")
    directory = run.initialize(cfg, f"test-no-compression-{prompt_tokens}")
    history = [{"run": 0, "status": "completed", "summary": {}}]
    run.feedback(directory, history, directory / "checkpoints")
    requests = []
    class API(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append(body)
            i = len(requests)
            calls = {
                1: {"name": "read_file", "arguments": json.dumps({"file_path": "/work/scaffold.py"})},
                2: {"name": "write_file", "arguments": json.dumps({"file_path": "/work/scaffold.py", "content": NORMALIZER})},
                3: {"name": "read_file", "arguments": json.dumps({"file_path": "/work/scaffold.py"})}}
            delta = {"role": "assistant", "tool_calls": [{"index": 0, "id": f"native-{i}", "type": "function", "function": calls[i]}]} if i in calls else {"role": "assistant", "content": "done"}
            usage = {"prompt_tokens": prompt_tokens if i == 2 else 40, "completion_tokens": 80, "total_tokens": (prompt_tokens if i == 2 else 40) + 80}
            payload = {"id": f"native-{i}", "object": "chat.completion.chunk", "created": int(time.time()), "model": MODEL,
                       "choices": [{"index": 0, "delta": delta, "finish_reason": None}]}
            finish = {**payload, "choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls" if i in calls else "stop"}], "usage": usage}
            self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.end_headers()
            for chunk in (payload, finish): self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")
    server = ThreadingHTTPServer(("127.0.0.1", 0), API)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    cfg["teacher"]["port"] = server.server_port
    try:
        with pytest.raises(RuntimeError, match="automatic compression blocked before inference"):
            run.teacher_turn(cfg, directory, "round_001", 30)
        assert len(requests) == 2  # No summary request ever reached the model server.
        stage = directory / "teacher/round_001"
        policy = json.loads((stage / "compression_policy.json").read_text())
        assert policy["blocked_requests"] >= 1 and policy["forwarded_requests"] == 2
        result = json.loads((stage / "result.json").read_text())
        assert result["stop_reason"] == "compression_blocked"
        progress = json.loads((stage / "progress.json").read_text())
        assert progress["saved"] and not progress["validated"]
        assert (directory / "workspace/scaffold.py").read_text() == NORMALIZER
        chat = [json.loads(x) for x in (stage / "chat.jsonl").read_text().splitlines()]
        assert not any(r.get("subtype") == "chat_compression" and r.get("systemPayload", {}).get("info", {}).get("compressionStatus") == 1 for r in chat)
        history.append({"run": 1, "status": "failed", "error": "automatic compression blocked before inference"})
        run.feedback(directory, history, directory / "checkpoints")
        proof = run.teacher_turn(cfg, directory, "round_002", 30)
    finally:
        server.shutdown(); server.server_close(); thread.join()
    assert proof["parent_stage"] == "round_001" and proof["edits"] == 0
    assert not any(run.compression_request(r) for r in requests)
    assert "native-2" not in json.dumps(requests[2]["messages"])
    sessions = [json.loads((directory / f"teacher/round_{i:03d}/session.json").read_text()) for i in (1, 2)]
    assert sessions[0]["session_ids"] != sessions[1]["session_ids"]
    assert not any("--resume" in json.loads((directory / f"teacher/round_{i:03d}/command.json").read_text()) for i in (1, 2))


def test_compression_detection_covers_both_native_paths_without_matching_history():
    directive = run.COMPRESSION_DIRECTIVE
    cold = {"messages": [{"role": "system", "content": "summarize"}, {"role": "user", "content": directive}]}
    shared = {"messages": [{"role": "user", "content": "old history"}, {"role": "user", "content": [
        {"type": "text", "text": "Summarize. Do not call tools; tool execution is disabled for this request. " + directive}]}]}
    assert run.compression_request(cold) and run.compression_request(shared)
    assert not run.compression_request({"messages": [*cold["messages"], {"role": "tool", "content": "read result"}]})
    assert not run.compression_request({"messages": [{"role": "user", "content": "Edit scaffold.py"}]})


def test_service_ready_requires_actual_context_not_only_model_name(project):
    root, cfg = project
    class API(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_GET(self):
            self.send_response(200); self.end_headers()
            self.wfile.write(json.dumps({"data": [{"id": MODEL, "max_model_len": 65536}]}).encode())
    server = ThreadingHTTPServer(("127.0.0.1", 0), API)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    cfg["teacher"]["port"] = server.server_port
    try:
        service = models.ModelServices(cfg, root / "config.yaml", root / "logs")
        assert not service.ready("teacher")  # A reused 64K server is not a 128K server.
        assert service.ready("teacher", verify=False)
        cfg["teacher"]["context"] = 65536
        assert service.ready("teacher")
    finally:
        server.shutdown(); server.server_close(); thread.join()


def test_unvalidated_cli_upgrade_refuses_to_start_gateway(tmp_path):
    (tmp_path / "package.json").write_text(json.dumps({"version": "0.25.0"}))
    cli = tmp_path / "cli-entry.js"
    cli.touch()
    with pytest.raises(models.ModelServiceError, match="compression implementation changed"):
        with run.no_compression_gateway(str(cli), "http://127.0.0.1:1/v1", "EMPTY", tmp_path, False, 1):
            pytest.fail("Unknown CLI must not start a gateway")


def test_deepseek_native_cli_thinking_and_tool_history_survive_gateway(project):
    _, cfg = project
    directory = run.initialize(cfg, "test-deepseek-gateway", "deepseek")
    run.feedback(directory, [{"run": 0, "status": "completed", "summary": {}}], directory / "checkpoints")
    requests = []
    class API(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append(body)
            assert self.headers["Authorization"] == "Bearer local-test-not-a-secret"
            i = len(requests)
            calls = {
                1: {"name": "read_file", "arguments": json.dumps({"file_path": "/work/scaffold.py"})},
                2: {"name": "write_file", "arguments": json.dumps({"file_path": "/work/scaffold.py", "content": NORMALIZER})}}
            delta = {"role": "assistant", "reasoning_content": f"reason-{i}"}
            delta.update({"tool_calls": [{"index": 0, "id": f"ds-{i}", "type": "function", "function": calls[i]}]} if i in calls else {"content": "done"})
            payload = {"id": f"ds-{i}", "object": "chat.completion.chunk", "created": int(time.time()), "model": cfg["deepseek"]["model"],
                       "choices": [{"index": 0, "delta": delta, "finish_reason": None}]}
            finish = {**payload, "choices": [{"index": 0, "delta": {}, "finish_reason": "tool_calls" if i in calls else "stop"}],
                      "usage": {"prompt_tokens": 40, "completion_tokens": 80, "total_tokens": 120}}
            self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.end_headers()
            for chunk in (payload, finish): self.wfile.write(f"data: {json.dumps(chunk)}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")
    server = ThreadingHTTPServer(("127.0.0.1", 0), API)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    cfg["deepseek"]["base_url"] = f"http://127.0.0.1:{server.server_port}/v1"
    try:
        proof = run.teacher_turn(cfg, directory, "round_001", 30)
    finally:
        server.shutdown(); server.server_close(); thread.join()
    assert proof["edits"] == 1
    assert len(requests) == 3
    assert all(r["thinking"] == {"type": "enabled"} and r["reasoning_effort"] == "high" for r in requests)
    assert any(m.get("reasoning_content") == "reason-1" for m in requests[1]["messages"] if m["role"] == "assistant")
    policy = json.loads((directory / "teacher/round_001/compression_policy.json").read_text())
    assert policy["accepted_summaries"] == 0 and policy["forwarded_requests"] == 3


def test_gateway_closes_retry_before_cli_usage_logging_with_fragmented_sse(project):
    root, cfg = project
    stage = root / "gateway-fragments"
    stage.mkdir()
    requests = []
    class API(BaseHTTPRequestHandler):
        def log_message(self, *args): pass
        def do_POST(self):
            requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.end_headers()
            events = [
                {"choices": [{"delta": {"content": "partial"}, "finish_reason": None}]},
                {"choices": [{"delta": {}, "finish_reason": "length"}]},
                {"choices": [], "usage": {"prompt_tokens": 12, "completion_tokens": 4, "total_tokens": 16}}]
            payload = "".join(f"data: {json.dumps(e)}\r\n\r\n" for e in events).encode() + b"data: [DONE]\r\n\r\n"
            for i in range(0, len(payload), 7):
                self.wfile.write(payload[i:i+7]); self.wfile.flush()
    server = ThreadingHTTPServer(("127.0.0.1", 0), API)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with run.no_compression_gateway(cfg["qwen_code"], f"http://127.0.0.1:{server.server_port}/v1", "EMPTY", stage, False, 10) as gate:
            request = urllib.request.Request(gate["endpoint"] + "/chat/completions",
                data=json.dumps({"model": MODEL, "messages": [{"role": "user", "content": "q"}], "stream": True, "max_tokens": 16}).encode(),
                headers={"Content-Type": "application/json"})
            with opener.open(request, timeout=5) as response:
                raw = response.read()
            assert b"[DONE]" in raw and gate["capped"].is_set()
            with pytest.raises(urllib.error.HTTPError) as exc:
                opener.open(request, timeout=5)
            assert exc.value.code == 409
    finally:
        server.shutdown(); server.server_close(); thread.join()
    assert len(requests) == 1
    report = json.loads((stage / "compression_policy.json").read_text())
    assert report["output_cap"]["finish_reason"] == "length"
    assert report["output_cap"]["usage"]["completion_tokens"] == 4
    assert report["rejected_after_output_cap"] == 1
    assert report["blocked_requests"] == 0
