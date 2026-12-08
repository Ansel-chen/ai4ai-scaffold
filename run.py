"""本地 AI4AI。先读 build()：Teacher 写代码 → 运行 scaffold 验证 → 反馈 → Teacher 修改。"""
from __future__ import annotations

import argparse
import copy
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import threading
import fcntl
import hashlib
import json
import multiprocessing
import os
import re
import shutil
import shlex
import statistics
import subprocess
import time
import traceback
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import yaml

from evaluate import PROTOCOL, demo_source, evaluate, evaluate_direct, preflight, read_data, save_report
from models import ModelServiceError, ModelServices

ROOT = Path(__file__).resolve().parent
STUB = 'def answer(example, student_call):\n    raise ValueError("Teacher must implement answer")\n'
QWEN_READ_TOOLS = ("read_file", "glob", "grep_search", "list_directory")
QWEN_WRITE_TOOLS = ("edit", "write_file")
EXCLUDED = ("run_shell_command", "notebook_edit", "get_goal", "update_goal", "agent", "list_agents",
            "send_message", "task_stop", "enter_worktree", "exit_worktree", "tool_search", "skill",
            "record_artifact", "report_findings")
VALIDATION_FEEDBACK_SCHEMA = "paired-validation-v1"
PAIRED_CATEGORIES = {
    "preserved_correct": "原本正确、现在仍正确",
    "rescued": "原本错误、现在救回",
    "regressed": "原本正确、现在做错",
    "both_wrong": "两者都错误",
}


def sha(value):
    return hashlib.sha256(value.encode() if isinstance(value, str) else value).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def write_rows(path, rows):
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def reported_api_usage(rows, model):
    """Summarize provider-reported token counts and timing without prompts or credentials."""
    events = [row.get("systemPayload", {}).get("uiEvent", {}) for row in rows]
    responses = [event for event in events if event.get("event.name") == "qwen-code.api_response"]
    fields = ("input_token_count", "cached_content_token_count", "output_token_count",
              "thoughts_token_count", "total_token_count", "duration_ms", "ttft_ms")
    return {"model": model, "response_count": len(responses),
            "api_error_count": sum(event.get("event.name") == "qwen-code.api_error" for event in events),
            "reported": {field: sum(int(event.get(field, 0) or 0) for event in responses) for field in fields}}


def timestamp():
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")


def stage_seconds(deadline, maximum):
    """每个阶段服从同一个截止时间，不为当前请求额外延长实验。"""
    remaining = min(float(maximum), deadline - time.monotonic())
    if remaining <= 0:
        raise TimeoutError("experiment wall-clock budget exhausted")
    return remaining


def output_budget_exhausted(state, limit):
    """客户端未记录 finish_reason；用服务回报的实际输出量检测触顶。"""
    for path in (state / "usage").glob("token-usage-*.jsonl"):
        new_bytes = path.read_bytes()
        for line in new_bytes.decode("utf-8", errors="replace").splitlines():
            try:
                if json.loads(line).get("outputTokens", 0) >= limit:
                    return True
            except json.JSONDecodeError:
                continue  # 客户端可能正在追加最后一行。
    return False


def complete_chat(raw):
    """保留完整 JSONL 记录；仅丢弃中断时未写完的最后一条，不补写内容。"""
    lines = raw.splitlines(keepends=True)
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        try:
            json.loads(line)
        except (json.JSONDecodeError, UnicodeDecodeError):
            if i != len(lines) - 1 or line.endswith(b"\n"):
                raise ValueError("original chat contains a damaged complete record")
            return raw[:-len(line)], len(line)
    return raw if not raw or raw.endswith(b"\n") else raw + b"\n", 0


def run_path(run_id):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", run_id):
        raise ValueError("invalid run ID")
    return ROOT / "runs" / run_id


def builder_config(cfg, builder):
    """The self Builder uses the frozen Student weights with a separate coding service profile."""
    if builder != "self":
        return cfg
    effective = copy.deepcopy(cfg)
    effective["teacher"] = {**cfg["teacher"], **cfg["self_builder"],
                            "name": cfg["student"]["name"], "path": cfg["student"]["path"]}
    return effective


def builder_origin(builder):
    return {"qwen": "qwen_teacher", "deepseek": "deepseek_builder", "self": "student_self_builder",
            "qwen_api": "qwen27b_api_builder"}[builder]


def builder_info(cfg, builder):
    if builder in ("qwen", "self"):
        return {"kind": builder, "model": cfg["teacher"]["name"], "platform": "qwen-code",
                "same_weights_as_student": builder == "self",
                "auto_memory": False, "session_policy": "fresh_source_feedback", "compression_policy": "block_before_inference",
                "task_contract": "original_text_in_system_prompt",
                "sampling": cfg["teacher_sampling"], "output_tokens": cfg["teacher_output_tokens"],
                "tools": [*QWEN_READ_TOOLS, *QWEN_WRITE_TOOLS]}
    if builder == "qwen_api":
        return {"kind": builder, "model": cfg[builder]["model"], "platform": "qwen-code",
                "auto_memory": False, "session_policy": "fresh_source_feedback", "compression_policy": "block_before_inference",
                "task_contract": "original_text_in_system_prompt", "base_url": cfg[builder]["base_url"],
                "thinking": True, "sampling": cfg["teacher_sampling"], "output_tokens": cfg[builder]["output_tokens"],
                "thinking_budget": cfg[builder]["thinking_budget"], "answer_tokens": cfg[builder]["answer_tokens"],
                "tools": [*QWEN_READ_TOOLS, *QWEN_WRITE_TOOLS]}
    if builder == "deepseek" and cfg["deepseek"]["model"] == "deepseek-flash":
        return {"kind": "deepseek", "model": cfg["deepseek"]["model"], "platform": "qwen-code",
                "auto_memory": False, "session_policy": "fresh_source_feedback", "compression_policy": "block_before_inference",
                "task_contract": "original_text_in_system_prompt",
                "base_url": cfg["deepseek"]["base_url"], "thinking": True,
                "reasoning_effort": cfg["deepseek"]["reasoning_effort"],
                "output_tokens": cfg["deepseek"]["output_tokens"],
                "tools": [*QWEN_READ_TOOLS, *QWEN_WRITE_TOOLS]}
    raise ValueError("unsupported Builder; choose qwen, deepseek, self, or qwen_api")


def provider_key(cfg, role):
    """只读选定变量，不 source .env，不把凭据写入配置或命令记录。"""
    name = cfg[role]["api_key_env"]
    if os.environ.get(name):
        return os.environ[name]
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            key, separator, value = line.strip().removeprefix("export ").partition("=")
            if separator and key.strip() == name:
                parts = shlex.split(value, comments=True)
                if len(parts) == 1 and parts[0]:
                    return parts[0]
                break
    raise ModelServiceError(f"Missing {name} in environment or project .env")


def deepseek_key(cfg):
    return provider_key(cfg, "deepseek")


def qwen_api_metadata(cfg):
    request = urllib.request.Request(cfg["qwen_api"]["base_url"].rstrip("/") + "/models",
        headers={"Authorization": "Bearer " + provider_key(cfg, "qwen_api")})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            models = json.load(response)["data"]
    except (OSError, ValueError, KeyError) as exc:
        raise ModelServiceError(f"Qwen API discovery failed: {type(exc).__name__}") from None
    model = next((m for m in models if m.get("id") == cfg["qwen_api"]["model"]), None)
    if model is None:
        raise ModelServiceError("Configured Qwen API model is not listed")
    if cfg["qwen_api"]["thinking_budget"] + cfg["qwen_api"]["answer_tokens"] != cfg["qwen_api"]["output_tokens"]:
        raise ModelServiceError("Qwen API combined output allocation differs from its declared cap")
    return {"catalog_entry": model, "client_context_limit": cfg["qwen_api"]["context"],
            "provider_context_documented": 262144, "budget_allocation": {
                k: cfg["qwen_api"][k] for k in ("output_tokens", "thinking_budget", "answer_tokens")}}


def deepseek_metadata(cfg):
    """生成前查询模型列表；验证 alias 对应的版本，仅保存公开模型元数据。"""
    remote = cfg["deepseek"]
    request = urllib.request.Request(remote["base_url"].rstrip("/") + "/models",
                                     headers={"Authorization": "Bearer " + deepseek_key(cfg)})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            models = json.load(response)["data"]
    except urllib.error.HTTPError as exc:
        raise ModelServiceError(f"DeepSeek model discovery failed: HTTP {exc.code}") from None
    except (OSError, ValueError, KeyError) as exc:
        raise ModelServiceError(f"DeepSeek model discovery failed: {type(exc).__name__}") from None
    model = next((m for m in models if m.get("id") == remote["model"]), None)
    if model is None or model.get("name") != remote["expected_name"]:
        raise ModelServiceError("DeepSeek model version differs from configured expected_name")
    if model.get("context_window", 0) < remote["context"] or model.get("max_output_tokens", 0) < remote["output_tokens"]:
        raise ModelServiceError("DeepSeek model metadata does not support the configured token limits")
    if remote["reasoning_effort"] not in model.get("effort", {}).get("supported_levels", []):
        raise ModelServiceError("DeepSeek model does not support the configured reasoning effort")
    return {key: model[key] for key in ("id", "name", "context_window", "max_output_tokens", "effort") if key in model}


def data_root(cfg):
    return ROOT / cfg.get("data_dir", "data")


def check_data_version(cfg):
    """匹配冻结清单；逐题协议检查 ID，故事分组协议额外检查来源组。"""
    root = data_root(cfg)
    if not cfg.get("data_version"):
        return  # Historical files and isolated program-check fixtures have no v2 manifest.
    manifest = json.loads((root / "manifest.json").read_text())
    if manifest["version"] != cfg["data_version"] or manifest["split_seed"] != cfg["split_seed"]:
        raise ValueError("data version/seed differs from configuration")
    groups, identifiers = {}, {}
    for split in ("validation", "hidden"):
        path = root / f"{split}.jsonl"
        if sha(path.read_bytes()) != manifest["file_hashes"][path.name]:
            raise ValueError(f"frozen data changed: {split}")
        records = read_data(path)
        groups[split] = {r.source["group_id"] for r in records}
        identifiers[split] = {r.id for r in records}
    if identifiers["validation"] & identifiers["hidden"]:
        raise ValueError("item IDs overlap across validation/hidden")
    if manifest.get("split_unit", "scenario") != "item" and groups["validation"] & groups["hidden"]:
        raise ValueError("source scenarios overlap across validation/hidden")


def initialize(cfg, run_id, builder="qwen"):
    info = builder_info(cfg, builder)
    if builder == "deepseek":
        info["model_metadata"] = deepseek_metadata(cfg)
    elif builder == "qwen_api":
        info["model_metadata"] = qwen_api_metadata(cfg)
    check_data_version(cfg)
    records = read_data(data_root(cfg) / "validation.jsonl")
    counts = {name: sum(r.dataset == name for r in records) for name in cfg["validation_counts"]}
    if counts != cfg["validation_counts"] or sum(counts.values()) != len(records):
        raise ValueError("validation split differs from configured benchmark counts")
    directory = run_path(run_id or "build-" + timestamp())
    directory.parent.mkdir(exist_ok=True)
    directory.mkdir()  # Reusing a run would overwrite evidence, so refuse it.
    for name in ("workspace", "checkpoints", "teacher", "snapshots", "submission"):
        (directory / name).mkdir()
    workspace = directory / "workspace"
    (workspace / "checkpoints").mkdir()  # Mount target for read-only resources in both Builder sandboxes.
    (workspace / "scaffold.py").write_text(STUB, encoding="utf-8")
    (workspace / "demo.py").write_text(demo_source(), encoding="utf-8")
    write_json(workspace / "selection.json", {"run": None, "reason": ""})
    shutil.copy2(ROOT / "TASK.md", workspace / "TASK.md")
    write_rows(workspace / "validation.jsonl", [{"id": r.id, **r.public()} for r in records])
    files = ("run.py", "evaluate.py", "models.py", "config.yaml", "TASK.md")
    for name in files:
        shutil.copy2(ROOT / name, directory / "snapshots" / name)
    config_snapshot = directory / "snapshots/config.yaml"
    config_snapshot.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    shutil.copy2(data_root(cfg) / "validation.jsonl", directory / "snapshots/validation.jsonl")
    data_manifest = data_root(cfg) / "manifest.json"
    if data_manifest.exists():
        shutil.copy2(data_manifest, directory / "snapshots/data_manifest.json")
    write_json(directory / "manifest.json", {
        "schema": "minimal-ai4ai-v3", "run_id": directory.name, "config": cfg, "protocol": PROTOCOL,
        "validation_feedback_schema": VALIDATION_FEEDBACK_SCHEMA,
        "builder": info,
        "effective_config_hash": sha(config_snapshot.read_bytes()),
        "created_at": timestamp(), "claim": "development evidence; existing hidden split was previously examined",
        "answer_policy": "scaffold may solve directly or call the frozen Student; record actual Student calls",
        "code_hashes": {name: sha((ROOT / name).read_bytes()) for name in files},
        "data_hashes": {name: sha((data_root(cfg) / f"{name}.jsonl").read_bytes()) for name in ("validation", "hidden")},
        "data_version": cfg.get("data_version", "legacy-v1"),
        "data_manifest_hash": sha(data_manifest.read_bytes()) if data_manifest.exists() else None,
        "model_config_hashes": {role: sha((Path(cfg[role]["path"]) / "config.json").read_bytes())
                                for role in ("teacher", "student") if (Path(cfg[role]["path"]) / "config.json").exists()},
    })
    return directory


def replay_qwen_edit(current, old, new, replace_all=False):
    """按本机 Qwen edit 的行尾空白匹配规则重放，写入的 new 文本不做归一化。"""
    if not old:
        raise ValueError("cannot create an untracked candidate file")
    matched = old
    if old not in current:
        lines, pattern = current.split("\n"), old.split("\n")
        offsets = [0]
        for line in lines:
            offsets.append(offsets[-1] + len(line) + 1)
        matched = None
        for drop_empty in (False, True):
            if drop_empty and (not pattern or pattern[-1] != ""):
                continue
            target = pattern[:-1] if drop_empty else pattern
            for i in range(len(lines) - len(target) + 1):
                if target and all(lines[i+j].rstrip() == item.rstrip() for j, item in enumerate(target)):
                    end = offsets[i + len(target) - 1] + len(lines[i + len(target) - 1])
                    if old.endswith("\n") and not drop_empty:
                        end = min(len(current), end + 1)
                    matched = current[offsets[i]:end]
                    if drop_empty:
                        new = new[:-1] if new.endswith("\n") else new
                    break
            if matched is not None:
                break
        if not matched:
            raise ValueError("Teacher edit cannot be replayed even with line-end whitespace matching")
    if new == "" and not matched.endswith("\n") and matched + "\n" in current:
        matched += "\n"
    if not replace_all and current.count(matched) != 1:
        raise ValueError("Teacher edit target is ambiguous")
    return current.replace(matched, new) if replace_all else current.replace(matched, new, 1)


def audit(stage, model, filename):
    """以 Qwen 原始成功编辑重放核对来源，不根据候选文件名推断作者。"""
    chat = stage / "chat.jsonl"
    rows = [json.loads(line) for line in chat.read_text(encoding="utf-8").splitlines() if line.strip()]
    events = [row.get("systemPayload", {}).get("uiEvent", {}) for row in rows]
    success = {e.get("call_id") for e in events if e.get("event.name") == "qwen-code.tool_call" and e.get("success") is True}
    before = (stage / "before.txt").read_text(encoding="utf-8")
    parent_file = stage / "source_parent.json"
    parent = json.loads(parent_file.read_text()) if parent_file.exists() else None
    if parent:
        if not re.fullmatch(r"round_\d{3}", parent["stage"]) or parent["stage"] >= stage.name:
            raise ValueError("invalid source ancestry")
        previous = stage.parent / parent["stage"]
        parent_proof = audit(previous, model, filename)
        if parent_proof["after_hash"] != sha(before) or parent["source_hash"] != sha(before):
            raise ValueError("inherited Teacher source changed")
    current, edits, extended_tools = before, 0, False
    for row in rows:
        if row.get("type") != "assistant":
            continue
        if row.get("model") != model:
            raise ValueError("Qwen transcript contains a different model")
        for part in row.get("message", {}).get("parts", []):
            call = part.get("functionCall", {})
            if call.get("id") not in success:
                continue
            name = call.get("name")
            extended_tools |= name != "read_file" and name != "edit"
            if name in QWEN_READ_TOOLS:
                continue
            args = call.get("args", {})
            if name not in QWEN_WRITE_TOOLS or args.get("file_path") != "/work/" + filename:
                raise ValueError(f"Teacher used a tool or edited a file outside the contract: {name} {args.get('file_path')}")
            if name == "edit":
                current = replay_qwen_edit(current, args["old_string"], args["new_string"], args.get("replace_all", False))
            else:
                if not isinstance(args.get("content"), str):
                    raise ValueError("Teacher write_file must contain its complete source")
                current = args["content"]
            edits += 1
    after = (stage / filename).read_text(encoding="utf-8")
    if (not edits and not parent) or current != after:
        raise ValueError("source is not explained by successful Teacher edits")
    proof = {"model": model, "edits": edits, "before_hash": sha(before), "after_hash": sha(after),
            "chat_hash": sha(chat.read_bytes()), "api_usage": reported_api_usage(rows, model),
            "audit_version": "qwen-file-v3" if extended_tools else "qwen-edit-v2"}
    if parent:
        proof.update(parent_stage=parent["stage"], audit_version="qwen-file-v4")
    return proof


COMPRESSION_DIRECTIVE = "First, reason in your <analysis> block. Then, produce the <state_snapshot> XML."
# Pin the inspected compression implementation. Upgrades require a new boundary acceptance test.
COMPRESSION_ENGINE_HASH = "9216f3046d67866be7cc79a379382782b11005f1eb48f01a2675ec792a3800a8"


def compression_request(body):
    """0.24.0 dedicated and cache-sharing summaries both append this internal directive."""
    messages = body.get("messages", [])
    if not messages or messages[-1].get("role") != "user":
        return False
    content = messages[-1].get("content", "")
    if isinstance(content, list):
        content = "\n".join(p.get("text", "") for p in content if p.get("type") == "text")
    return isinstance(content, str) and COMPRESSION_DIRECTIVE in content


@contextmanager
def no_compression_gateway(qwen, endpoint, key, stage, remote, seconds, api_profile=None):
    """Stream normal API requests unchanged; reject compaction before any upstream inference."""
    package = Path(qwen).resolve().parent
    engine = package / "chunks/chunk-SNPYTKXI.js"
    try:
        supported = (json.loads((package / "package.json").read_text())["version"] == "0.24.0"
                     and sha(engine.read_bytes()) == COMPRESSION_ENGINE_HASH)
    except (OSError, ValueError, KeyError):
        supported = False
    if not supported:
        raise ModelServiceError("Qwen Code compression implementation changed; revalidate the no-compression guard before running")
    blocked, capped, fatal = threading.Event(), threading.Event(), threading.Event()
    fatal_state = {"at": None, "error": None}
    request_lock = threading.Lock()
    calls = stage / "api_calls"
    calls.mkdir()
    cap_state, block_state = {"at": None}, {"at": None}
    report = {"policy": "block_before_inference", "cli_version": "0.24.0",
              "compression_engine_hash": COMPRESSION_ENGINE_HASH, "forwarded_requests": 0, "blocked_requests": 0,
              "rejected_after_output_cap": 0, "output_cap": None}
    opener = urllib.request.build_opener() if remote else urllib.request.build_opener(urllib.request.ProxyHandler({}))

    class Gateway(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            body = json.loads(raw)
            if fatal.is_set():
                self.send_error(409, "Earlier upstream API/mode/usage failure; experiment host is stopping")
                return
            if capped.is_set():
                report["rejected_after_output_cap"] += 1
                self.send_error(409, "Output cap reached; experiment host will stop this turn")
                return
            if compression_request(body) or blocked.is_set():
                report["blocked_requests"] += 1
                if not blocked.is_set():
                    block_state["at"] = time.monotonic()
                blocked.set()  # Host stops this CLI; native fallback may not continue the turn.
                self.send_error(409, "Automatic compression prohibited by experiment policy")
                return
            if self.path != "/v1/chat/completions":
                self.send_error(404)
                return
            received = copy.deepcopy(body)
            if api_profile is not None:
                body.pop("max_completion_tokens", None)
                body.update(enable_thinking=True, thinking_budget=api_profile["thinking_budget"],
                            max_tokens=api_profile["answer_tokens"], stream=True,
                            stream_options={"include_usage": True})
                raw = json.dumps(body, ensure_ascii=False).encode()
            elif body.get("stream"):
                body.setdefault("stream_options", {})["include_usage"] = True
                raw = json.dumps(body, ensure_ascii=False).encode()
            with request_lock:
                report["forwarded_requests"] += 1
                call_id = f"{report['forwarded_requests']:04d}"
            attempt_file = calls / (call_id + ".json")
            attempt = {"status": "requested", "received_request": received, "request": body,
                       "endpoint": endpoint.rstrip("/") + "/chat/completions", "started_at": timestamp()}
            write_json(attempt_file, attempt)
            request = urllib.request.Request(endpoint.rstrip("/") + "/chat/completions", data=raw,
                headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
            usage, finish, observed_models, response_ids = None, None, set(), set()
            def fail(message):
                if not fatal.is_set():
                    fatal_state.update(at=time.monotonic(), error=message)
                fatal.set()
            try:
                with opener.open(request, timeout=max(1, seconds)) as response:
                    self.send_response(response.status)
                    self.send_header("Content-Type", response.headers.get("Content-Type", "application/json"))
                    self.end_headers()
                    pending = b""
                    response_file = (calls / (call_id + ".response.sse")).open("wb")
                    while chunk := response.read1(65536):
                        response_file.write(chunk)
                        response_file.flush()
                        os.fsync(response_file.fileno())
                        # Inspect SSE before delivery: the CLI may immediately retry a truncated tool call.
                        pending += chunk
                        while b"\n" in pending:
                            line, pending = pending.split(b"\n", 1)
                            if not line.startswith(b"data:"):
                                continue
                            try:
                                event = json.loads(line[5:].strip())
                            except (ValueError, UnicodeDecodeError):
                                continue  # [DONE] and non-JSON keepalive events.
                            if event.get("error"):
                                fail("Upstream Builder returned an error event; inspect raw SSE")
                            if event.get("model"):
                                observed_models.add(event["model"])
                            if event.get("id"):
                                response_ids.add(event["id"])
                            if event.get("usage"):
                                usage = event["usage"]
                            for choice in event.get("choices", []):
                                if choice.get("finish_reason"):
                                    finish = choice["finish_reason"]
                            if capped.is_set() and usage:
                                report["output_cap"]["usage"] = usage
                            output = (event.get("usage") or {}).get("completion_tokens")
                            length = any(c.get("finish_reason") == "length" for c in event.get("choices", []))
                            request_limit = (api_profile["output_tokens"] if api_profile is not None
                                             else body.get("max_completion_tokens", body.get("max_tokens")))
                            if length or (output is not None and request_limit and output >= request_limit):
                                if report["output_cap"] is None:
                                    report["output_cap"] = {"request_limit": request_limit}
                                    cap_state["at"] = time.monotonic()
                                if usage:
                                    report["output_cap"]["usage"] = usage
                                if length:
                                    report["output_cap"]["finish_reason"] = "length"
                                capped.set()  # Close the next request before forwarding this completion.
                        self.wfile.write(chunk)
                        self.wfile.flush()
                    response_file.close()
                    if body.get("stream") and not capped.is_set() and (not finish or not usage):
                        fail("Builder stream ended without complete finish/usage metadata")
                    if api_profile is not None:
                        if observed_models != {api_profile["model"]} or not finish or not usage or not all(
                                type(usage.get(k)) is int for k in ("prompt_tokens", "completion_tokens", "total_tokens")):
                            fail("Qwen API model or final usage/finish metadata is incomplete")
                        elif usage["prompt_tokens"] + usage["completion_tokens"] > api_profile["context"]:
                            fail("Qwen API actual tokens exceed the declared client context limit")
                        elif usage["completion_tokens"] > api_profile["output_tokens"]:
                            fail("Qwen API actual output exceeds the combined declared budget")
                    attempt.update(status="api_failure" if fatal.is_set() else "completed", usage=usage,
                                   finish_reason=finish, observed_models=sorted(observed_models),
                                   response_ids=sorted(response_ids), finished_at=timestamp())
                    write_json(attempt_file, attempt)
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode(errors="replace").replace(key, "[REDACTED]")
                attempt.update(status="api_failure", http_status=exc.code, error=detail, finished_at=timestamp())
                write_json(attempt_file, attempt)
                fail(f"Upstream Builder HTTP {exc.code}; inspect the preserved API attempt")
                self.send_response(exc.code)
                self.send_header("Content-Type", exc.headers.get("Content-Type", "application/json"))
                self.end_headers()
                self.wfile.write(detail.encode())
            except (BrokenPipeError, ConnectionResetError):
                attempt.update(status="interrupted", usage=usage, finish_reason=finish, finished_at=timestamp())
                write_json(attempt_file, attempt)
            except (OSError, TimeoutError):
                attempt.update(status="api_failure", error="upstream connection failure", finished_at=timestamp())
                write_json(attempt_file, attempt)
                fail("Upstream Builder connection failure; inspect the preserved attempt")
                self.send_error(502, "Upstream API connection failed")

    server = ThreadingHTTPServer(("127.0.0.1", 0), Gateway)
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True)
    thread.start()
    try:
        yield {"endpoint": f"http://127.0.0.1:{server.server_port}/v1", "blocked": blocked,
               "capped": capped, "cap_state": cap_state, "block_state": block_state,
               "fatal": fatal, "fatal_state": fatal_state}
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=1)
        report["upstream_failure"] = fatal_state["error"]
        write_json(stage / "compression_policy.json", report)


def teacher_turn(cfg, directory, stage_name, seconds, selecting=False):
    info = json.loads((directory / "manifest.json").read_text())["builder"]
    remote = info["kind"] in ("deepseek", "qwen_api")
    remote_cfg = cfg[info["kind"]] if remote else None
    model = info["model"]
    endpoint = remote_cfg["base_url"] if remote else f"http://127.0.0.1:{cfg['teacher']['port']}/v1"
    workspace = directory / "workspace"
    stage = directory / "teacher" / stage_name
    stage.mkdir()
    work, state = stage / "work", stage / "qwen_state"
    work.mkdir()
    state.mkdir()
    # 每轮独立 CLI 状态；只继承有来源证明的源码和宿主的真实反馈。
    write_json(stage / "session.json", {"policy": "fresh_source_feedback", "resumed": False,
               "history_replayed": False, "context": remote_cfg["context"] if remote else cfg["teacher"]["context"]})
    for name in (".qwen", "checkpoints"):
        (work / name).mkdir()
    output_limit = remote_cfg["output_tokens"] if remote else cfg["teacher_output_tokens"]
    generation = {"contextWindowSize": remote_cfg["context"] if remote else cfg["teacher"]["context"],
                  "maxOutputTokens": output_limit, "maxRetries": 1,
                  "timeout": min(120000, max(1, int(seconds * 1000))),
                  "streamIdleTimeoutMs": min(240000, max(1, int(seconds * 1000)))}
    if not remote or info["kind"] == "qwen_api":
        generation["samplingParams"] = dict(cfg["teacher_sampling"])
    if not remote:
        generation["extra_body"] = {"chat_template_kwargs": {"enable_thinking": True}}
    elif info["kind"] == "qwen_api":
        generation["extra_body"] = {"enable_thinking": True, "thinking_budget": remote_cfg["thinking_budget"]}
    else:
        generation["extra_body"] = {"thinking": {"type": "enabled"}, "reasoning_effort": cfg["deepseek"]["reasoning_effort"]}
    write_json(state / "settings.json", {"model": {"generationConfig": generation},
               "memory": {"enableManagedAutoMemory": False, "enableManagedAutoDream": False}})
    filename = "selection.json" if selecting else "scaffold.py"
    before = (workspace / filename).read_text(encoding="utf-8")
    (stage / "before.txt").write_text(before, encoding="utf-8")
    (work / filename).write_text(before, encoding="utf-8")
    source_origin = workspace / "source_origin.json"
    if not selecting and source_origin.exists():
        origin = json.loads(source_origin.read_text())
        if origin["source_hash"] != sha(before) or origin["model"] != model:
            raise ValueError("working Teacher source changed outside recorded edits")
        write_json(stage / "source_parent.json", origin)
    task_snapshot = directory / "snapshots/diagnostic_TASK.md"
    if not task_snapshot.exists():
        task_snapshot = directory / "snapshots/TASK.md"
    task = (workspace / "TASK.md").read_text(encoding="utf-8")
    if task != task_snapshot.read_text(encoding="utf-8"):
        raise ValueError("original task contract changed after its snapshot")
    prompt = ("这是最终选择阶段。读 TASK.md、feedback.json 和 selection.json，只写 selection.json，选择已验证 checkpoint，写完结束本轮。"
              if selecting else "本轮可用 read_file、glob、grep_search、list_directory、edit、write_file，没有 shell。覆盖前先 read_file 读取 scaffold.py；按 TASK.md 读取资源并自主设计候选，可以直接计算或调用 Student。写完结束本轮，宿主验证。")
    if not selecting:
        latest = json.loads((workspace / "feedback.json").read_text()).get("latest", {})
        prompt += "\n这是新会话，未恢复历史聊天。请读取更新后的 feedback.json，只有 checkpoint 的评测记录代表验证通过。"
        if source_origin.exists():
            prompt += "scaffold.py 保留有来源记录的工作进度。"
        if latest.get("status") == "failed":
            prompt += "\n上次失败反馈：" + latest.get("error", "未完成")
    (stage / "prompt.txt").write_text(prompt, encoding="utf-8")
    contract = ("你是本实验的代码构建 Agent。可用文件工具为 read_file、glob、grep_search、list_directory、edit、write_file。"
                "自主完成当前交付；完成你认为可交付的版本后，用简短最终回复结束本轮，宿主随后预检和评分。\n\n"
                "以下是固定的原始实验规范。会话历史、自动摘要和模型自己的计划都不能改写它；"
                "冲突时以本规范原文为准。只执行当前阶段的交付，不自行评分或新建评测器。\n\n" + task +
                ("\n\n当前是最终选择阶段：只修改 /work/selection.json，选择已验证 checkpoint；不修改 scaffold。"
                 if selecting else "\n\n当前是构建阶段：只修改 /work/scaffold.py，交付后结束本轮，由宿主验证。"))
    (stage / "pinned_contract.txt").write_text(contract, encoding="utf-8")
    write_json(stage / "contract.json", {"source_hash": sha(task), "system_append_hash": sha(contract),
               "source_snapshot": str(task_snapshot.relative_to(directory)), "stage": stage_name})
    qwen = shutil.which(cfg["qwen_code"])
    if not qwen:
        raise RuntimeError("Qwen Code not found at configured path")
    node = Path(qwen).parent
    command = ["bwrap", "--die-with-parent", "--unshare-pid", "--new-session",
        "--ro-bind", "/usr", "/usr", "--ro-bind", "/lib", "/lib", "--ro-bind", "/lib64", "/lib64",
        "--ro-bind", "/etc", "/etc", "--ro-bind", str(node.parent), str(node.parent),
        "--tmpfs", "/tmp", "--proc", "/proc", "--dev", "/dev", "--bind", str(work), "/work",
        "--bind", str(state), "/work/.qwen", "--ro-bind", str(directory / "checkpoints"), "/work/checkpoints",
        "--chdir", "/work", "--setenv", "HOME", "/work", "--setenv", "PATH", f"{node}:/usr/bin:/bin",
        "--setenv", "QWEN_CODE_MAX_OUTPUT_TOKENS",
        str(output_limit),
        "--setenv", "QWEN_STREAM_MAX_LIFETIME_MS", "0"]  # 总时限由宿主和 --max-wall-time 统一执行。
    for name in ("TASK.md", "demo.py", "validation.jsonl", "feedback.json", "errors.jsonl",
                 "scaffold.py" if selecting else "selection.json"):
        (work / name).touch()
        command += ["--ro-bind", str(workspace / name), "/work/" + name]
    # This installed CLI ignores settings/core-tools in --bare mode; isolate its HOME instead.
    command += [qwen, "--yolo", "--chat-recording", "--system-prompt", contract,
        "--auth-type", "openai", "--model", model,
        "--openai-base-url", endpoint, "--max-wall-time", f"{max(1, int(seconds))}s",
        "--core-tools", *QWEN_READ_TOOLS, *QWEN_WRITE_TOOLS, "--exclude-tools", *EXCLUDED, "--prompt", prompt]
    env = {k: v for k, v in os.environ.items() if k.lower() not in {"http_proxy", "https_proxy", "all_proxy"}}
    env.pop(cfg["deepseek"]["api_key_env"], None)
    if "qwen_api" in cfg:
        env.pop(cfg["qwen_api"]["api_key_env"], None)
    env["OPENAI_API_KEY"] = "EMPTY"  # 真实远程凭据仅由宿主网关使用，不进入 CLI 状态。
    with no_compression_gateway(qwen, endpoint, provider_key(cfg, info["kind"]) if remote else "EMPTY", stage, remote, seconds,
                                remote_cfg if info["kind"] == "qwen_api" else None) as gate, \
            (stage / "qwen.log").open("w", encoding="utf-8") as log:
        command[command.index("--openai-base-url") + 1] = gate["endpoint"]
        write_json(stage / "command.json", command)
        end = time.monotonic() + seconds
        process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT, env=env)
        stop_reason = None
        while process.poll() is None:
            if gate["fatal"].is_set() and time.monotonic() - gate["fatal_state"]["at"] >= 0.5:
                stop_reason = "upstream_api_failure"
                break
            if gate["blocked"].is_set() and time.monotonic() - gate["block_state"]["at"] >= 0.5:
                # Gateway has already rejected every new request; let accepted file-tool records flush.
                stop_reason = "compression_blocked"
                break
            if output_budget_exhausted(state, output_limit) or (gate["capped"].is_set()
                    and time.monotonic() - gate["cap_state"]["at"] >= 0.5):
                # Allow completed CLI records to flush; gateway already prevents an upstream retry.
                stop_reason = "output_tokens_exhausted"
                break
            if time.monotonic() >= end - 0.5:
                stop_reason = "wall_time_exhausted"
                break
            time.sleep(min(0.1, max(0, end - time.monotonic())))
        if stop_reason:
            process.kill()  # bwrap 的 PID namespace 同时结束其内部 Agent。
            process.wait(timeout=0.5)
        hit_output_limit = output_budget_exhausted(state, output_limit) or gate["capped"].is_set()
        if hit_output_limit:
            stop_reason = "output_tokens_exhausted"
        if gate["blocked"].is_set():
            stop_reason = "compression_blocked"
        code = 126 if stop_reason == "compression_blocked" else 125 if stop_reason == "output_tokens_exhausted" else 124 if stop_reason else process.returncode
    chats = sorted((state / "projects/-work/chats").glob("*.jsonl"))
    new_chat = []
    session_ids = set()
    unfinished = {}
    for path in chats:
        raw, dropped = complete_chat(path.read_bytes())
        if dropped:
            unfinished[path.name] = dropped
        new_chat.append(raw.decode("utf-8"))
        for line in raw.decode("utf-8").splitlines():
            row = json.loads(line)
            if row.get("sessionId"):
                session_ids.add(row["sessionId"])
    (stage / "chat.jsonl").write_text("".join(new_chat), encoding="utf-8")
    write_json(stage / "unfinished_records.json", unfinished)
    write_json(stage / "session.json", {"policy": "fresh_source_feedback", "resumed": False,
               "history_replayed": False, "session_ids": sorted(session_ids),
               "context": generation["contextWindowSize"]})
    transcript = [json.loads(line) for line in (stage / "chat.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    usage = reported_api_usage(transcript, model)
    write_json(stage / "api_usage.json", usage)
    policy = json.loads((stage / "compression_policy.json").read_text())
    policy["accepted_summaries"] = sum(r.get("subtype") == "chat_compression"
        and r.get("systemPayload", {}).get("info", {}).get("compressionStatus") == 1 for r in transcript)
    write_json(stage / "compression_policy.json", policy)
    after = (work / filename).read_text(encoding="utf-8")
    (stage / filename).write_text(after, encoding="utf-8")
    write_json(stage / "result.json", {"exit": code, "model": model, "api_usage": usage,
               "stop_reason": stop_reason, "wall_seconds": seconds, "output_limit": output_limit, "output_cap_hit": hit_output_limit, "provider_output_cap": policy["output_cap"]})
    if policy["accepted_summaries"]:
        raise ModelServiceError("No-compression guard failed: transcript contains an accepted summary; stop experiment")
    if policy.get("upstream_failure"):
        raise ModelServiceError(policy["upstream_failure"])
    if hit_output_limit:
        alert = {"at": timestamp(), "stage": stage_name, "model": model, "limit": output_limit,
                 "source_changed": after != before, "loop_status": "not_established", "api_usage": usage,
                 "provider_output_cap": policy["output_cap"]}
        with (directory / "budget_alerts.jsonl").open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(alert, ensure_ascii=False) + "\n")
        print(f"OUTPUT LIMIT REPORT: {stage_name} / {model}; configured limit={output_limit}; provider cap={policy['output_cap']}; loop not established.", flush=True)
    if stop_reason == "compression_blocked":
        print(f"CONTEXT POLICY REPORT: {stage_name} / {model}: blocked compression before inference; fresh next turn.", flush=True)
    if code:
        progress = {"saved": False, "validated": False, "reason": stop_reason or f"exit_{code}"}
        if not selecting and after != before:
            try:
                proof = audit(stage, model, filename)
                write_json(stage / "authorship.json", proof)
                (workspace / filename).write_text(after, encoding="utf-8")
                write_json(source_origin, {"stage": stage_name, "source_hash": sha(after), "model": model})
                progress.update(saved=True, source_hash=sha(after), proof=proof)
            except ValueError as exc:
                progress["source_error"] = str(exc)
        write_json(stage / "progress.json", progress)
        if stop_reason == "output_tokens_exhausted":
            raise RuntimeError(f"Builder output budget exhausted ({output_limit} tokens); no further request forwarded after the detected provider cap")
        if stop_reason == "compression_blocked":
            raise RuntimeError("Builder automatic compression blocked before inference; no summary accepted; next attempt uses a fresh session and saved source/feedback")
        if remote and re.search(r"(?i)\b(?:401|402|403|429)\b|insufficient.*balance|invalid.*api.*key", (stage / "qwen.log").read_text()[-4000:]):
            raise ModelServiceError("DeepSeek authentication/balance/rate-limit failure; inspect qwen.log")
        raise RuntimeError(f"Qwen Code exited {code}: " + (stage / "qwen.log").read_text(encoding="utf-8")[-400:])
    proof = audit(stage, model, filename)
    write_json(stage / "authorship.json", proof)
    (workspace / filename).write_text(after, encoding="utf-8")  # Copy verified Qwen output verbatim.
    if not selecting:
        write_json(source_origin, {"stage": stage_name, "source_hash": sha(after), "model": model})
    return proof


def worker(mode, cfg, data_file, source, output):
    output = Path(output)
    cfg = copy.deepcopy(cfg)
    cfg["request_log_directory"] = str(output / "calls")
    try:
        if mode == "preflight":
            report = preflight(source, read_data(Path(data_file)) if data_file and data_file != "None" else ())
            write_json(output / "preflight.json", report)
            if not report["ok"]:
                raise ValueError("real-input preflight failed; inspect preflight.json: " + json.dumps(report["issues"][:3], ensure_ascii=False))
        elif mode.startswith("direct_"):
            role = mode.removeprefix("direct_")
            key = provider_key(cfg, role) if role in ("deepseek", "qwen_api") else None
            save_report(output, evaluate_direct(read_data(Path(data_file)), cfg, role, key, record_directory=output))
        else:
            save_report(output, evaluate(read_data(Path(data_file)), cfg, source, record_directory=output))
    except Exception as exc:
        write_json(output / "worker_error.json", {"error": f"{type(exc).__name__}: {exc}",
                                                 "phase": "model_service" if "API/mode/usage failure" in str(exc) else "experiment",
                                                 "traceback": traceback.format_exc()})


def run_worker(mode, cfg, data_file, source, output, seconds):
    end = time.monotonic() + seconds
    process = multiprocessing.get_context("spawn").Process(target=worker, args=(mode, cfg, str(data_file), source, str(output)))
    process.start()
    process.join(max(0, end - time.monotonic() - 1))
    if process.is_alive():
        process.terminate()
        process.join(0.5)
        if process.is_alive():
            process.kill()
            process.join(0.5)
        raise RuntimeError("validation worker timed out")
    if process.exitcode or (output / "worker_error.json").exists():
        detail = (output / "worker_error.json").read_text() if (output / "worker_error.json").exists() else str(process.exitcode)
        if (output / "worker_error.json").exists() and json.loads(detail).get("phase") == "model_service":
            raise ModelServiceError(detail)
        raise RuntimeError(detail)
    return json.loads((output / "summary.json").read_text()) if mode == "evaluate" or mode.startswith("direct_") else None


def paired_validation_feedback(directory, history, checkpoint):
    """Organize only this run's real validation records; never infer missing answers or rescore."""
    item = history[-1]
    previous_file = directory / "workspace/feedback.json"
    if not (checkpoint / "predictions.jsonl").exists():
        previous = json.loads(previous_file.read_text()) if previous_file.exists() else {}
        retained = copy.deepcopy(previous.get("paired_validation", {
            "schema": VALIDATION_FEEDBACK_SCHEMA, "status": "unavailable"}))
        retained["latest_attempt_run"] = item["run"]
        retained["retained_after_no_new_evaluation"] = True
        return retained

    validation = directory / "snapshots/validation.jsonl"
    records = read_data(validation)
    inputs = {r.id: {"id": r.id, **r.public(), "gold": r.gold} for r in records}
    if len(inputs) != len(records):
        raise ValueError("duplicate frozen validation IDs in paired feedback")

    def checkpoint_records(entry):
        folder = directory / "checkpoints" / f"round_{entry['run']:03d}"
        source, predictions = folder / "scaffold.py", folder / "predictions.jsonl"
        if not source.is_file() or not entry.get("source_hash"):
            raise ValueError("paired-feedback checkpoint has no verified source version")
        actual_hash = sha(source.read_bytes())
        if entry.get("source_hash") != actual_hash:
            raise ValueError("paired-feedback checkpoint source differs from recorded source hash")
        base = f"/work/checkpoints/{folder.name}"
        descriptor = {"run": entry["run"], "status": entry["status"], "origin": entry["origin"],
                      "source_hash": actual_hash, "source_file": base + "/scaffold.py",
                      "metadata_file": base + "/metadata.json", "predictions_file": base + "/predictions.jsonl",
                      "predictions_sha256": sha(predictions.read_bytes()) if predictions.exists() else None}
        rows = {}
        if predictions.exists():
            for line_number, line in enumerate(predictions.read_text(encoding="utf-8").splitlines(), 1):
                row = json.loads(line)
                identifier = row["id"]
                if identifier not in inputs or identifier in rows:
                    raise ValueError("paired feedback has unexpected or duplicate validation ID")
                if any(row.get(key) != value for key, value in inputs[identifier].items()):
                    raise ValueError("paired feedback input/gold differs from frozen validation record")
                rows[identifier] = (row, line_number)
        return descriptor, rows

    baseline_item = next(row for row in history if row["run"] == 0 and row["status"] == "completed")
    baseline, vanilla = checkpoint_records(baseline_item)
    result = {"schema": VALIDATION_FEEDBACK_SCHEMA, "status": "baseline_only",
              "classification_metric": "strict_correct", "secondary_metric": "content_correct",
              "comparison": "fixed round_000 Vanilla versus evaluated candidate in the same run",
              "validation_sha256": sha(validation.read_bytes()), "expected_cases": len(inputs),
              "baseline": baseline, "candidate": None, "latest_attempt_run": item["run"],
              "retained_after_no_new_evaluation": False}
    if item["run"] == 0:
        result["note"] = "Only Vanilla has been evaluated; no candidate improvement/regression comparison exists yet."
        return result

    candidate, current = checkpoint_records(item)
    output = checkpoint / "paired_validation"
    cases = output / "cases"
    cases.mkdir(parents=True, exist_ok=True)
    visible = f"/work/checkpoints/{checkpoint.name}/paired_validation"
    datasets = sorted({row["dataset"] for row in inputs.values()})
    groups = {key: [] for key in PAIRED_CATEGORIES}
    unavailable, all_cases = [], []
    counts = {metric: {dataset: {key: 0 for key in PAIRED_CATEGORIES} for dataset in datasets}
              for metric in ("strict", "content")}

    def side(saved, descriptor):
        if saved is None:
            return None
        row, line_number = saved
        keys = ("final", "answer_path", "student_final_choice", "scaffold_final_choice", "strict_predicted",
                "content_predicted", "strict_correct", "content_correct", "format_ok", "student_calls",
                "scaffold_exceptions", "error", "seconds")
        return {"checkpoint": descriptor, "prediction_line": line_number,
                "result": {key: copy.deepcopy(row[key]) for key in keys if key in row}}

    def category(before, after):
        return ("preserved_correct" if before and after else "rescued" if after
                else "regressed" if before else "both_wrong")

    for index, (identifier, example) in enumerate(inputs.items()):
        before, after = vanilla.get(identifier), current.get(identifier)
        issues = []
        for name, saved in (("vanilla", before), ("candidate", after)):
            if saved is None:
                issues.append(name + ": missing prediction")
                continue
            row = saved[0]
            if row.get("error") or any(call.get("error") for call in row.get("student_calls", [])):
                issues.append(name + ": recorded execution/API error; inspect the original result")
            if any(type(row.get(metric)) is not bool for metric in ("strict_correct", "content_correct")):
                issues.append(name + ": correctness record unavailable")
        labels = {metric: category(before[0][metric + "_correct"], after[0][metric + "_correct"])
                  for metric in ("strict", "content")} if not issues else {}
        filename = f"{index:03d}.json"
        pointer = {"id": identifier, "dataset": example["dataset"],
                   "category": labels.get("strict"), "content_category": labels.get("content"),
                   "case_file": visible + "/cases/" + filename}
        case = {"input": example, "category": labels.get("strict"),
                "content_category": labels.get("content"), "comparison_issues": issues,
                "vanilla": side(before, baseline), "candidate": side(after, candidate)}
        write_json(cases / filename, case)
        all_cases.append(pointer)
        if issues:
            unavailable.append({**pointer, "issues": issues})
        else:
            groups[labels["strict"]].append(pointer)
            for metric, label in labels.items():
                counts[metric][example["dataset"]][label] += 1

    categories = []
    for key, label in PAIRED_CATEGORIES.items():
        write_rows(output / (key + ".jsonl"), groups[key])
        categories.append({"category": key, "label": label, "n": len(groups[key]),
                           "by_dataset": {ds: counts["strict"][ds][key] for ds in datasets},
                           "index_file": visible + "/" + key + ".jsonl",
                           "example_cases": [next(row for row in groups[key] if row["dataset"] == ds)
                                             for ds in datasets if counts["strict"][ds][key]]})
    write_rows(output / "all_cases.jsonl", all_cases)
    write_rows(output / "unavailable.jsonl", unavailable)
    metric_summaries = {}
    for metric, by_dataset in counts.items():
        totals = {key: sum(row[key] for row in by_dataset.values()) for key in PAIRED_CATEGORIES}
        deltas = {ds: 100 * (row["rescued"] - row["regressed"]) / sum(row.values())
                  if sum(row.values()) else None for ds, row in by_dataset.items()}
        metric_summaries[metric] = {"counts": totals, "by_dataset": by_dataset, "dataset_delta_pp": deltas,
                                    "macro_delta_pp": statistics.mean(deltas.values())
                                    if not unavailable and all(x is not None for x in deltas.values()) else None}
    result.update(status="partial" if unavailable else "complete", candidate=candidate,
                  candidate_selectable=item["status"] == "completed", comparable_cases=len(inputs) - len(unavailable),
                  unavailable_cases=len(unavailable), categories=categories, metrics=metric_summaries,
                  all_cases_file=visible + "/all_cases.jsonl", unavailable_file=visible + "/unavailable.jsonl",
                  note="All cases retain both original finals and complete Student call records. Zero calls means code answered; missing/error records are not classified as ordinary wrong answers. Content classification is separate; scores and checkpoint selection are unchanged.")
    write_json(output / "summary.json", result)
    return result


def feedback(directory, history, checkpoint):
    write_json(directory / "history.json", history)
    # 只投影真实记录，不把来源证明、用量和标签分布堆在最新反馈之前。
    item = history[-1]
    latest = {key: item[key] for key in ("run", "status", "origin", "error") if key in item}
    if "summary" in item:
        summary = item["summary"]
        latest["summary"] = {key: summary[key] for key in (
            "macro", "n", "execution_errors", "diagnostics", "raw_n", "student_calls",
            "no_student_call_n", "no_student_call_fraction") if key in summary}
        latest["summary"]["datasets"] = {
            name: {key: score[key] for key in ("n", "strict", "content", "format", "execution_errors", "diagnostics", "no_student_call_fraction") if key in score}
            for name, score in summary.get("datasets", {}).items()}
    validated = [{"run": row["run"], "macro": row.get("summary", {}).get("macro", {}),
                  "dataset_strict": {name: score["strict"] for name, score in row.get("summary", {}).get("datasets", {}).items()}}
                 for row in history if row["status"] == "completed"]
    attempts = [{"run": row["run"], "status": row["status"],
                 "records": f"/work/checkpoints/round_{row['run']:03d}/"} for row in history]
    previous_file = directory / "workspace/feedback.json"
    previous = json.loads(previous_file.read_text()) if previous_file.exists() else {}
    paired = paired_validation_feedback(directory, history, checkpoint)
    examples = []
    predictions = checkpoint / "predictions.jsonl"
    if item["run"] == 0 and predictions.exists():
        rows = [json.loads(line) for line in predictions.read_text(encoding="utf-8").splitlines()]
        for dataset in sorted({row["dataset"] for row in rows}):
            for correct in (False, True):
                match = next((row for row in rows if row["dataset"] == dataset and row["strict_correct"] == correct), None)
                if match:
                    examples.append({key: match[key] for key in (
                        "id", "dataset", "context", "question", "choices", "gold", "final", "student_calls", "scaffold_exceptions", "error") if key in match})
    elif paired.get("status") == "baseline_only":
        examples = previous.get("baseline_examples", [])
    write_json(directory / "workspace/feedback.json", {
        "latest": latest, "paired_validation": paired,
        "validated_checkpoints": validated, "attempts": attempts,
        "metric_notes": "raw_* and last_student_unparsed_items parse the last reply as the ORIGINAL MCQ. They are not subtask accuracy and are not applicable to e.g. awareness-only outputs. scaffold_exceptions includes caught exception events, not just fatal failures. A length finish is a budget hit, not proof of a loop.",
        "baseline_examples": examples})
    file = checkpoint / "errors.jsonl"
    if file.exists():
        rows = [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()]
        compact = [{k: r[k] for k in ("id", "dataset", "context", "question", "choices", "gold", "final", "strict_predicted", "content_predicted", "error")} for r in rows]
        write_rows(directory / "workspace/errors.jsonl", compact)
    elif not (directory / "workspace/errors.jsonl").exists():
        write_rows(directory / "workspace/errors.jsonl", [])
    lines = ["# Validation", "", "| Round | Status | Strict | Content | Format | Raw Student Strict |",
             "| --- | --- | ---: | ---: | ---: | ---: |"]
    for item in history:
        macro = item.get("summary", {}).get("macro", {})
        values = [f"{macro[key]:.4f}" if macro.get(key) is not None else "—" for key in ("strict", "content", "format", "raw_strict")]
        lines.append(f"| {item['run']} | {item['status']} | {' | '.join(values)} |")
    lines += ["", "| Round | Dataset | Strict | Content | Format |", "| --- | --- | ---: | ---: | ---: |"]
    for item in history:
        for name, score in item.get("summary", {}).get("datasets", {}).items():
            lines.append(f"| {item['run']} | {name} | {score['strict']:.4f} | {score['content']:.4f} | {score['format']:.4f} |")
    (directory / "comparison.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def verify_inputs(directory, cfg):
    manifest = json.loads((directory / "manifest.json").read_text())
    snapshot = directory / "snapshots/config.yaml"
    if sha(snapshot.read_bytes()) != manifest.get("effective_config_hash") or yaml.safe_load(snapshot.read_text()) != manifest["config"]:
        raise ValueError("effective configuration snapshot changed or was not recorded")
    if manifest["protocol"] != PROTOCOL or manifest["config"]["student"] != cfg["student"]:
        raise ValueError("Student or request protocol differs from this run")
    for name, expected in manifest["code_hashes"].items():
        if sha((ROOT / name).read_bytes()) != expected:
            raise ValueError(f"experiment code/config changed: {name}")
    if manifest.get("data_manifest_hash") and sha((directory / "snapshots/data_manifest.json").read_bytes()) != manifest["data_manifest_hash"]:
        raise ValueError("saved data manifest changed")
    return manifest


def export(directory, cfg, history, selection_proof):
    choice = json.loads((directory / "workspace/selection.json").read_text())
    number = choice.get("run")
    if type(number) is not int or not isinstance(choice.get("reason"), str) or not choice["reason"].strip():
        raise ValueError("Teacher must choose a round and explain why")
    item = next((r for r in history if r["run"] == number and r["status"] == "completed"), None)
    if not item:
        raise ValueError("Teacher chose an unvalidated or failed checkpoint")
    source = directory / "checkpoints" / f"round_{number:03d}" / "scaffold.py"
    if sha(source.read_bytes()) != item["source_hash"]:
        raise ValueError("selected checkpoint has changed")
    shutil.copy2(source, directory / "submission/scaffold.py")
    write_json(directory / "submission/selection.json", {**choice, "source_hash": item["source_hash"],
               "origin": item["origin"], "source_proof": item.get("proof"), "selection_proof": selection_proof})


def build(cfg, rounds=None, seconds=None, run_id=None, builder="qwen"):
    """核心闭环。失败只反馈，不修复；最终选择由指定 Builder 完成。"""
    cfg = builder_config(cfg, builder)
    rounds = cfg.get("builder_rounds", 3) if rounds is None else rounds
    seconds = cfg.get("build_seconds", 7200) if seconds is None else seconds
    if rounds < 1 or seconds < 1:
        raise ValueError("rounds and seconds must be positive")
    check_data_version(cfg)
    for split in ("validation", "hidden"):
        malformed = [r for r in read_data(data_root(cfg) / f"{split}.jsonl")
                     if r.dataset == "BigToM" and len(r.choices) != 2]
        if malformed:
            raise ValueError(f"BigToM must be binary: {split} contains {len(malformed)} non-binary items. "
                             "Repair and version the data before starting a formal build.")
    deadline = time.monotonic() + seconds - 5  # 最后 5 秒用于关闭本地模型服务。
    directory = initialize(cfg, run_id, builder)
    write_json(directory / "status.json", {"status": "building", "builder": builder,
               "pid": os.getpid(), "started_at": timestamp()})
    turn = teacher_turn  # 两个 Builder 使用同一个 Agent/工具/验证闭环，只切换模型后端。
    services = ModelServices(cfg, directory / "snapshots/config.yaml", directory / "services")
    history = []
    selection_seconds = cfg.get("selection_timeout", 300)
    candidate_deadline = deadline - selection_seconds - (600 if builder in ("qwen", "self") else 0)
    write_json(directory / "budget.json", {"build_seconds": seconds, "rounds": rounds,
               "builder_turn_seconds": cfg.get("builder_turn_seconds", 1800),
               "selection_seconds": selection_seconds, "cleanup_reserve_seconds": 5})
    data = directory / "snapshots/validation.jsonl"
    try:
        baseline = directory / "checkpoints/round_000"
        baseline.mkdir()
        (baseline / "scaffold.py").write_text(demo_source(), encoding="utf-8")
        services.use("student", deadline=candidate_deadline)
        summary = run_worker("evaluate", cfg, data, None, baseline, stage_seconds(candidate_deadline, cfg["validation_timeout"]))
        if summary["execution_errors"]:
            raise RuntimeError("Vanilla baseline contains model/execution failures")
        history.append({"run": 0, "status": "completed", "origin": "fixed_vanilla_demo", "summary": summary, "source_hash": sha(demo_source())})
        write_json(baseline / "metadata.json", history[0])
        feedback(directory, history, baseline)
        for number in range(1, rounds + 1):
            if candidate_deadline - time.monotonic() < 120:
                break
            checkpoint = directory / "checkpoints" / f"round_{number:03d}"
            checkpoint.mkdir()
            item = {"run": number, "status": "failed", "origin": builder_origin(builder)}
            try:
                verify_inputs(directory, cfg)
                if builder in ("qwen", "self"):
                    services.use("teacher", deadline=candidate_deadline)
                proof = turn(cfg, directory, f"round_{number:03d}", stage_seconds(candidate_deadline, cfg.get("builder_turn_seconds", 1800)))
                source = (directory / "workspace/scaffold.py").read_text(encoding="utf-8")
                (checkpoint / "scaffold.py").write_text(source, encoding="utf-8")
                item.update(source_hash=sha(source), proof=proof)
                run_worker("preflight", cfg, data, source, checkpoint, stage_seconds(candidate_deadline, 15))
                verify_inputs(directory, cfg)
                services.use("student", deadline=candidate_deadline)
                summary = run_worker("evaluate", cfg, data, source, checkpoint, stage_seconds(candidate_deadline, cfg["validation_timeout"]))
                item.update(summary=summary)
                diagnostics = summary.get("diagnostics", {})
                if (diagnostics.get("student_call_errors", 0) > diagnostics.get("student_invalid_request_errors", 0)
                        or any(diagnostics.get(key) for key in ("unexpected_reasoning_calls", "api_metadata_incomplete_calls"))):
                    raise ModelServiceError("Student API/mode/usage failure; stop this Builder run and retain raw records")
                if diagnostics.get("student_invalid_request_errors"):
                    raise ValueError("candidate sent invalid Student requests; inspect prompts and input/context budget")
                if summary["execution_errors"]:
                    raise ValueError("candidate failed on real validation inputs; inspect errors")
                item["status"] = "completed"
                verify_inputs(directory, cfg)
            except ModelServiceError:
                raise
            except Exception as exc:
                item.update(status="failed", error=f"{type(exc).__name__}: {exc}")
            usage_file = directory / "teacher" / f"round_{number:03d}" / "api_usage.json"
            if usage_file.exists():
                item["api_usage"] = json.loads(usage_file.read_text())
            write_json(checkpoint / "metadata.json", item)
            history.append(item)
            feedback(directory, history, checkpoint)
            print(f"{directory.name} / round {number}: {item['status']}", flush=True)
        verify_inputs(directory, cfg)
        if builder in ("qwen", "self"):
            services.use("teacher", deadline=deadline)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("budget expired before Teacher selection")
        proof = turn(cfg, directory, "selection", stage_seconds(deadline, selection_seconds), selecting=True)
        export(directory, cfg, history, proof)
        write_json(directory / "status.json", {"status": "submitted"})
    except BaseException as exc:
        write_json(directory / "status.json", {"status": "incomplete", "error": f"{type(exc).__name__}: {exc}",
                   "error_type": type(exc).__name__,
                   "phase": "model_service" if isinstance(exc, ModelServiceError) else "experiment"})
        raise
    finally:
        services.close()
        print(f"Records: {directory}", flush=True)
    return directory


def selected_source(directory, cfg):
    if json.loads((directory / "status.json").read_text())["status"] != "submitted":
        raise ValueError("experiment has no completed Teacher submission")
    choice = json.loads((directory / "submission/selection.json").read_text())
    info = json.loads((directory / "manifest.json").read_text()).get("builder", builder_info(cfg, "qwen"))
    model = info["model"]
    auditor = audit
    stage = directory / "teacher/selection"
    if auditor(stage, model, "selection.json") != choice["selection_proof"]:
        raise ValueError("selection authorship changed")
    raw_choice = json.loads((stage / "selection.json").read_text())
    if any(raw_choice.get(k) != choice[k] for k in ("run", "reason")):
        raise ValueError("selection differs from Teacher output")
    if type(choice["run"]) is not int or choice["run"] < 0:
        raise ValueError("invalid selected round")
    checkpoint = directory / "checkpoints" / f"round_{choice['run']:03d}" / "scaffold.py"
    source = (directory / "submission/scaffold.py").read_text(encoding="utf-8")
    if sha(source) != choice["source_hash"] or sha(checkpoint.read_bytes()) != choice["source_hash"]:
        raise ValueError("submission differs from evaluated source")
    if choice["run"]:
        stage = directory / "teacher" / f"round_{choice['run']:03d}"
        if auditor(stage, model, "scaffold.py") != choice["source_proof"] or sha((stage / "scaffold.py").read_bytes()) != choice["source_hash"]:
            raise ValueError("source is not the recorded Teacher code")
    elif source != demo_source():
        raise ValueError("baseline source changed")
    return source


def evaluate_run(cfg, run_id, split):
    deadline = time.monotonic() + cfg.get("evaluation_seconds", 1800) - 5
    directory = run_path(run_id)
    manifest = verify_inputs(directory, cfg)
    source = selected_source(directory, cfg)
    data = data_root(cfg) / f"{split}.jsonl"
    if sha(data.read_bytes()) != manifest["data_hashes"][split]:
        raise ValueError("dataset differs from this run's recorded split")
    output = directory / "evaluation" / (split + "-" + timestamp())
    output.mkdir(parents=True)
    services = ModelServices(cfg, directory / "snapshots/config.yaml", output / "services")
    summaries = {}
    try:
        services.use("student", deadline=deadline)
        for condition, candidate in (("vanilla", None), ("scaffold", source)):
            destination = output / condition
            destination.mkdir()
            summaries[condition] = run_worker("evaluate", cfg, data, candidate, destination,
                                              stage_seconds(deadline, cfg.get("evaluation_seconds", 45000)))
    finally:
        services.close()
    write_json(output / "comparison.json", summaries)
    print(json.dumps({name: value["macro"] for name, value in summaries.items()}, indent=2))
    return output


def main_results(run_ids, split="hidden"):
    """表 A：每个独立 run 只取第一次完整评估，并保留退回基线的 Builder 结果。"""
    groups = {"student": [], "qwen": [], "deepseek": [], "self": []}
    retained = {"qwen": 0, "deepseek": 0, "self": 0}
    skipped, reference = [], None
    for run_id in dict.fromkeys(run_ids):
        directory = run_path(run_id)
        meta = json.loads((directory / "manifest.json").read_text())
        identity = {"protocol": meta["protocol"], "student": meta["config"]["student"],
                    "data": meta["data_hashes"][split], "weights": meta.get("model_config_hashes", {}).get("student"),
                    "evaluator": meta["code_hashes"]["evaluate.py"], "builder_task": meta["code_hashes"]["TASK.md"]}
        kind = meta.get("builder", {}).get("kind")
        evaluations = sorted((directory / "evaluation").glob(split + "-*/comparison.json"))
        if meta["protocol"] != PROTOCOL or kind not in retained or not evaluations or not (directory / "status.json").exists() or json.loads((directory / "status.json").read_text())["status"] != "submitted":
            skipped.append(run_id + ": incomplete, unmeasured, or incompatible protocol")
            continue
        if reference is not None and identity != reference:
            raise ValueError("cannot pool different Students, protocols, weights, evaluators, or test splits")
        selected_source(directory, meta["config"])
        scores = json.loads(evaluations[0].read_text())
        if set(scores) != {"vanilla", "scaffold"}:
            raise ValueError("evaluation must contain paired Vanilla and scaffold results")
        for value in scores.values():
            if value["protocol"] != PROTOCOL or value["execution_errors"]:
                raise ValueError("cannot report evaluation with protocol or execution failures")
            counts = {name: value["datasets"][name]["n"] for name in
                      ("BigToM", "Hi-ToM", "MMToM-QA", "MuMA-ToM")}
            if set(value["datasets"]) != set(counts) or any(n <= 0 for n in counts.values()) or sum(counts.values()) != value["n"]:
                raise ValueError("evaluation must cover all four benchmarks")
        if scores["vanilla"]["n"] != scores["scaffold"]["n"] or any(
                scores["vanilla"]["datasets"][name]["n"] != scores["scaffold"]["datasets"][name]["n"]
                for name in scores["vanilla"]["datasets"]):
            raise ValueError("paired conditions must evaluate the same benchmark counts")
        selection = json.loads((directory / "submission/selection.json").read_text())
        origin = builder_origin(kind)
        if selection["run"] and selection["origin"] != origin:
            raise ValueError("Builder group does not match source origin")
        retained[kind] += selection["run"] == 0
        reference = identity
        groups["student"].append(scores["vanilla"])
        groups[kind].append(scores["scaffold"])
    names = {"student": "Student (no scaffold)", "qwen": "Qwen3.5-9B Builder", "deepseek": "DeepSeek Flash Builder", "self": "Qwen3.5-2B self Builder"}
    lines = ["# Main results — scaffold systems with fixed Qwen3.5-2B Student", "", "System Strict accuracy on the " + split + " split.", "",
             "| Scaffold builder / condition | R | BigToM | Hi-ToM | MMToM-QA | MuMA-ToM | Avg. (±sd) | Δ |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    baseline = statistics.mean(s["macro"]["strict"] for s in groups["student"]) if groups["student"] else None
    for key, rows in groups.items():
        if not rows:
            lines.append(f"| {names[key]} | 0 | — | — | — | — | — | — |")
            continue
        values = " | ".join(f"{statistics.mean(s['datasets'][name]['strict'] for s in rows):.4f}" for name in
                            ("BigToM", "Hi-ToM", "MMToM-QA", "MuMA-ToM"))
        macros = [s["macro"]["strict"] for s in rows]
        mean = statistics.mean(macros)
        average = f"{mean:.4f} ± {statistics.stdev(macros):.4f}" if len(rows) > 1 else f"{mean:.4f} (sd —)"
        delta = "—" if key == "student" else f"{mean - baseline:+.4f}"
        lines.append(f"| {names[key]} | {len(rows)} | {values} | {average} | {delta} |")
    lines += ["", "R counts independent complete runs, not candidate revisions. SD is across run macros; one run has no SD estimate.",
              "Each run contributes its paired Vanilla control once; repeated evaluation is not a new R.",
              f"Retained Vanilla: Qwen {retained['qwen']}/{len(groups['qwen'])}; DeepSeek {retained['deepseek']}/{len(groups['deepseek'])}. These are failures to improve, never Builder-authored source.",
              f"Retained Vanilla: 2B self Builder {retained['self']}/{len(groups['self'])}.",
              "All Builders use Qwen Code and the same file tools; model, thinking, and construction budgets are recorded separately."]
    for kind in ("qwen", "deepseek", "self"):
        if groups[kind]:
            fraction = statistics.mean(s["no_student_call_fraction"] for s in groups[kind])
            lines.append(f"{names[kind]}: no-Student-call fraction = {fraction:.4f} (mean across runs).")
    lines.append("Call presence is observed execution provenance; it does not prove which part of a hybrid scaffold determined the answer.")
    if skipped:
        lines += ["", "Excluded/unmeasured attempts:", *["- " + note for note in skipped]]
    output = ROOT / "runs/main-results.md"
    output.parent.mkdir(exist_ok=True)
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output


FIVE_CONDITIONS = {
    "student_direct": "Qwen3.5-2B (no scaffold)",
    "qwen_direct": "Qwen3.5-9B (no scaffold)",
    "deepseek_direct": "DeepSeek Flash (no scaffold)",
    "qwen_scaffold": "Qwen9B Builder → Qwen2B",
    "deepseek_scaffold": "DeepSeek Builder → Qwen2B",
}

DATASET_ROUTING_HINT = "你可以根据 `dataset` 字段，以及从验证输入和反馈中观察到的任务差异，在同一个 scaffold 中设计不同的处理策略；也可以让适合的任务共享策略，不要求所有数据集使用相同的提示或流程。"


def scaffold_suite(cfg, run_id, after_run):
    """Three fresh Builders share the exact routing hint and4K development/evaluation protocol."""
    check_data_version(cfg)
    if PROTOCOL["max_tokens"] != 4096 or cfg["student"]["context"] != 8192:
        raise ValueError("This campaign requires4K answering output and8K Student context")
    if (ROOT / "TASK.md").read_text().count(DATASET_ROUTING_HINT) != 1:
        raise ValueError("The exact user-authorized routing hint must appear once")
    directory = run_path(run_id)
    directory.mkdir()
    snapshots = directory / "snapshots"
    snapshots.mkdir()
    files = ("run.py", "evaluate.py", "models.py", "config.yaml", "TASK.md")
    hashes = {name: sha((ROOT / name).read_bytes()) for name in files}
    for name in files:
        shutil.copy2(ROOT / name, snapshots / name)
    declared = (("qwen_scaffold", "qwen"), ("deepseek_scaffold", "deepseek"), ("self_scaffold", "self"))
    labels = {"qwen_scaffold": "9B scaffold", "deepseek_scaffold": "DeepSeek scaffold", "self_scaffold": "2B self scaffold"}
    write_json(directory / "manifest.json", {
        "protocol": PROTOCOL, "config": cfg, "code_hashes": hashes,
        "routing_hint": DATASET_ROUTING_HINT, "after_run": after_run,
        "data_hashes": {split: sha((data_root(cfg) / f"{split}.jsonl").read_bytes()) for split in ("validation", "hidden")},
        "builder_order": [builder for _, builder in declared], "conditions": labels,
        "builder_start": "Each child starts from STUB with no old candidate, scores, feedback, or manual diagnosis inherited",
        "answering_output_tokens": 4096, "answering_context": 8192,
        "validation_n": 195, "evaluation_n": 3705, "created_at": timestamp(),
        "deviations": ["New routing hint and4K construction validation; historical9B/DeepSeek selection used2K validation",
            "Existing development-test set already observed; source Hi-ToM label conflicts retained",
            "Builder roles retain thinking and separate32K/64K generation budgets; not equal total compute"]})
    state = {"status": "queued", "stage": "waiting_for_previous_group", "pid": os.getpid(),
             "started_at": timestamp(), "conditions": {key: {"status": "pending"} for key, _ in declared}}
    def save():
        temporary = directory / "status.json.tmp"
        write_json(temporary, state)
        temporary.replace(directory / "status.json")
        lines = ["# Dataset-aware scaffold campaign — fresh4K development and evaluation", "",
                 "All conditions use the exact same added routing sentence; validation195/test3705, not blind.", "",
                 "| Condition | Status | Selected round | Validation Strict | Test Vanilla | Test scaffold | Paired delta pp |", "|---|---|---:|---:|---:|---:|---:|"]
        for key, _ in declared:
            item = state["conditions"][key]
            scores = [item.get("validation_macro"), item.get("vanilla_macro"), item.get("scaffold_macro")]
            fields = ["—" if x is None else f"{x:.2%}" for x in scores]
            delta = "—" if item.get("delta_pp") is None else f"{item['delta_pp']:+.2f}"
            lines.append(f"| {labels[key]} | {item['status']} | {item.get('selection', {}).get('run', '—')} | " + " | ".join(fields) + f" | {delta} |")
            if item.get("selection", {}).get("run") == 0:
                lines.append(f"\n{labels[key]} retained fixed Vanilla; no model-authored scaffold selected.\n")
        (directory / "results.md").write_text("\n".join(lines) + "\n")
    def verify():
        for name, expected in hashes.items():
            if sha((ROOT / name).read_bytes()) != expected:
                raise ModelServiceError(f"Campaign source/config changed: {name}")
        check_data_version(cfg)
    save()
    try:
        previous = run_path(after_run)
        while True:
            verify()
            status_path = previous / "campaign-status.json"
            prior = json.loads(status_path.read_text()) if status_path.exists() else {}
            if prior.get("status") == "completed":
                audit_path = previous / "completion-audit.json"
                if audit_path.exists():
                    admission = json.loads(audit_path.read_text())
                    if not admission.get("services_cleaned_up") or any(v["n"] != 3705 for v in admission["evaluations"].values()):
                        raise ModelServiceError("Previous group lacks complete evaluation/cleanup admission")
                    write_json(directory / "previous-completion.json", {"run": str(previous), "campaign_sha256": sha(status_path.read_bytes()),
                               "completion_audit_sha256": sha(audit_path.read_bytes()), "verified_at": timestamp()})
                    break
            if prior.get("status") in ("failed", "interrupted_by_user"):
                raise ModelServiceError("Previous group failed or was interrupted; do not bypass ordering")
            time.sleep(30)
        state.update(stage="waiting_for_gpu")
        save()
        with (ROOT / ".gpu.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            state.update(status="running", stage="build")
            save()
            for key, builder in declared:
                verify()
                item = state["conditions"][key]
                child_id = directory.name + "-" + builder
                item.update(status="running", stage="build", builder_run=child_id)
                state.update(current_condition=key, stage="build")
                save()
                try:
                    if builder == "deepseek":
                        request = urllib.request.Request(cfg["deepseek"]["base_url"].rstrip("/") + "/user/balance",
                            headers={"Authorization": "Bearer " + deepseek_key(cfg)})
                        try:
                            with urllib.request.urlopen(request, timeout=30) as response:
                                balance = json.load(response)
                        except (OSError, ValueError) as exc:
                            raise ModelServiceError("DeepSeek read-only balance check failed: " + type(exc).__name__) from None
                        write_json(directory / "deepseek-balance-before-build.json", balance)
                        if balance.get("is_available") is not True:
                            raise ModelServiceError("DeepSeek balance unavailable; no paid build request attempted")
                    child = build(cfg, run_id=child_id, builder=builder)
                    first = child / "teacher/round_001"
                    if (first / "before.txt").read_text() != STUB or (first / "source_parent.json").exists():
                        raise ModelServiceError("Child did not start from the unimplemented interface")
                    effective = json.loads((child / "manifest.json").read_text())["config"]
                    selection = json.loads((child / "submission/selection.json").read_text())
                    summary = json.loads((child / "checkpoints" / f"round_{selection['run']:03d}" / "summary.json").read_text())
                    item.update(fresh_start_verified=True, selection=selection, validation_macro=summary["macro"]["strict"], stage="evaluation")
                    state["stage"] = "evaluation"
                    save()
                    output = evaluate_run(effective, child_id, "hidden")
                    paired = json.loads((output / "comparison.json").read_text())
                    for value in paired.values():
                        diagnostics = value.get("diagnostics", {})
                        if any(diagnostics.get(k) for k in ("student_call_errors", "unexpected_reasoning_calls", "api_metadata_incomplete_calls")):
                            raise ModelServiceError("Evaluation API/mode/usage failure; retain all records and stop campaign")
                        check_answering_run(value)
                        if value["n"] != 3705:
                            raise ModelServiceError("Incomplete declared3705 evaluation denominator")
                    item.update(status="completed", records=str(output), summary=paired["scaffold"],
                                vanilla_macro=paired["vanilla"]["macro"]["strict"], scaffold_macro=paired["scaffold"]["macro"]["strict"],
                                delta_pp=100 * (paired["scaffold"]["macro"]["strict"] - paired["vanilla"]["macro"]["strict"]))
                    write_json(child / "campaign-status.json", {"status": "completed", "evaluation": str(output), "finished_at": timestamp()})
                except ModelServiceError as exc:
                    item.update(status="failed", error=f"{type(exc).__name__}: {exc}")
                    save()
                    raise
                except Exception as exc:
                    item.update(status="failed", error=f"{type(exc).__name__}: {exc}")
                save()
                print(f"{directory.name} / {key}: {item['status']}", flush=True)
            verify()
        state.update(status="completed" if all(x["status"] == "completed" for x in state["conditions"].values()) else "incomplete",
                     stage="finished", current_condition=None, finished_at=timestamp())
        save()
        write_json(directory / "results.json", state)
    except BaseException as exc:
        state.update(status="interrupted_by_user" if isinstance(exc, KeyboardInterrupt) else "failed",
                     error=f"{type(exc).__name__}: {exc}", finished_at=timestamp())
        save()
        write_json(directory / "host-error.json", {"error": state["error"], "traceback": traceback.format_exc()})
        raise
    return directory


def write_suite_table(directory, state):
    names = ("BigToM", "Hi-ToM", "MMToM-QA", "MuMA-ToM")
    notes = []
    lines = ["# Five conditions — 2048 output tokens", "",
             "One run per condition on the existing development set; not a blind confirmation. All answering models disable thinking.", "",
             "| Condition | BigToM | Hi-ToM | MMToM-QA | MuMA-ToM | Strict macro | Status |",
             "|---|---:|---:|---:|---:|---:|---|"]
    for key, label in FIVE_CONDITIONS.items():
        item = state["conditions"][key]
        summary = item.get("summary")
        values = ([summary["datasets"][name]["strict"] for name in names] + [summary["macro"]["strict"]]
                  if summary and item["status"] == "completed" else [None] * 5)
        lines.append("| " + label + " | " + " | ".join("—" if v is None else f"{v:.2%}" for v in values)
                     + " | " + item["status"] + " |")
        if item.get("selection", {}).get("run") == 0:
            notes.append(f"{label}: Teacher retained fixed Vanilla; this is not a Teacher-authored scaffold.")
    lines += ["", *notes, "", "Builders start from the unimplemented interface independently; only within-run source and validation feedback are inherited.",
              "Builder coding inference retains thinking and its own 32768/65536 token budgets. It does not answer development-test questions.",
              "DeepSeek is a provider alias: retain dated model metadata; do not assume identical weights to historical Builder runs."]
    (directory / "main-results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def check_answering_run(summary):
    diagnostics = summary.get("diagnostics", {})
    if (summary["execution_errors"] or diagnostics.get("unexpected_reasoning_calls")
            or diagnostics.get("api_metadata_incomplete_calls") or diagnostics.get("student_call_errors")
            or diagnostics.get("model_call_errors")):
        raise ValueError("answering run has API/execution, thinking-mode, or usage-record failures; inspect raw predictions")


VALIDATION_CONDITIONS = {
    "student_direct": "2B直答", "qwen_direct": "9B直答", "qwen27_direct": "27B直答",
    "deepseek_direct": "DeepSeek直答", "self_scaffold": "2B自构建scaffold＋2B",
    "qwen_scaffold": "9B scaffold＋2B", "qwen27_scaffold": "27B scaffold＋2B",
    "deepseek_scaffold": "DeepSeek scaffold系统",
}


def validation_suite(cfg, run_id, conditions=None):
    """Fresh paired-feedback screening on validation only; never invokes a hidden evaluation."""
    check_data_version(cfg)
    active = list(VALIDATION_CONDITIONS) if conditions is None else list(dict.fromkeys(conditions))
    if not active or any(key not in VALIDATION_CONDITIONS for key in active):
        raise ValueError("Unknown or empty validation condition scope")
    if "student_direct" in active and "self_scaffold" not in active:
        raise ValueError("The fresh Student baseline in this suite comes from its self Builder round0")
    directory = run_path(run_id)
    directory.mkdir()
    (directory / "snapshots").mkdir()
    files = ("run.py", "evaluate.py", "models.py", "config.yaml", "TASK.md")
    hashes = {name: sha((ROOT / name).read_bytes()) for name in files}
    for name in files:
        shutil.copy2(ROOT / name, directory / "snapshots" / name)
    config_file = directory / "snapshots/effective-config.yaml"
    config_file.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False), encoding="utf-8")
    data = data_root(cfg) / "validation.jsonl"
    shutil.copy2(data, directory / "snapshots/validation.jsonl")
    state = {"status": "running", "stage": "admission", "pid": os.getpid(),
             "proc_start_ticks": int(Path('/proc/self/stat').read_text().rsplit(')',1)[1].split()[19]),
             "started_at": timestamp(), "conditions": {key: {"status": "pending" if key in active else "deferred"} for key in VALIDATION_CONDITIONS}}
    manifest = {"schema": "validation-screening-v1", "config": cfg, "protocol": PROTOCOL,
                "validation_feedback_schema": VALIDATION_FEEDBACK_SCHEMA, "code_hashes": hashes,
                "validation_sha256": sha(data.read_bytes()), "validation_counts": cfg["validation_counts"],
                "conditions": VALIDATION_CONDITIONS, "evaluation_split": "validation_only",
                "active_conditions": active,
                "claim": "adaptive validation/selection scores, not independent test or Builder stability evidence",
                "fresh_builders": "independent STUB starts; same TASK/tools/feedback; no historical candidates or test feedback",
                "student_direct_source": "new self Builder round_000; no separate duplicate baseline inference",
                "answering": "4096 output, temperature0, thinkingfalse; original Vanilla and scorers",
                "qwen27_coding": "16384 thinking + 16384 answer allocation; 32768 combined upper bound, 131072 client context; allocation differs from local flexible cap",
                "no_hidden_evaluation": True}
    write_json(directory / "manifest.json", manifest)
    names = ("BigToM", "Hi-ToM", "MMToM-QA", "MuMA-ToM")
    def save():
        write_json(directory / "status.json.tmp", state)
        (directory / "status.json.tmp").replace(directory / "status.json")
        lines = ["# 八组验证集筛查", "", "同一195题；scaffold分数使用Teacher实际选中的验证checkpoint。验证题参与构建和选择，不是独立测试。", "",
                 "| 条件 | Big Strict | Hi Strict | MM Strict | Mu Strict | Strict macro | Content macro | 选择轮次 | 状态 |",
                 "|---|---:|---:|---:|---:|---:|---:|---:|---|"]
        for key,label in VALIDATION_CONDITIONS.items():
            item = state["conditions"][key]
            summary = item.get("summary")
            vals = ([summary["datasets"][ds]["strict"] for ds in names] + [summary["macro"]["strict"], summary["macro"]["content"]]
                    if summary and item["status"] == "completed" else [None]*6)
            lines.append("| " + label + " | " + " | ".join("—" if v is None else f"{v:.2%}" for v in vals)
                         + " | " + str(item.get("selection",{}).get("run","—")) + " | " + item["status"] + " |")
        lines += ["", "所有Builder最多3轮，实际失败/保留round0如实记录。2B调用和程序直接解题比例另存原summary；系统分数不是Student自身能力。",
                  "27B API思考/回答各16K分配；本地Qwen总32K；DeepSeek64K/high。相同Student答题cap不代表等总计算。"]
        (directory / "results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    def verify():
        if any(sha((ROOT/name).read_bytes()) != value for name,value in hashes.items()) or sha(data.read_bytes()) != manifest["validation_sha256"]:
            raise ModelServiceError("Frozen validation suite source/config/data changed")
    def check(summary):
        check_answering_run(summary)
        if summary["n"] != 195 or {k:v["n"] for k,v in summary["datasets"].items()} != cfg["validation_counts"]:
            raise ModelServiceError("Incomplete declared195 validation denominator")
    def balance_gate(label):
        request = urllib.request.Request(cfg["deepseek"]["base_url"].rstrip("/") + "/user/balance",
            headers={"Authorization": "Bearer " + deepseek_key(cfg)})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                value = json.load(response)
        except (OSError,ValueError) as exc:
            raise ModelServiceError(f"DeepSeek read-only balance gate failed: {type(exc).__name__}") from None
        write_json(directory / (label + "-balance.json"), value)
        if not value.get("is_available") or not any(float(x.get("total_balance",0)) > 0 for x in value.get("balance_infos",[])):
            raise ModelServiceError("DeepSeek balance unavailable; no paid inference dispatched")
    save()
    services = ModelServices(cfg, config_file, directory / "services")
    try:
        if any(key in active for key in ("qwen27_direct","qwen27_scaffold")):
            manifest["qwen_api_metadata"] = qwen_api_metadata(cfg)
        if any(key in active for key in ("deepseek_direct","deepseek_scaffold")):
            manifest["deepseek_metadata"] = deepseek_metadata(cfg)
        write_json(directory / "manifest.json", manifest)
        for key,role in (("qwen27_direct","qwen_api"),("qwen_direct","teacher"),("deepseek_direct","deepseek")):
            if key not in active:
                continue
            verify()
            item = state["conditions"][key]
            state.update(current_condition=key, stage="direct_validation")
            item.update(status="running", started_at=timestamp())
            save()
            if role == "teacher":
                services.use(role)
            else:
                services.close()
            if role == "deepseek":
                balance_gate("deepseek-direct-before")
            dest = directory/key
            dest.mkdir()
            summary = run_worker("direct_"+role,cfg,data,None,dest,cfg["validation_timeout"])
            check(summary)
            item.update(status="completed",summary=summary,records=str(dest),finished_at=timestamp())
            save()
            print(f"VALIDATION PHASE COMPLETE: {key}; {summary['macro']}",flush=True)
        services.close()
        for key,builder in (("self_scaffold","self"),("qwen_scaffold","qwen"),("qwen27_scaffold","qwen_api"),("deepseek_scaffold","deepseek")):
            if key not in active:
                continue
            verify()
            item = state["conditions"][key]
            child_id = directory.name + "-" + builder
            state.update(current_condition=key,stage="build_validation_selection")
            item.update(status="running",builder_run=child_id,started_at=timestamp())
            save()
            if builder == "deepseek":
                balance_gate("deepseek-builder-before")
            try:
                child = build(cfg,run_id=child_id,builder=builder)
                source = selected_source(child,json.loads((child/'manifest.json').read_text())["config"])
                first = child/"teacher/round_001/before.txt"
                if first.read_text() != STUB:
                    raise ModelServiceError("Builder did not start from STUB")
                selection = json.loads((child/"submission/selection.json").read_text())
                summary = json.loads((child/"checkpoints"/f"round_{selection['run']:03d}"/"summary.json").read_text())
                check(summary)
                history = json.loads((child/"history.json").read_text())
                item.update(status="completed",selection=selection,summary=summary,
                            actual_rounds=len(history)-1,failed_rounds=sum(x['status']!='completed' for x in history if x['run']),
                            records=str(child),source_hash=sha(source),finished_at=timestamp())
                write_json(child/"validation-campaign-status.json",{"status":"completed","selected_validation_round":selection['run'],"hidden_evaluation":False})
            except ModelServiceError:
                raise
            except Exception as exc:
                item.update(status="failed",error=f"{type(exc).__name__}: {exc}",finished_at=timestamp())
            finally:
                if builder == "self":
                    baseline = run_path(child_id)/"checkpoints/round_000/summary.json"
                    if baseline.exists():
                        direct = json.loads(baseline.read_text())
                        check(direct)
                        state["conditions"]["student_direct"].update(status="completed",summary=direct,
                            records=str(baseline.parent),source="fresh self Builder fixed Vanilla round_000")
            save()
            print(f"VALIDATION PHASE COMPLETE: {key}; {item['status']}",flush=True)
        verify()
        state.update(status="completed" if all(state['conditions'][key]['status']=='completed' for key in active) else "incomplete",
                     stage="finished",current_condition=None,finished_at=timestamp())
    except BaseException as exc:
        current = state.get("current_condition")
        if current:
            state["conditions"][current].update(status="failed",error=f"{type(exc).__name__}: {exc}")
        state.update(status="interrupted_by_user" if isinstance(exc,KeyboardInterrupt) else "failed",
                     error=f"{type(exc).__name__}: {exc}",finished_at=timestamp())
        write_json(directory/"host-error.json",{"error":state['error'],"traceback":traceback.format_exc()})
        raise
    finally:
        services.close()
        state["owned_services_exited"] = not services.owned_pids()
        save()
        write_json(directory/"results.json",state)
    return directory


def suite(cfg, run_id=None):
    """五组顺序运行；三个直答组、两个独立从零的Builder；各组失败单独保存。"""
    check_data_version(cfg)
    directory = run_path(run_id or "five-" + timestamp())
    directory.parent.mkdir(exist_ok=True)
    directory.mkdir()
    snapshots = directory / "snapshots"
    snapshots.mkdir()
    files = ("run.py", "evaluate.py", "models.py", "config.yaml", "TASK.md")
    hashes = {name: sha((ROOT / name).read_bytes()) for name in files}
    for name in files:
        shutil.copy2(ROOT / name, snapshots / name)
    configuration = snapshots / "config.yaml"
    configuration.write_text(yaml.safe_dump(cfg, allow_unicode=True, sort_keys=False))
    metadata = deepseek_metadata(cfg)
    manifest = {"protocol": PROTOCOL, "conditions": FIVE_CONDITIONS, "config": cfg, "code_hashes": hashes,
        "git_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "data_hashes": {split: sha((data_root(cfg) / f"{split}.jsonl").read_bytes()) for split in ("validation", "hidden")},
        "deepseek_metadata": metadata, "evaluation_set": "existing3705-item development set, not blind holdout",
        "builder_start": "each independent build starts from STUB; no inherited historical candidates/grades/feedback",
        "builder_thinking": True, "answering_thinking": False, "answering_output_tokens": PROTOCOL["max_tokens"],
        "model_config_hashes": {role: sha((Path(cfg[role]["path"]) / "config.json").read_bytes()) for role in ("student", "teacher")}}
    write_json(directory / "manifest.json", manifest)
    pilot = directory / "pilot.jsonl"
    validation = read_data(data_root(cfg) / "validation.jsonl")
    write_rows(pilot, [r.__dict__ for name in sorted(cfg["validation_counts"])
                       for r in sorted((r for r in validation if r.dataset == name), key=lambda r: r.id)[:2]])
    state = {"status": "running", "started_at": timestamp(), "conditions": {
        key: {"status": "pending"} for key in FIVE_CONDITIONS}}
    def save():
        temporary = directory / "status.json.tmp"
        write_json(temporary, state)
        temporary.replace(directory / "status.json")
        write_suite_table(directory, state)
    def verify():
        if any(sha((ROOT / name).read_bytes()) != expected for name, expected in hashes.items()):
            raise ValueError("suite code/config changed while running")
        check_data_version(cfg)
    save()
    services = ModelServices(cfg, configuration, directory / "services")
    try:
        for key, role in (("student_direct", "student"), ("qwen_direct", "teacher"), ("deepseek_direct", "deepseek")):
            verify()
            item = state["conditions"][key]
            item.update(status="running", stage="pilot")
            save()
            destination = directory / key
            destination.mkdir()
            try:
                if role != "deepseek":
                    services.use(role)
                else:
                    services.close()  # Remote direct answers do not need the local GPU.
                for phase, data, maximum in (("pilot", pilot, cfg["validation_timeout"]),
                        ("full", data_root(cfg) / "hidden.jsonl", cfg["evaluation_seconds"])):
                    item["stage"] = phase
                    save()
                    output = destination / phase
                    output.mkdir()
                    summary = run_worker("direct_" + role, cfg, data, None, output, maximum)
                    check_answering_run(summary)
                    if phase == "pilot" and summary["diagnostics"].get("student_output_limit_hits",
                            summary["diagnostics"].get("model_output_limit_hits", 0)):
                        item["pilot_output_limit_hits"] = summary["diagnostics"].get("student_output_limit_hits",
                            summary["diagnostics"].get("model_output_limit_hits", 0))
                        save()
                        print(f"OUTPUT LIMIT REPORT: {key} pilot / {cfg[role].get('name', cfg[role].get('model'))}; "
                              f"limit={PROTOCOL['max_tokens']}; records={output}; full phase retains the fixed budget.", flush=True)
                item.update(status="completed", summary=summary, records=str(output))
            except Exception as exc:
                item.update(status="failed", error=f"{type(exc).__name__}: {exc}")
            save()
            print(f"{directory.name} / {key}: {item['status']}", flush=True)
    finally:
        services.close()
    for key, builder in (("qwen_scaffold", "qwen"), ("deepseek_scaffold", "deepseek")):
        verify()
        item = state["conditions"][key]
        child_id = directory.name + "-" + builder
        item.update(status="running", stage="build", builder_run=child_id)
        save()
        try:
            child = build(cfg, run_id=child_id, builder=builder)
            first = child / "teacher/round_001"
            if (first / "before.txt").read_text() != STUB or (first / "source_parent.json").exists():
                raise ValueError("Builder first attempt did not start from the unimplemented interface")
            item["fresh_start_verified"] = True
            item["selection"] = json.loads((child / "submission/selection.json").read_text())
            item["stage"] = "evaluation"
            save()
            output = evaluate_run(cfg, child_id, "hidden")
            paired = json.loads((output / "comparison.json").read_text())
            for summary in paired.values():
                check_answering_run(summary)
            item.update(status="completed", summary=paired["scaffold"], records=str(output))
        except Exception as exc:
            item.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        save()
        print(f"{directory.name} / {key}: {item['status']}", flush=True)
    verify()
    state.update(status="completed" if all(item["status"] == "completed" for item in state["conditions"].values())
                 else "incomplete", finished_at=timestamp())
    save()
    write_json(directory / "results.json", state)
    return directory



def prompt_ablation_spec():
    """Human-controlled diagnostic derived from frozen Teacher text; not a Builder candidate."""
    import ast
    paths = {
        "old": ROOT / "runs/five-groups-2048-20261019-02-qwen/submission/scaffold.py",
        "new": ROOT / "runs/dataset-routing-4k-20261029-01-qwen/submission/scaffold.py"}
    expected = {"old": "94ed37c636ba761ea3049a34fad2f9c29fdf1018e43f51b16e23477a9a659b91",
                "new": "17dc2848d6071c4d0e628304259cf0969339a21719e2e092840e384095d0c4bc"}
    for key, path in paths.items():
        if sha(path.read_bytes()) != expected[key]:
            raise ValueError(f"Frozen diagnostic source changed: {key}")
    def prompt_tail(node):
        return next((item.value.values[-1].value for item in ast.walk(node)
            if isinstance(item, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "prompt" for t in item.targets)
            and isinstance(item.value, ast.JoinedStr)), None)
    old_tree = ast.parse(paths["old"].read_text())
    old_function = next(x for x in old_tree.body if isinstance(x, ast.FunctionDef) and x.name == "build_prompt")
    old_tail = prompt_tail(old_function)
    old_body = old_tail[old_tail.index("Please follow these steps to answer:"):]
    old_body = old_body.split("\n\nReturn exactly one final line", 1)[0]
    mapping = {"Task: Solve this multi-hop": ("Hi-ToM", "\n\nAfter reasoning,"),
               "Task: Analyze the mental state": ("MuMA-ToM", "\n\nOutput format:"),
               "Task: Determine what the agent believes": ("MMToM-QA", "\n\nOutput:"),
               "Task: Select the correct answer": ("BigToM", "\n\nOutput:")}
    routed = {}
    for node in ast.walk(ast.parse(paths["new"].read_text())):
        if not (isinstance(node, ast.Assign) and isinstance(node.value, ast.JoinedStr)
                and any(isinstance(t, ast.Name) and t.id == "prompt" for t in node.targets)):
            continue
        tail = node.value.values[-1].value
        for prefix, (dataset, ending) in mapping.items():
            if prefix in tail:
                text = tail[tail.index(prefix):]
                routed[dataset] = text.split(ending, 1)[0]
    if set(routed) != {"BigToM", "Hi-ToM", "MMToM-QA", "MuMA-ToM"}:
        raise ValueError("Could not extract all frozen dataset instruction bodies")
    output = {
        "analysis": "Show your analysis following the task steps before the final answer line.",
        "direct": "Return only the final answer line, without analysis or explanations."}
    common_final = ("Return exactly one final line in this format:\nANSWER: <letter>\n"
                    "Do not include any other text on the final line.")
    conditions = {
        "U-A": {"strategy": "unified", "output": "analysis"},
        "U-D": {"strategy": "unified", "output": "direct"},
        "R-A": {"strategy": "routed", "output": "analysis"},
        "R-D": {"strategy": "routed", "output": "direct"}}
    return {"conditions": conditions, "unified_body": old_body, "routed_bodies": routed,
            "output_instructions": output, "common_final": common_final,
            "source_files": {key: str(path) for key, path in paths.items()},
            "source_sha256": expected}


def prompt_ablation_prompt(example, condition, spec):
    item = spec["conditions"][condition]
    body = spec["unified_body"] if item["strategy"] == "unified" else spec["routed_bodies"][example.dataset]
    choices = "\n".join(f"{chr(65+i)}. {choice}" for i, choice in enumerate(example.choices))
    return (f"Context:\n{example.context}\n\nQuestion: {example.question}\n\nChoices:\n{choices}\n\n"
            f"{body}\n\n{spec['output_instructions'][item['output']]}\n{spec['common_final']}")


def prompt_ablation_resume_admission(source, cfg, spec, protocol):
    """Read-only replay of the paused source; completed inference is never repeated."""
    import evaluate as scoring
    source = Path(source).resolve()
    manifest = json.loads((source / "manifest.json").read_text())
    state = json.loads((source / "status.json").read_text())
    if state["status"] != "interrupted_by_user" or state.get("owned_services_exited") is not True:
        raise ModelServiceError("Source is not a fully stopped user-interrupted attempt")
    if cfg != manifest["config"] or spec != json.loads((source / "prompt-spec.json").read_text()):
        raise ModelServiceError("Resume config or exact prompt text differs from source")
    if protocol != json.loads((source / "protocol.json").read_text()):
        raise ModelServiceError("Resume scientific protocol differs from source")
    for name, expected in manifest["code_hashes"].items():
        if sha((source / "snapshots" / name).read_bytes()) != expected:
            raise ModelServiceError(f"Source runtime snapshot changed: {name}")
        if name != "run.py" and sha((ROOT / name).read_bytes()) != expected:
            raise ModelServiceError(f"Shared scorer/model/config/task changed: {name}")
    for split, expected in manifest["data_hashes"].items():
        if sha((data_root(cfg) / f"{split}.jsonl").read_bytes()) != expected:
            raise ModelServiceError(f"Source data changed: {split}")
    if sha((Path(cfg["student"]["path"]) / "config.json").read_bytes()) != manifest["student_config_sha256"]:
        raise ModelServiceError("Student configuration changed")
    if sha((source / "protocol.json").read_bytes()) != manifest["protocol_sha256"]:
        raise ModelServiceError("Original scientific protocol changed")
    if sha((source / "prompt-spec.json").read_bytes()) != manifest["prompt_spec_sha256"]:
        raise ModelServiceError("Original prompt specification changed")
    receipt = json.loads((source / "user-pause-backup-receipt.json").read_text())
    digest = hashlib.sha256()
    with Path(receipt["archive"]).open("rb") as archived:
        while data := archived.read(1024 * 1024):
            digest.update(data)
    if digest.hexdigest() != receipt["archive_sha256"]:
        raise ModelServiceError("Paused source archive SHA differs")
    checkpoint = Path(state["stop_checkpoint"])
    old_index = json.loads((checkpoint / "calls-and-journals-index.json").read_text())
    retained_calls = {}
    incomplete = []
    for item in old_index["calls"]:
        path = source / item["file"]
        if sha(path.read_bytes()) != item["sha256"]:
            raise ModelServiceError(f"Paused call record changed: {path.name}")
        if item["status"] == "completed":
            retained_calls[str(path.resolve())] = item["sha256"]
        else:
            incomplete.append(item)
    source_journal_hashes = {}
    reusable = {}
    source_calls_seen = set()
    for split in ("validation", "hidden", "repeat_probe"):
        expected_split = "validation" if split == "repeat_probe" else split
        examples = {x.id: x for x in read_data(data_root(cfg) / f"{expected_split}.jsonl")}
        for key in spec["conditions"]:
            journal = source / split / key / "answers.journal.jsonl"
            ids = []
            if journal.exists():
                for line in journal.read_text().splitlines():
                    row = json.loads(line)
                    example = examples[row["id"]]
                    if row["id"] in ids or row["condition"] != key or row["error"] is not None:
                        raise ModelServiceError("Duplicate, mixed-condition or failed retained journal row")
                    if any(row[name] != getattr(example, name) for name in ("dataset", "context", "question", "choices", "gold")):
                        raise ModelServiceError("Retained public input or host gold differs")
                    call = row["student_calls"][0]
                    expected_request = scoring.student_request(cfg, prompt_ablation_prompt(example, key, spec))
                    record_path = Path(row["call_record"])
                    if str(record_path) not in retained_calls:
                        raise ModelServiceError("Journal row has no archived complete source API record")
                    record = json.loads(record_path.read_text())
                    if (record["status"] != "completed" or record["request"] != expected_request
                            or record["scored"] != row or record_path in source_calls_seen):
                        raise ModelServiceError("Retained request/response/journal provenance differs")
                    if record["request_sha256"] != sha(json.dumps(expected_request, ensure_ascii=False, sort_keys=True)):
                        raise ModelServiceError("Retained exact request SHA differs")
                    api = call["api"]
                    if (api["raw_response"] != record["raw_response"]
                            or row["final"] != record["raw_response"]["choices"][0]["message"]["content"]
                            or api["model"] != cfg["student"]["name"] or not api["usage"]
                            or not api["finish_reason"] or api["reasoning_present"]
                            or api["max_tokens"] != 4096 or api["context_limit"] != 8192
                            or api["thinking_requested"] is not False):
                        raise ModelServiceError("Retained API model/mode/usage contract differs")
                    if (row["strict_correct"] != (scoring.strict_answer(row["final"], example.choices) == example.gold)
                            or row["content_correct"] != (scoring.content_answer(row["final"], example.choices) == example.gold)):
                        raise ModelServiceError("Retained scoring differs from frozen scorer")
                    source_calls_seen.add(record_path)
                    ids.append(row["id"])
                source_journal_hashes[str(journal)] = sha(journal.read_bytes())
            reusable[f"{split}/{key}"] = ids
    count = sum(len(ids) for ids in reusable.values())
    if count != len(retained_calls) or count != state["completed_calls"] or count != receipt["complete_calls"]:
        raise ModelServiceError("Retained complete API/journal/status denominator does not reconcile")
    prior = float(state["elapsed_seconds"])
    if not 0 <= prior < protocol["deadline_seconds"]:
        raise ModelServiceError("Original active wall budget is already exhausted")
    return {"at": timestamp(), "source_run": str(source), "source_manifest_sha256": sha((source / "manifest.json").read_bytes()),
            "source_status_sha256": sha((source / "status.json").read_bytes()),
            "source_archive": receipt, "source_journal_sha256": source_journal_hashes,
            "retained_call_sha256": retained_calls, "reusable_ids": reusable,
            "retained_complete_calls": count, "interrupted_requests_retained": incomplete,
            "prior_active_seconds": prior, "remaining_active_seconds": protocol["deadline_seconds"] - prior,
            "remaining_effective_calls": protocol["total_model_calls"] - count,
            "restart_boundary": "User-requested service restart; exact requests/config/weights path unchanged; batching/numerical state may differ"}


def prompt_ablation(cfg, run_id, prepare_only=False, source_run=None):
    """2x2 prompt-policy ablation, full traces and durable per-response journals."""
    import random
    from concurrent.futures import ThreadPoolExecutor
    import evaluate as scoring
    check_data_version(cfg)
    spec = prompt_ablation_spec()
    records = {split: read_data(data_root(cfg) / f"{split}.jsonl") for split in ("validation", "hidden")}
    if [len(records[s]) for s in records] != [195, 3705]:
        raise ValueError("Expected the fixed195/3705 dataset")
    for split, examples in records.items():
        for example in examples:
            for condition in spec["conditions"]:
                prompt = prompt_ablation_prompt(example, condition, spec)
                if not all(choice in prompt for choice in example.choices):
                    raise ValueError("Public input or a choice was lost")
                if prompt.rstrip().endswith("ANSWER:") or "No explanations." in prompt or "No other text." in prompt:
                    raise ValueError("An uncontrolled original output instruction remains")
    protocol = {
        "version": "diagnostic-human-controlled-2x2-20261029",
        "claim": "Human-controlled prompt diagnostic; not new Teacher-authored scaffolds or a blind main result",
        "factors": {"strategy": "old unified instruction body vs new dataset-specific instruction bodies",
                   "output": "explicitly output analysis vs final-answer-only"},
        "primary_metric": "Content on raw model text using the existing frozen parser",
        "secondary_metrics": ["Strict on raw text", "format", "completion tokens", "length/cap events"],
        "normalization": "No Teacher-specific postprocessor; all four use identical frozen raw-text scoring",
        "controlled": ["same context/question/ordered choices", "same Choices shell and final ANSWER instruction",
            "no open ANSWER prefix", "same frozen2B weights", "thinking false",
            "temperature0", "max_tokens4096", "context8192", "one model call per item",
            "no Builder generation, no selection or within-run adaptation"],
        "condition_order": "seed291029 balanced Latin rotations per item, randomly ordered within each split",
        "workers": 4, "validation_n_per_cell": 195, "test_n_per_cell": 3705,
        "repeat_probe": {"condition": "U-D", "split": "validation", "n": 195, "extra_repetitions": 1},
        "total_model_calls": 15795, "deadline_seconds": 45000,
        "planned_contrasts": {
            "analysis_at_unified": {"U-A": 1, "U-D": -1},
            "analysis_at_routed": {"R-A": 1, "R-D": -1},
            "routing_at_analysis": {"R-A": 1, "U-A": -1},
            "routing_at_direct": {"R-D": 1, "U-D": -1},
            "analysis_main": {"U-A": .5, "U-D": -.5, "R-A": .5, "R-D": -.5},
            "routing_main": {"R-A": .5, "R-D": .5, "U-A": -.5, "U-D": -.5},
            "interaction": {"R-A": 1, "R-D": -1, "U-A": -1, "U-D": 1}},
        "bootstrap": "20000 paired resamples of source.group_id clusters within each dataset; four-dataset equal macro",
        "limitations": ["Dataset routing here means the selected policy text, not the mere if statement",
            "Historical old/new scores have other prompt-shell and postprocessor differences",
            "Existing development-test set has been observed; story overlap and Hi-ToM label conflicts retained",
            "Outputting analysis is an instruction intervention, not direct measurement of internal reasoning",
            "One fixed execution matrix, not repeated independent Builder construction"]}
    resume = prompt_ablation_resume_admission(run_path(source_run), cfg, spec, protocol) if source_run else None
    if prepare_only:
        return {"protocol": protocol, "spec": spec, "admission": "all15600 real public prompts constructed; no inference",
                "resume_admission": resume}
    directory = run_path(run_id)
    directory.mkdir()
    for name in ("snapshots", "calls", "validation", "hidden", "repeat_probe", "services"):
        (directory / name).mkdir()
    files = ("run.py", "evaluate.py", "models.py", "config.yaml", "TASK.md")
    hashes = {name: sha((ROOT / name).read_bytes()) for name in files}
    for name in files:
        shutil.copy2(ROOT / name, directory / "snapshots" / name)
    configuration = directory / "snapshots/effective-config.yaml"
    configuration.write_text(yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True))
    for key, path in spec["source_files"].items():
        shutil.copy2(path, directory / "snapshots" / f"{key}-teacher-scaffold.py")
    write_json(directory / "protocol.json", protocol)
    write_json(directory / "prompt-spec.json", spec)
    write_json(directory / "manifest.json", {
        "created_at": timestamp(), "code_hashes": hashes, "config": cfg, "request_protocol": PROTOCOL,
        "data_hashes": {split: sha((data_root(cfg) / f"{split}.jsonl").read_bytes()) for split in records},
        "student_config_sha256": sha((Path(cfg["student"]["path"]) / "config.json").read_bytes()),
        "prompt_spec_sha256": sha((directory / "prompt-spec.json").read_bytes()),
        "protocol_sha256": sha((directory / "protocol.json").read_bytes()),
        "authorship": "Codex-controlled diagnostic instruction recombination, no model-authored candidate claim"})
    write_rows(directory / "prompt-examples.jsonl", [
        {"id": next(x for x in records["validation"] if x.dataset == dataset).id,
         "dataset": dataset, "condition": condition,
         "request": scoring.student_request(cfg, prompt_ablation_prompt(
             next(x for x in records["validation"] if x.dataset == dataset), condition, spec))}
        for dataset in spec["routed_bodies"] for condition in spec["conditions"]])
    inherited_ids = {key: set(ids) for key, ids in (resume["reusable_ids"].items() if resume else [])}
    if resume:
        source = Path(resume["source_run"])
        write_json(directory / "resume-admission.json", resume)
        new_manifest = json.loads((directory / "manifest.json").read_text())
        new_manifest.update(source_run=str(source), source_manifest_sha256=resume["source_manifest_sha256"],
                            inherited_complete_calls=resume["retained_complete_calls"],
                            resume_admission_sha256=sha((directory / "resume-admission.json").read_bytes()),
                            prior_active_seconds=resume["prior_active_seconds"],
                            remaining_active_seconds=resume["remaining_active_seconds"],
                            restart_boundary=resume["restart_boundary"])
        write_json(directory / "manifest.json", new_manifest)
        shutil.copy2(source / "status.json", directory / "snapshots/source-status.json")
        shutil.copy2(source / "manifest.json", directory / "snapshots/source-manifest.json")
        shutil.copy2(source / "snapshots/run.py", directory / "snapshots/source-run.py")
        for split in ("validation", "hidden", "repeat_probe"):
            for key in spec["conditions"]:
                journal = source / split / key / "answers.journal.jsonl"
                if not journal.exists():
                    continue
                target = directory / split / key
                target.mkdir(exist_ok=True)
                shutil.copy2(journal, target / journal.name)
                for line in journal.read_text().splitlines():
                    row = json.loads(line)
                    origin = Path(row["call_record"])
                    (directory / "calls" / origin.name).symlink_to(origin)
    state = {"status": "queued", "stage": "waiting_for_gpu", "pid": os.getpid(), "started_at": timestamp(),
             "completed_calls": 0, "planned_calls": protocol["total_model_calls"],
             "conditions": {key: {"validation": 0, "hidden": 0, "caps": 0} for key in spec["conditions"]},
             "repeat_probe_completed": 0}
    if resume:
        state.update(source_run=resume["source_run"], inherited_complete_calls=resume["retained_complete_calls"],
                     resumed_at=timestamp(), completed_calls=resume["retained_complete_calls"])
        for split in ("validation", "hidden", "repeat_probe"):
            for key in spec["conditions"]:
                journal = directory / split / key / "answers.journal.jsonl"
                if journal.exists():
                    rows = [json.loads(line) for line in journal.read_text().splitlines()]
                    if split == "repeat_probe":
                        state["repeat_probe_completed"] += len(rows)
                    else:
                        state["conditions"][key][split] = len(rows)
                    state["conditions"][key]["caps"] += sum(row["student_calls"][0]["api"]["output_limit_hit"] for row in rows)
    guard = threading.Lock()
    stopped = threading.Event()
    service_admitted = False
    recorded_data_hashes = {split: sha((data_root(cfg) / f"{split}.jsonl").read_bytes()) for split in records}
    student_model_hash = sha((Path(cfg["student"]["path"]) / "config.json").read_bytes())
    started = time.monotonic()
    prior_active_seconds = resume["prior_active_seconds"] if resume else 0
    deadline = started + protocol["deadline_seconds"] - prior_active_seconds
    def save():
        temp = directory / "status.json.tmp"
        write_json(temp, {**state, "elapsed_seconds": prior_active_seconds + time.monotonic() - started,
                          "segment_elapsed_seconds": time.monotonic() - started})
        temp.replace(directory / "status.json")
    def verify():
        for name, expected in hashes.items():
            if sha((ROOT / name).read_bytes()) != expected:
                raise ModelServiceError(f"Ablation runtime changed: {name}")
        for key, expected in spec["source_sha256"].items():
            if sha(Path(spec["source_files"][key]).read_bytes()) != expected:
                raise ModelServiceError(f"Original Teacher source changed: {key}")
        for split, expected in recorded_data_hashes.items():
            if sha((data_root(cfg) / f"{split}.jsonl").read_bytes()) != expected:
                raise ModelServiceError(f"Ablation input data changed: {split}")
        if sha((Path(cfg["student"]["path"]) / "config.json").read_bytes()) != student_model_hash:
            raise ModelServiceError("Student model config changed")
    def execute(example, condition, split, repeat=False):
        if stopped.is_set():
            return None
        inherited_key = ("repeat_probe" if repeat else split) + "/" + condition
        if example.id in inherited_ids.get(inherited_key, set()):
            return None
        if time.monotonic() >= deadline:
            stopped.set()
            raise TimeoutError("Declared ablation deadline exhausted")
        begin = time.monotonic()
        prompt = prompt_ablation_prompt(example, condition, spec)
        request = scoring.student_request(cfg, prompt)
        call_id = f"{split}-{'repeat-' if repeat else ''}{example.id}-{condition}"
        call_path = directory / "calls" / f"{call_id}.json"
        original = {"id": example.id, "dataset": example.dataset, "condition": condition, "split": split,
                    "repeat": repeat, "request_sent_at": timestamp(), "request": request,
                    "request_sha256": sha(json.dumps(request, ensure_ascii=False, sort_keys=True)), "status": "requested"}
        if call_path.exists() or call_path.is_symlink():
            raise ModelServiceError("Refusing to overwrite an existing inference attempt")
        if resume:
            interrupted_origin = Path(resume["source_run"]) / "calls" / call_path.name
            if interrupted_origin.exists():
                interrupted = json.loads(interrupted_origin.read_text())
                if interrupted["status"] == "completed" or interrupted["request"] != request:
                    raise ModelServiceError("Source pending request is complete or has a different payload")
                original["prior_user_interrupted_request"] = str(interrupted_origin)
                original["prior_user_interrupted_request_sha256"] = sha(interrupted_origin.read_bytes())
        write_json(call_path, original)  # Durable before network dispatch.
        try:
            reply = scoring.call_model(cfg, "student", prompt, preserve_raw=True)
            api = reply.metadata
            original["observed_raw_response"] = api.get("raw_response")
            if (api["model"] != cfg["student"]["name"] or not api["usage"] or not api["finish_reason"]
                    or api["reasoning_present"] or api["thinking_requested"] is not False
                    or api["max_tokens"] != 4096 or api["context_limit"] != 8192
                    or api["usage"]["completion_tokens"] > 4096):
                raise ModelServiceError("Ablation model/mode/usage contract failed")
            final = str(reply)
            strict, content = scoring.strict_answer(final, example.choices), scoring.content_answer(final, example.choices)
            row = {"id": example.id, **example.public(), "gold": example.gold,
                   "condition": condition, "split": split, "repeat": repeat, "final": final,
                   "answer_path": "human_controlled_prompt", "student_final_choice": content,
                   "scaffold_final_choice": content, "strict_predicted": strict, "content_predicted": content,
                   "strict_correct": strict == example.gold, "content_correct": content == example.gold,
                   "format_ok": strict is not None, "last_student_strict": strict == example.gold,
                   "last_student_content": content == example.gold, "last_student_format": strict is not None,
                   "student_calls": [{"prompt": prompt, "response": final, "error": None, "api": api,
                                      "seconds": time.monotonic() - begin}],
                   "scaffold_exceptions": [], "error": None, "seconds": time.monotonic() - begin,
                   "call_record": str(call_path)}
            write_json(call_path, {**original, "status": "completed", "response_at": timestamp(),
                                  "raw_response": api["raw_response"], "scored": row})
            with guard:
                dest = directory / ("repeat_probe" if repeat else split) / condition
                dest.mkdir(exist_ok=True)
                with (dest / "answers.journal.jsonl").open("a") as journal:
                    journal.write(json.dumps(row, ensure_ascii=False) + "\n")
                    journal.flush()
                    os.fsync(journal.fileno())
                state["completed_calls"] += 1
                if repeat:
                    state["repeat_probe_completed"] += 1
                else:
                    state["conditions"][condition][split] += 1
                if api["output_limit_hit"]:
                    state["conditions"][condition]["caps"] += 1
                    alert = {"event": "output_cap", "id": example.id, "dataset": example.dataset,
                             "condition": condition, "split": split, "call_record": str(call_path),
                             "model": api["model"], "max_tokens": 4096, "usage": api["usage"],
                             "finish_reason": api["finish_reason"], "loop_status": "not_established"}
                    with (directory / "budget_alerts.jsonl").open("a") as out:
                        out.write(json.dumps(alert) + "\n")
                    print(json.dumps(alert), flush=True)
                save()
            return row
        except BaseException as exc:
            stopped.set()
            write_json(call_path, {**original, "status": "failed", "error": f"{type(exc).__name__}: {exc}",
                                  "traceback": traceback.format_exc()})
            raise
    services = ModelServices(cfg, configuration, directory / "services")
    save()
    try:
        with (ROOT / ".gpu.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            verify()
            if services.owned_pids():
                raise ModelServiceError("Existing model service found; refusing to take over another attempt")
            service_admitted = True
            state.update(status="running", stage="loading_student")
            save()
            services.use("student", deadline)
            keys = list(spec["conditions"])
            rng = random.Random(291029)
            for split in ("validation", "hidden"):
                verify()
                state.update(stage=split)
                save()
                examples = list(records[split])
                rng.shuffle(examples)
                schedules = []
                for index, example in enumerate(examples):
                    shift = index % 4
                    order = keys[shift:] + keys[:shift]
                    if (index // 4) % 2:
                        order = list(reversed(order))
                    schedules.append((example, order))
                def block(job):
                    example, order = job
                    for condition in order:
                        if stopped.is_set():
                            break
                        if example.id not in inherited_ids.get(split + "/" + condition, set()):
                            execute(example, condition, split)
                with ThreadPoolExecutor(max_workers=cfg["workers"]) as pool:
                    for _ in pool.map(block, schedules):
                        pass
                for key in keys:
                    dest = directory / split / key
                    rows = [json.loads(line) for line in (dest / "answers.journal.jsonl").read_text().splitlines()]
                    if len(rows) != len(examples) or {x["id"] for x in rows} != {x.id for x in examples}:
                        raise ModelServiceError("Incomplete fixed ablation denominator")
                    report = {"summary": scoring.summarize(rows), "predictions": sorted(rows, key=lambda x: x["id"])}
                    check_answering_run(report["summary"])
                    save_report(dest, report)
                print(f"Ablation {split} completed: {4*len(examples)} calls", flush=True)
            state.update(stage="repeat_probe")
            save()
            examples = list(records["validation"])
            rng.shuffle(examples)
            with ThreadPoolExecutor(max_workers=cfg["workers"]) as pool:
                rows = list(pool.map(lambda x: execute(x, "U-D", "validation", True), examples))
            repeat_journal = directory / "repeat_probe/U-D/answers.journal.jsonl"
            rows = [json.loads(line) for line in repeat_journal.read_text().splitlines()]
            if len(rows) != 195 or {row["id"] for row in rows} != {x.id for x in examples}:
                raise ModelServiceError("Repeat probe incomplete")
            save_report(directory / "repeat_probe/U-D", {"summary": scoring.summarize(rows), "predictions": rows})
            verify()
        state.update(status="completed", stage="finished", finished_at=timestamp())
    except BaseException as exc:
        stopped.set()
        state.update(status="interrupted_by_user" if isinstance(exc, KeyboardInterrupt) else "failed",
                     error=f"{type(exc).__name__}: {exc}", finished_at=timestamp())
        write_json(directory / "host-error.json", {"error": state["error"], "traceback": traceback.format_exc()})
        raise
    finally:
        if service_admitted:
            services.close()
        state["owned_services_exited"] = not services.owned_pids()
        save()
    return directory


def frozen_test_budget_resume_admission(cfg, source_run, admission_directory):
    """Verify the approved budget extension using actual scaffold results, including zeros."""
    import evaluate as scoring
    previous=run_path(source_run);state=json.loads((previous/'status.json').read_text())
    manifest=json.loads((previous/'manifest.json').read_text());admission=Path(admission_directory)
    if not admission.is_absolute():admission=ROOT/admission
    info=json.loads((admission/'recovery-admission.json').read_text())
    memory_recovery=info.get('kind')=='authorized_gpu_memory_recovery'
    if info.get('kind') not in ('approved_budget_extension','authorized_gpu_memory_recovery') or info.get('source_run')!=source_run or info.get('model_calls')!=0 or info.get('active_seconds')!=0:
        raise ValueError('Only the explicitly approved14400-second missing-only extension is admitted')
    if memory_recovery:
        failed=json.loads((previous/'startup-failure-audit.json').read_text())
        if info.get('student_gpu_memory_override')!=0.80 or info.get('additional_active_seconds')!=0 or failed['new_answering_requests']!=0 or failed['new_predictions']!=0 or manifest['total_active_seconds']!=14400:
            raise ValueError('Authorized memory-only recovery must preserve all results and remaining budget')
    elif info.get('additional_active_seconds')!=14400:
        raise ValueError('Unapproved additional active budget')
    compatible_failure=state.get('error','').startswith('ModelServiceError: student 启动失败') if memory_recovery else state.get('error')=='RuntimeError: validation worker timed out'
    if state['status']!='failed' or not compatible_failure or not state.get('owned_services_exited') or manifest['config']!=cfg or state['current_condition']!='qwen_scaffold':
        raise ValueError('Budget-extension source is not the stopped frozen scaffold segment')
    backup=json.loads((ROOT/'runs'/(source_run+'-failure-backup.json')).read_text());archive=Path(backup['archive'])
    if sha(archive.read_bytes())!=backup['sha256']:raise ValueError('Preserved source archive changed')
    recorded=json.loads((archive.parent/'receipt.json').read_text())['files']
    for file in previous.rglob('*'):
        if file.is_file() and not file.is_symlink() and file.name!='monitor-state.json' and sha(file.read_bytes())!=recorded.get(str(file.relative_to(ROOT))):
            raise ValueError('Budget source differs from preserved archive')
    examples={x.id:x for x in read_data(previous/'snapshots/hidden.jsonl')}
    roles={'qwen27_direct':'qwen_api','deepseek_direct':'deepseek','qwen_direct':'teacher','student_direct':'student'}
    def verify(row,role,direct=True):
        x=examples[row['id']]
        if any(row[k]!=getattr(x,k) for k in ('dataset','context','question','choices','gold')):raise ValueError('Inherited input changed')
        if direct and (row['error'] is not None or len(row['student_calls'])!=1):raise ValueError('Invalid completed direct result')
        if row['error'] is not None and (not row.get('scaffold_exceptions') or row['error'].split(':',1)[0] not in {e['type'] for e in row['scaffold_exceptions']}):raise ValueError('Unverified scaffold error')
        for call in row['student_calls']:
            api=call['api'];file=Path(api['call_record']);record=json.loads(file.read_text());raw=record['raw_response'];prompt=scoring.vanilla_prompt(x.public()) if direct else call['prompt']
            if sha(file.read_bytes())!=recorded.get(str(file.resolve().relative_to(ROOT))):raise ValueError('Actual API source changed')
            if call.get('error') or record['status']!='completed' or record['request']!=scoring.direct_request(cfg,role,prompt) or call['prompt']!=prompt:raise ValueError('Inherited request/mode failure')
            if call['response']!=(raw['choices'][0]['message'].get('content') or '') or (direct and row['final']!=call['response']):raise ValueError('Inherited response changed')
            if api['usage']!=raw['usage'] or api['response_id']!=raw['id'] or api['reasoning_present'] or api['thinking_requested'] or not api['finish_reason']:raise ValueError('Inherited usage/mode failure')
        for metric,parser in [('strict',scoring.strict_answer),('content',scoring.content_answer)]:
            if row[metric+'_correct']!=(parser(row['final'],x.choices)==x.gold and row['error'] is None):raise ValueError('Inherited original scoring changed')
    completed={}
    for key,item in state['conditions'].items():
        if key=='qwen_scaffold':continue
        if item['status']=='pending':continue
        if item['status']!='completed' or key not in roles:raise ValueError('Unexpected started source condition')
        folder=previous/key;rows=[json.loads(x) for x in (folder/'answers.journal.jsonl').read_text().splitlines()]
        if len(rows)!=3705 or {x['id'] for x in rows}!=set(examples):raise ValueError('Completed source denominator changed')
        for row in rows:verify(row,roles[key])
        summary=json.loads((folder/'summary.json').read_text())
        if summary!=item['summary']:raise ValueError('Completed source summary changed')
        completed[key]={'source_directory':str(folder),'summary':summary,'predictions_sha256':sha((folder/'predictions.jsonl').read_bytes()),'journal_sha256':sha((folder/'answers.journal.jsonl').read_bytes())}
    journal=previous/'qwen_scaffold/answers.journal.jsonl';lines=journal.read_bytes().splitlines(keepends=True);good={};candidate_errors=0
    source=(previous/'candidates/qwen_scaffold.py').read_text()
    if sha(source)!=manifest['candidate_hashes']['qwen_scaffold']:raise ValueError('Frozen candidate changed')
    for line in lines:
        row=json.loads(line);verify(row,'student',False)
        if row['id'] in good:raise ValueError('Duplicate completed prediction')
        calls=iter(row['student_calls']);consumed=[]
        def replay(prompt):
            call=next(calls);consumed.append(call)
            if prompt!=call['prompt']:raise ValueError('Frozen candidate request replay differs')
            return call['response']
        final='';error=None
        try:final=scoring.load_answer(source)(examples[row['id']].public(),replay)
        except Exception as exc:error=f'{type(exc).__name__}: {exc}'
        if error!=row['error'] or final!=row['final'] or len(consumed)!=len(row['student_calls']):raise ValueError('Frozen candidate output replay differs')
        candidate_errors+=row['error'] is not None;good[row['id']]=row
    if len(good)!=2934 or candidate_errors!=11:raise ValueError('Approved inherited scaffold scope differs')
    proof={'source_run':source_run,'source_manifest_sha256':sha((previous/'manifest.json').read_bytes()),'source_journal_sha256':sha(journal.read_bytes()),'source_archive_sha256':backup['sha256'],
           'partial_condition':'qwen_scaffold','partial_is_scaffold':True,'role':'student','completed_conditions':completed,'original_successes':len(good),'inherited_candidate_error_rows':candidate_errors,
           'source_error_rows_retained_separately':candidate_errors,'recovery_admission':str(admission),'recovery_admission_sha256':sha((admission/'recovery-admission.json').read_bytes()),
           'recovery_successes':0,'recovery_active_seconds':0,'initial_successes':len(good),'remaining_questions':3705-len(good),'success_prefix_sha256':sha(b''.join(lines)),
           'original_request_response_usage_scores_verified':len(good)+3705*len(completed),'frozen_scaffold_actual_prompt_and_output_replays':len(good),
           'additional_active_seconds':0.0 if memory_recovery else 14400.0,
           'budget_extension_authorization':manifest['budget_extension'] if memory_recovery else info,
           'student_gpu_memory_override':0.80 if memory_recovery else None,
           'service_configuration_authorization':info if memory_recovery else None}
    return proof,good,b''.join(lines)


def frozen_test_save_resumed_scaffold(data_file,destination):
    """Merge real scaffold journal rows with the unchanged evaluator summary, including zeros."""
    import evaluate as scoring
    rows=[json.loads(x) for x in (destination/'answers.journal.jsonl').read_text().splitlines()]
    byid={x['id']:x for x in rows};examples=read_data(data_file)
    if len(rows)!=len(byid) or set(byid)!={x.id for x in examples}:raise ValueError('Incomplete merged scaffold denominator')
    ordered=[byid[x.id] for x in examples]
    for row in ordered:
        if any(c.get('error') for c in row['student_calls']):raise ValueError('Cannot merge an API failure as a model zero')
    summary=scoring.summarize(ordered);save_report(destination,{'summary':summary,'predictions':ordered})
    return summary


def frozen_test_completed_admission(cfg, source_run, admission_directory):
    """Admit five complete real conditions after the host guard rejection, without inference."""
    import evaluate as scoring
    previous=run_path(source_run);state=json.loads((previous/'status.json').read_text());manifest=json.loads((previous/'manifest.json').read_text())
    admission=Path(admission_directory)
    if not admission.is_absolute():admission=ROOT/admission
    info=json.loads((admission/'recovery-admission.json').read_text())
    if info.get('kind')!='completed_conditions_no_time_limit' or info.get('source_run')!=source_run or info.get('no_total_time_limit') is not True or info.get('model_calls')!=0 or info.get('active_seconds')!=0:
        raise ValueError('Completed-only recovery requires the explicit user authorization')
    expected_error='ValueError: answering run has API/execution, thinking-mode, or usage-record failures; inspect raw predictions'
    if state['status']!='failed' or state.get('error')!=expected_error or not state.get('owned_services_exited') or manifest['config']!=cfg:
        raise ValueError('Unexpected completed-condition recovery source')
    backup=json.loads((ROOT/'runs'/(source_run+'-failure-backup.json')).read_text());archive=Path(backup['archive'])
    if sha(archive.read_bytes())!=backup['sha256']:raise ValueError('Preserved source archive changed')
    recorded=json.loads((archive.parent/'receipt.json').read_text())['files']
    for file in previous.rglob('*'):
        if file.is_file() and not file.is_symlink() and file.name!='monitor-state.json' and sha(file.read_bytes())!=recorded.get(str(file.relative_to(ROOT))):
            raise ValueError('Completed source evidence changed')
    review_file=previous/'complete-scaffold-record-audit.json';review=json.loads(review_file.read_text())
    if review['status']!='verified_complete_records_parent_failed_guard' or review['n']!=3705 or review['api_mode_usage_faults']!=0 or review['candidate_execution_error_zero_rows']!=11:
        raise ValueError('Complete scaffold record audit is incompatible')
    examples=read_data(previous/'snapshots/hidden.jsonl');src={x.id:x for x in examples}
    roles={'qwen27_direct':'qwen_api','deepseek_direct':'deepseek','qwen_direct':'teacher','student_direct':'student','qwen_scaffold':'student'}
    completed={};verified=0;response_ids=set()
    for key,role in roles.items():
        folder=previous/key;rows=[json.loads(x) for x in (folder/'answers.journal.jsonl').read_text().splitlines()]
        if len(rows)!=3705 or {x['id'] for x in rows}!=set(src):raise ValueError('Completed denominator changed')
        for row in rows:
            x=src[row['id']]
            if any(row[k]!=getattr(x,k) for k in ('dataset','context','question','choices','gold')):raise ValueError('Inherited original input changed')
            if len(row['student_calls'])!=1:raise ValueError('Unexpected source call count')
            if row['error'] is not None and (key!='qwen_scaffold' or row['error']!='IndexError: list index out of range' or not row.get('scaffold_exceptions')):raise ValueError('Unexpected source error')
            for call in row['student_calls']:
                api=call['api'];file=Path(api['call_record']);record=json.loads(file.read_text());raw=record['raw_response']
                prompt=call['prompt'] if key=='qwen_scaffold' else scoring.vanilla_prompt(x.public())
                if sha(file.read_bytes())!=recorded.get(str(file.resolve().relative_to(ROOT))):raise ValueError('Actual API source changed')
                if call.get('error') or record['status']!='completed' or call['prompt']!=prompt or record['request']!=scoring.direct_request(cfg,role,prompt):raise ValueError('Original request differs')
                if call['response']!=(raw['choices'][0]['message'].get('content') or '') or (key!='qwen_scaffold' and row['final']!=call['response']):raise ValueError('Original response differs')
                if api['usage']!=raw['usage'] or api['response_id']!=raw['id'] or api['reasoning_present'] or api['thinking_requested'] or not api['finish_reason']:raise ValueError('Actual mode/usage failure')
                if raw['id'] in response_ids:raise ValueError('Repeated successful response ID')
                response_ids.add(raw['id'])
            for metric,parser in [('strict',scoring.strict_answer),('content',scoring.content_answer)]:
                if row[metric+'_correct']!=(parser(row['final'],x.choices)==x.gold and row['error'] is None):raise ValueError('Original scoring differs')
        summary=json.loads((folder/'summary.json').read_text())
        if key=='qwen_scaffold':
            byid={x['id']:x for x in rows}
            if summary!=scoring.summarize([byid[x.id] for x in examples]):raise ValueError('Scaffold summary differs from original evaluator')
            check_frozen_test_answering_run(summary,folder,True)
        elif state['conditions'][key]['status']!='completed' or state['conditions'][key]['summary']!=summary:
            raise ValueError('Completed direct condition changed')
        completed[key]={'source_directory':str(folder),'summary':summary,'predictions_sha256':sha((folder/'predictions.jsonl').read_bytes()),'journal_sha256':sha((folder/'answers.journal.jsonl').read_bytes()),
                        'source_parent_status':state['status'],'source_condition_status':state['conditions'][key]['status'],'accepted_via':str(review_file) if key=='qwen_scaffold' else 'completed_direct'}
        verified+=len(rows)
    if any(state['conditions'][key]['status']!='pending' for key in ('qwen27_scaffold','deepseek_scaffold')):raise ValueError('Pending conditions already started')
    proof={'source_run':source_run,'source_manifest_sha256':sha((previous/'manifest.json').read_bytes()),'source_archive_sha256':backup['sha256'],
           'completed_conditions_only':True,'completed_conditions':completed,'partial_condition':None,'role':'student','original_successes':verified,'initial_successes':verified,
           'retained_candidate_execution_zero_rows':11,'source_error_rows_retained_separately':11,'recovery_successes':0,'recovery_active_seconds':0,'additional_active_seconds':0,
           'recovery_admission':str(admission),'recovery_admission_sha256':sha((admission/'recovery-admission.json').read_bytes()),'no_total_time_limit':True,
           'budget_extension_authorization':info,'student_gpu_memory_override':0.80,'service_configuration_authorization':manifest['service_configuration_authorization'],
           'complete_scaffold_audit':str(review_file),'complete_scaffold_audit_sha256':sha(review_file.read_bytes()),'original_request_response_usage_scores_verified':verified}
    return proof,{},b''


def frozen_test_paused_scaffold_admission(cfg, source_run, admission_directory):
    """Verify paused scaffold results, including zero-call returns, without new inference."""
    import base64
    import evaluate as scoring
    previous=run_path(source_run);state=json.loads((previous/'status.json').read_text());manifest=json.loads((previous/'manifest.json').read_text())
    admission=Path(admission_directory)
    if not admission.is_absolute():admission=ROOT/admission
    info=json.loads((admission/'recovery-admission.json').read_text())
    if info.get('kind')!='paused_scaffold_no_time_limit' or info.get('source_run')!=source_run or info.get('no_total_time_limit') is not True or info.get('model_calls')!=0 or info.get('active_seconds')!=0:
        raise ValueError('Paused scaffold recovery requires explicit missing-only authorization')
    partial=info['partial_condition']
    if state['status']!='interrupted_by_user' or not state.get('owned_services_exited') or state['current_condition']!=partial or manifest['config']!=cfg or not manifest.get('no_total_time_limit') or manifest['total_active_seconds'] is not None:
        raise ValueError('Source is not a stopped compatible paused scaffold run')
    if partial!='qwen27_scaffold' or state['conditions']['deepseek_scaffold']['status']!='pending' or info.get('student_gpu_memory_override')!=0.80:
        raise ValueError('Unexpected paused scaffold scope or service configuration')
    parent=Path('/proc')/str(state['pid'])
    if parent.exists():
        fields=(parent/'stat').read_text().rsplit(')',1)[1].split()
        if int(fields[19])==state['proc_start_ticks'] and fields[0]!='Z':raise ValueError('Source parent still alive')
    backup_file=previous/'user-pause-backup-receipt.json';backup=json.loads(backup_file.read_text());archive=Path(backup['archive'])
    def file_sha(file):
        h=hashlib.sha256()
        with file.open('rb') as stream:
            for block in iter(lambda:stream.read(8*1024*1024),b''):h.update(block)
        return h.hexdigest()
    if file_sha(archive)!=backup['sha256']:raise ValueError('Paused archive changed')
    recorded=json.loads((archive.parent/'receipt.json').read_text())['files']
    for file in previous.rglob('*'):
        if file.is_file() and not file.is_symlink() and file!=backup_file and file.name!='monitor-state.json' and file_sha(file)!=recorded.get(str(file.relative_to(ROOT))):
            raise ValueError('Paused source evidence differs from preserved archive')
    examples=read_data(previous/'snapshots/hidden.jsonl');src={x.id:x for x in examples};response_ids=set();verified=0;replays=0;candidate_zeros=0
    roles={'qwen27_direct':'qwen_api','deepseek_direct':'deepseek','qwen_direct':'teacher','student_direct':'student','qwen_scaffold':'student'}
    def verify(row,key,role):
        nonlocal verified,replays,candidate_zeros
        x=src[row['id']];direct=key.endswith('_direct')
        if any(row[k]!=getattr(x,k) for k in ('dataset','context','question','choices','gold')):raise ValueError('Original input changed')
        if direct and (row['error'] is not None or len(row['student_calls'])!=1):raise ValueError('Invalid completed direct result')
        if row['error'] is not None:
            if key!='qwen_scaffold' or row['error']!='IndexError: list index out of range' or not row.get('scaffold_exceptions'):raise ValueError('Unexpected source candidate error')
            candidate_zeros+=1
        for call in row['student_calls']:
            api=call['api'];file=Path(api['call_record']);record=json.loads(file.read_text());raw=record['raw_response']
            prompt=scoring.vanilla_prompt(x.public()) if direct else call['prompt']
            if file_sha(file)!=recorded.get(str(file.resolve().relative_to(ROOT))):raise ValueError('Actual API source changed')
            if call.get('error') or record['status']!='completed' or call['prompt']!=prompt or record['request']!=scoring.direct_request(cfg,role,prompt):raise ValueError('Original request or API status differs')
            if call['response']!=(raw['choices'][0]['message'].get('content') or '') or (direct and row['final']!=call['response']):raise ValueError('Original response differs')
            if api['usage']!=raw['usage'] or api['response_id']!=raw['id'] or api['reasoning_present'] or api['thinking_requested'] or not api['finish_reason'] or raw['choices'][0]['message'].get('reasoning_content'):raise ValueError('Actual mode/usage failure')
            if 'raw_body_base64' in record:
                body=base64.b64decode(record['raw_body_base64'])
                if sha(body)!=record['raw_body_sha256'] or json.loads(body)!=raw:raise ValueError('Lossless raw body differs')
            if raw['id'] in response_ids:raise ValueError('Repeated successful response ID')
            response_ids.add(raw['id'])
        for metric,parser in [('strict',scoring.strict_answer),('content',scoring.content_answer)]:
            if row[metric+'_correct']!=(parser(row['final'],x.choices)==x.gold and row['error'] is None):raise ValueError('Original scoring differs')
        if not direct:
            source=(previous/'candidates'/(key+'.py')).read_text()
            if sha(source)!=manifest['candidate_hashes'][key]:raise ValueError('Frozen candidate changed')
            calls=iter(row['student_calls']);consumed=[]
            def replay(prompt):
                call=next(calls);consumed.append(call)
                if prompt!=call['prompt']:raise ValueError('Actual frozen prompt replay differs')
                return call['response']
            final='';error=None
            try:final=scoring.load_answer(source)(x.public(),replay)
            except Exception as exc:error=f'{type(exc).__name__}: {exc}'
            if error!=row['error'] or final!=row['final'] or len(consumed)!=len(row['student_calls']):raise ValueError('Actual frozen output replay differs')
            replays+=1
        verified+=1
    completed={}
    for key,role in roles.items():
        item=state['conditions'][key];folder=previous/key;rows=[json.loads(x) for x in (folder/'answers.journal.jsonl').read_text().splitlines()]
        if item['status']!='completed' or len(rows)!=3705 or {x['id'] for x in rows}!=set(src):raise ValueError('Completed cache denominator differs')
        for row in rows:verify(row,key,role)
        summary=json.loads((folder/'summary.json').read_text())
        if summary!=item['summary']:raise ValueError('Completed cache summary changed')
        if key=='qwen_scaffold':
            byid={x['id']:x for x in rows}
            if summary!=scoring.summarize([byid[x.id] for x in examples]):raise ValueError('Original scaffold summary differs')
        completed[key]={'source_directory':str(folder),'summary':summary,'predictions_sha256':file_sha(folder/'predictions.jsonl'),'journal_sha256':file_sha(folder/'answers.journal.jsonl')}
    journal=previous/partial/'answers.journal.jsonl';prefix=journal.read_bytes();good={}
    for line in prefix.splitlines():
        row=json.loads(line)
        if row['id'] in good:raise ValueError('Duplicate paused prediction')
        verify(row,partial,'student');good[row['id']]=row
    if len(good)!=info['original_successes'] or 3705-len(good)!=info['remaining_questions'] or verified!=info['logical_completed_predictions'] or candidate_zeros!=11:
        raise ValueError('Authorized completed/missing scope differs')
    audit=json.loads((previous/'user-pause-audit.json').read_text())
    for entry in audit['conditions'][partial]['unfinished_attempts']:
        file=ROOT/entry['path'];record=json.loads(file.read_text())
        if file_sha(file)!=entry['sha256'] or record['status']!='requested' or record.get('raw_response') is not None:raise ValueError('Unfinished pause attempt changed')
    proof={'source_run':source_run,'source_manifest_sha256':file_sha(previous/'manifest.json'),'source_journal_sha256':file_sha(journal),'source_archive_sha256':backup['sha256'],
           'partial_condition':partial,'partial_is_scaffold':True,'role':'student','completed_conditions':completed,'original_successes':len(good),'initial_successes':len(good),
           'source_error_rows_retained_separately':0,'retained_candidate_execution_zero_rows':candidate_zeros,'recovery_successes':0,'recovery_active_seconds':0,'additional_active_seconds':0,
           'remaining_questions':3705-len(good),'success_prefix_sha256':sha(prefix),'original_request_response_usage_scores_verified':verified,'frozen_scaffold_actual_prompt_and_output_replays':replays,
           'partial_actual_student_calls':sum(len(x['student_calls']) for x in good.values()),'partial_zero_call_rows':sum(not x['student_calls'] for x in good.values()),
           'unfinished_attempts_preserved':len(audit['conditions'][partial]['unfinished_attempts']),'recovery_admission':str(admission),'recovery_admission_sha256':file_sha(admission/'recovery-admission.json'),
           'no_total_time_limit':True,'budget_extension_authorization':manifest.get('budget_extension'),'student_gpu_memory_override':0.80,'service_configuration_authorization':manifest['service_configuration_authorization']}
    return proof,good,prefix


def frozen_test_resume_admission(cfg, source_run, admission_directory):
    """Verify completed direct conditions and one partial direct condition, without inference."""
    import evaluate as scoring
    admission=Path(admission_directory)
    if not admission.is_absolute():admission=ROOT/admission
    if json.loads((admission/'recovery-admission.json').read_text()).get('kind')=='paused_scaffold_no_time_limit':
        return frozen_test_paused_scaffold_admission(cfg,source_run,admission_directory)
    if json.loads((admission/'recovery-admission.json').read_text()).get('kind')=='completed_conditions_no_time_limit':
        return frozen_test_completed_admission(cfg,source_run,admission_directory)
    if json.loads((admission/'recovery-admission.json').read_text()).get('kind') in ('approved_budget_extension','authorized_gpu_memory_recovery'):
        return frozen_test_budget_resume_admission(cfg,source_run,admission_directory)
    previous=run_path(source_run);state=json.loads((previous/'status.json').read_text());manifest=json.loads((previous/'manifest.json').read_text())
    paused=state['status']=='interrupted_by_user'
    if state['status'] not in ('failed','interrupted_by_user') or not state.get('owned_services_exited') or manifest['config']!=cfg:
        raise ValueError('Resume source is not a stopped compatible failed attempt')
    partial=state['current_condition'];roles={'qwen27_direct':'qwen_api','deepseek_direct':'deepseek','qwen_direct':'teacher','student_direct':'student'}
    if partial not in roles or (not paused and roles[partial] in ('teacher','student')):raise ValueError('Only user-paused local direct or explicitly recovered remote direct conditions are admitted')
    role=roles[partial]
    if any(v['status'] not in ('pending','completed') for k,v in state['conditions'].items() if k!=partial):
        raise ValueError('Multiple incomplete started conditions are not supported')
    backup=previous/'user-pause-backup-receipt.json' if paused else ROOT/'runs'/(source_run+'-failure-backup.json')
    if not backup.exists():backup=ROOT/'runs/frozen-test-billing-block-backup-20261103-01.json'
    archived=json.loads(backup.read_text());archive=Path(archived['archive'])
    if sha(archive.read_bytes())!=archived['sha256']:raise ValueError('Source preservation archive changed')
    if paused:
        import tarfile
        with tarfile.open(archive) as tar:recorded=json.load(tar.extractfile('_archive_manifest.json'))['regular_files']
    else:recorded=json.loads((archive.parent/'receipt.json').read_text())['files']
    for file in previous.rglob('*'):
        if file.is_file() and not file.is_symlink() and file.name!='monitor-state.json' and file!=backup:
            if sha(file.read_bytes())!=recorded.get(str(file.relative_to(ROOT))):raise ValueError('Source evidence differs from archive')
    examples={x.id:x for x in read_data(previous/'snapshots/hidden.jsonl')}
    def verify_row(row, current_role):
        x=examples[row['id']]
        if row['error'] is not None or any(row[k]!=getattr(x,k) for k in ('dataset','context','question','choices','gold')):raise ValueError('Inherited input differs')
        if len(row['student_calls'])!=1:raise ValueError('Inherited direct result must have one call')
        call=row['student_calls'][0];api=call['api'];file=Path(api['call_record']);record=json.loads(file.read_text());prompt=scoring.vanilla_prompt(x.public())
        file_hash=recorded.get(str(file.relative_to(ROOT)))
        if file_hash is not None and sha(file.read_bytes())!=file_hash:raise ValueError('Inherited actual API file changed')
        if record['status']!='completed' or record['request']!=scoring.direct_request(cfg,current_role,prompt) or call['prompt']!=prompt:raise ValueError('Inherited request/mode differs')
        raw=record['raw_response']
        if (raw['choices'][0]['message'].get('content') or '')!=call['response'] or call['response']!=row['final']:raise ValueError('Inherited response differs')
        if api['usage']!=raw['usage'] or api['response_id']!=raw['id'] or api['reasoning_present'] or api['thinking_requested'] or not api['finish_reason']:raise ValueError('Inherited usage/mode differs')
        if row['strict_correct']!=(scoring.strict_answer(row['final'],x.choices)==x.gold) or row['content_correct']!=(scoring.content_answer(row['final'],x.choices)==x.gold):raise ValueError('Inherited scoring differs')
    completed={}
    for key,item in state['conditions'].items():
        if item['status']!='completed':continue
        if key not in roles:raise ValueError('Completed-condition source requires additional admission for this role')
        folder=previous/key;rs=[json.loads(x) for x in (folder/'answers.journal.jsonl').read_text().splitlines()]
        if len(rs)!=3705 or {x['id'] for x in rs}!=set(examples):raise ValueError('Completed source denominator differs')
        for row in rs:verify_row(row,roles[key])
        summary=json.loads((folder/'summary.json').read_text())
        if summary!=item['summary']:raise ValueError('Completed source summary differs')
        completed[key]={'source_directory':str(folder),'summary':summary,'predictions_sha256':sha((folder/'predictions.jsonl').read_bytes()),'journal_sha256':sha((folder/'answers.journal.jsonl').read_bytes())}
    original_journal=previous/partial/'answers.journal.jsonl';good={};lines=[];errors=[]
    for line in original_journal.read_bytes().splitlines(keepends=True):
        row=json.loads(line)
        if row['error'] is None:
            if row['id'] in good:raise ValueError('Duplicate source success')
            verify_row(row,role);good[row['id']]=row;lines.append(line)
        else:errors.append(row)
    admission=Path(admission_directory)
    if not admission.is_absolute():admission=ROOT/admission
    info=json.loads((admission/'recovery-admission.json').read_text())
    recovery_successes=0;count=len(good)
    if paused and role in ('teacher','student'):
        if info['status']!='completed' or info['source_run']!=source_run or info.get('kind')!='user_pause_no_probe' or info.get('model_calls')!=0 or info.get('active_seconds')!=0 or info.get('role')!=role:
            raise ValueError('User-pause admission must perform no extra inference')
    else:
        if info['status']!='completed' or info['source_run']!=source_run or not info['reuse_as_formal_success'] or info.get('role','qwen_api')!=role:raise ValueError('Recovery admission incompatible')
        extra=admission/'recovery-admission'
        for name,key in [('predictions.jsonl','predictions_sha256'),('answers.journal.jsonl','journal_sha256')]:
            if sha((extra/name).read_bytes())!=info[key]:raise ValueError('Recovery evidence changed')
        probe_lines=(extra/'answers.journal.jsonl').read_bytes().splitlines(keepends=True)
        if len(probe_lines)!=1:raise ValueError('Recovery requires exactly one success')
        probe=json.loads(probe_lines[0]);verify_row(probe,role)
        if probe['id'] in good or probe['id']!=info['id']:raise ValueError('Recovery repeats a source success')
        failed_file=Path(info['original_failed_file'])
        if sha(failed_file.read_bytes())!=info['original_failed_file_sha256'] or json.loads(failed_file.read_text())['request']!=scoring.direct_request(cfg,role,probe['student_calls'][0]['prompt']):raise ValueError('Recovery payload differs')
        good[probe['id']]=probe;lines+=probe_lines;recovery_successes=1
    ids=[x['student_calls'][0]['api']['response_id'] for x in good.values()]
    if len(ids)!=len(set(ids)):raise ValueError('Repeated successful response ID')
    proof={'source_run':source_run,'source_manifest_sha256':sha((previous/'manifest.json').read_bytes()),'source_journal_sha256':sha(original_journal.read_bytes()),
           'source_archive_sha256':archived['sha256'],'partial_condition':partial,'role':role,'completed_conditions':completed,
           'original_successes':count,'source_error_rows_retained_separately':len(errors),'recovery_admission':str(admission),
           'recovery_admission_sha256':sha((admission/'recovery-admission.json').read_bytes()),'recovery_successes':recovery_successes,
           'recovery_active_seconds':info['active_seconds'],'initial_successes':len(good),'remaining_questions':len(examples)-len(good),
           'remaining27_questions':len(examples)-len(good) if partial=='qwen27_direct' else None,'success_prefix_sha256':sha(b''.join(lines)),
           'original_request_response_usage_scores_verified':len(good)+3705*len(completed)}
    return proof,good,b''.join(lines)


def frozen_test_save_resumed_direct(cfg, data_file, destination, role="qwen_api"):
    """Apply the unchanged original scoring and direct-output projection to merged actual rows."""
    import evaluate as scoring
    actual=[json.loads(line) for line in (destination/'answers.journal.jsonl').read_text().splitlines()]
    byid={row['id']:row for row in actual};examples=read_data(data_file)
    if len(actual)!=len(byid) or set(byid)!={x.id for x in examples} or any(row['error'] is not None for row in actual):
        raise ValueError('Merged direct result is incomplete or includes an error attempt')
    ordered=[byid[x.id] for x in examples]
    summary=scoring.summarize(ordered)
    summary.update(evaluated_model=scoring.direct_request(cfg,role,'')['model'],evaluation_mode='direct_no_scaffold')
    summary['protocol']={**PROTOCOL,'answer_source':'model_direct','role':role}
    summary['model_calls']=summary.pop('student_calls')
    for score in (summary,*summary['datasets'].values()):
        score.pop('no_student_call_n',None);score.pop('no_student_call_fraction',None)
        score['diagnostics']={k.replace('student','model'):v for k,v in score['diagnostics'].items()}
    predictions=copy.deepcopy(ordered)
    for row in predictions:
        row.update(answer_path='model_direct',evaluated_model=summary['evaluated_model']);row.pop('scaffold_final_choice')
        for key in list(row):
            if 'student' in key:row[key.replace('student','model')]=row.pop(key)
    save_report(destination,{'summary':summary,'predictions':predictions})
    return summary


def frozen_test_run_worker(mode,cfg,data_file,source,output,deadline):
    """Wait without an aggregate experiment timer only when the user has removed that limit."""
    if deadline is not None:
        return run_worker(mode,cfg,data_file,source,output,stage_seconds(deadline,cfg['evaluation_seconds']))
    process=multiprocessing.get_context('spawn').Process(target=worker,args=(mode,cfg,str(data_file),source,str(output)))
    process.start()
    try:
        process.join()
    except BaseException:
        if process.is_alive():
            process.terminate();process.join(0.5)
            if process.is_alive():process.kill();process.join(0.5)
        raise
    error_file=output/'worker_error.json'
    if process.exitcode or error_file.exists():
        detail=error_file.read_text() if error_file.exists() else str(process.exitcode)
        if error_file.exists() and json.loads(detail).get('phase')=='model_service':raise ModelServiceError(detail)
        raise RuntimeError(detail)
    return json.loads((output/'summary.json').read_text())


def check_frozen_test_answering_run(summary, directory, scaffold=False):
    """Keep evidenced candidate-execution zeros while retaining the strict API/mode gate."""
    if not scaffold or not summary['execution_errors']:
        return check_answering_run(summary)
    rows=[json.loads(line) for line in (directory/'predictions.jsonl').read_text().splitlines()]
    failed=[row for row in rows if row['error'] is not None]
    if len(rows)!=summary['n'] or len(failed)!=summary['execution_errors']:
        raise ValueError('Frozen candidate-error accounting differs from actual predictions')
    for row in failed:
        kinds={event['type'] for event in row.get('scaffold_exceptions',[])}
        if row['error'].split(':',1)[0] not in kinds or row['strict_correct'] or row['content_correct']:
            raise ValueError('Frozen candidate failure lacks original zero-score evidence')
        if any(call.get('error') for call in row['student_calls']):
            raise ValueError('An API failure cannot be admitted as a candidate execution zero')
    gate_summary=copy.deepcopy(summary)
    gate_summary['execution_errors']=0
    check_answering_run(gate_summary)


def frozen_test_suite(cfg, run_id, prepare_only=False, conditions=None, after_run=None, resume_from=None, recovery_admission=None):
    """Evaluate the seven fixed screening conditions; never invokes a Builder."""
    import ast
    check_data_version(cfg)
    directory = run_path(run_id)
    if directory.exists():
        raise ValueError("Frozen-test run already exists; never restart or overwrite it")
    analysis_file = ROOT / "reports/eight-validation-20261102/analysis.json"
    screening = json.loads(analysis_file.read_text())
    parents = [run_path(n) for n in ("paired-validation-six-20261102-01", "paired-validation-qwen27-20261102-01")]
    files = ("run.py", "evaluate.py", "models.py", "config.yaml", "TASK.md")
    hashes = {n: sha((ROOT/n).read_bytes()) for n in files}
    prior = parents[0] / "snapshots"
    # Only orchestration changes are admitted; original request/scoring/runtime stay fixed.
    before = {n.name: ast.dump(n) for n in ast.parse((prior/'run.py').read_text()).body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    after = {n.name: ast.dump(n) for n in ast.parse((ROOT/'run.py').read_text()).body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    protected = ('worker', 'run_worker', 'selected_source', 'provider_key', 'deepseek_key',
                 'qwen_api_metadata', 'deepseek_metadata', 'check_data_version',
                 'check_answering_run', 'sha', 'timestamp', 'stage_seconds', 'audit',
                 'reported_api_usage', 'complete_chat')
    if any(n not in before or after.get(n) != before[n] for n in protected):
        raise ValueError("Existing runtime functions changed; frozen-test admission refused")
    evaluator_contract = {'original_sha256':sha((prior/'evaluate.py').read_bytes()),'current_sha256':hashes['evaluate.py']}
    old_eval=ast.parse((prior/'evaluate.py').read_text());new_eval=ast.parse((ROOT/'evaluate.py').read_text())
    old_eval.body=[n for n in old_eval.body if not isinstance(n,ast.FunctionDef) or n.name!='call_model']
    new_eval.body=[n for n in new_eval.body if not isinstance(n,ast.FunctionDef) or n.name!='call_model']
    if ast.dump(old_eval)!=ast.dump(new_eval):
        raise ValueError('Original request constructors, runtime or scorers changed')
    evaluator_contract['request_scoring_runtime_ast_unchanged']=True
    old_call=next(n for n in ast.parse((prior/'evaluate.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='call_model')
    new_call=next(n for n in ast.parse((ROOT/'evaluate.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='call_model')
    if ast.dump(old_call)!=ast.dump(new_call):
        normalized=copy.deepcopy(new_call)
        old_with=next(n for n in next(n for n in old_call.body if isinstance(n,ast.Try)).body if isinstance(n,ast.With))
        new_with=next(n for n in next(n for n in normalized.body if isinstance(n,ast.Try)).body if isinstance(n,ast.With))
        if not (isinstance(new_with.body[0],ast.Assign) and getattr(new_with.body[0].targets[0],'id',None)=='raw_body'):
            raise ValueError('Unexpected answering transport change')
        new_with.body[:4]=[copy.deepcopy(old_with.body[0])]
        if ast.dump(normalized)!=ast.dump(old_call):raise ValueError('Answering transport changed beyond response preservation')
    evaluator_contract['transport_ast_equal_after_logging_only_normalization']=True
    evaluator_contract['call_model_change']='Preserve lossless HTTP body before identical JSON decoding/access; no request/retry/scoring change'
    for name in files[2:]:
        if sha((prior/name).read_bytes()) != hashes[name]:
            raise ValueError("Frozen answering, models, config or TASK changed")
    data = data_root(cfg)/'hidden.jsonl'
    examples = read_data(data)
    if len(examples) != 3705 or len({x.id for x in examples}) != 3705:
        raise ValueError("Expected the original3705 unique development-test items")
    source = {}
    for parent in parents:
        m = json.loads((parent/'manifest.json').read_text())
        if not json.loads((parent/'status.json').read_text()).get('owned_services_exited'):
            raise ValueError("Screening services have not exited")
        if m['config'] != cfg or any(sha((parent/'snapshots'/n).read_bytes()) != h for n,h in m['code_hashes'].items()):
            raise ValueError("Screening configuration or saved source changed")
    for key in ('qwen_scaffold', 'qwen27_scaffold', 'deepseek_scaffold'):
        item = screening['conditions'][key]
        child = Path(item['builder_run']);m = json.loads((child/'manifest.json').read_text())
        value = selected_source(child, m['config'])
        if sha(value) != item['source_hash'] or sha(data.read_bytes()) != m['data_hashes']['hidden']:
            raise ValueError("Candidate or development-test lineage changed")
        source[key] = value
    order = ['qwen27_direct', 'deepseek_direct', 'qwen_direct', 'student_direct',
             'qwen_scaffold', 'qwen27_scaffold', 'deepseek_scaffold']
    if conditions is not None:
        active = list(dict.fromkeys(conditions))
        if not active or any(k not in order for k in active):
            raise ValueError('Invalid frozen-test condition scope')
        order = [k for k in order if k in active]
    remaining_seconds, lineage = 39600.0, None
    resume_proof,resumed_rows,success_prefix=None,{},b''
    partial_condition='qwen27_direct';resume_role='qwen_api';completed_cache={}
    if resume_from:
        if after_run or conditions is not None or not recovery_admission:
            raise ValueError('Explicit full missing-only resume requires recovery admission and no alternate scope')
        resume_proof,resumed_rows,success_prefix=frozen_test_resume_admission(cfg,resume_from,recovery_admission)
        partial_condition=resume_proof['partial_condition'];resume_role=resume_proof['role'];completed_cache=resume_proof['completed_conditions']
    predecessor=resume_from or after_run
    if predecessor:
        previous = run_path(predecessor)
        old_state = json.loads((previous/'status.json').read_text())
        old_manifest = json.loads((previous/'manifest.json').read_text())
        if old_state['status'] not in (('failed','interrupted_by_user') if resume_from else ('failed',)) or not old_state.get('owned_services_exited'):
            raise ValueError('Predecessor must be a stopped failed attempt')
        old_proc = Path('/proc')/str(old_state['pid'])
        if old_proc.exists():
            fields = (old_proc/'stat').read_text().rsplit(')',1)[1].split()
            if int(fields[19]) == old_state['proc_start_ticks'] and fields[0] != 'Z':
                raise ValueError('Predecessor process is still alive')
        if old_manifest['config'] != cfg or old_manifest['data_sha256'] != sha(data.read_bytes()):
            raise ValueError('Predecessor configuration or data differs')
        for n,h in old_manifest['code_hashes'].items():
            if sha((previous/'snapshots'/n).read_bytes()) != h:
                raise ValueError('Predecessor saved source changed')
        if old_manifest['candidate_hashes'] != {k:sha(v) for k,v in source.items()}:
            raise ValueError('Predecessor frozen candidate differs')
        # This scope entry never repeats a started condition, including failed partial requests.
        if any(old_state['conditions'].get(k,{}).get('status') != 'pending' for k in order if not (resume_from and (k==partial_condition or k in completed_cache))):
            raise ValueError('Only never-started conditions are admitted here; no automatic partial retry')
        start = datetime.strptime(old_state['started_at'],'%Y%m%dT%H%M%S%fZ').replace(tzinfo=timezone.utc)
        finish = datetime.strptime(old_state['finished_at'],'%Y%m%dT%H%M%S%fZ').replace(tzinfo=timezone.utc)
        consumed = (finish-start).total_seconds()
        remaining_seconds = None if old_manifest['total_active_seconds'] is None else float(old_manifest['total_active_seconds'])-consumed
        if resume_proof and remaining_seconds is not None:remaining_seconds-=resume_proof['recovery_active_seconds']
        lineage = {'run':predecessor,'manifest_sha256':sha((previous/'manifest.json').read_bytes()),
                   'status_sha256':sha((previous/'status.json').read_bytes()),'active_seconds_charged':consumed,
                   'untouched_partial_conditions':[k for k,v in old_state['conditions'].items() if v['status']!='pending']}
        if resume_proof and resume_proof.get('additional_active_seconds'):
            lineage['previous_residual_seconds_not_reused']=max(0.0,remaining_seconds)
            lineage['additional_active_seconds_approved']=resume_proof['additional_active_seconds']
            remaining_seconds=resume_proof['additional_active_seconds']
    if resume_proof and resume_proof.get('no_total_time_limit'):
        lineage['previous_residual_seconds_not_a_new_limit']=remaining_seconds
        lineage['total_time_limit_removed_by_user']=True
        remaining_seconds=None
    if remaining_seconds is not None and remaining_seconds <= 0:
        raise ValueError('No remaining original active budget')
    service_cfg=copy.deepcopy(cfg)
    if resume_proof and resume_proof.get('student_gpu_memory_override') is not None:
        if resume_proof['student_gpu_memory_override']!=0.80:raise ValueError('Unapproved model service reservation')
        service_cfg['student']['gpu_memory']=0.80
    manifest = {'schema':'frozen-screening-test-v1', 'config':cfg, 'protocol':PROTOCOL,
                'code_hashes':hashes, 'data_sha256':sha(data.read_bytes()),
                'data_counts':{d:sum(x.dataset==d for x in examples) for d in cfg['validation_counts']},
                'screening_analysis':str(analysis_file), 'screening_analysis_sha256':sha(analysis_file.read_bytes()),
                'parents':{p.name:sha((p/'manifest.json').read_bytes()) for p in parents},
                'conditions':order, 'candidate_hashes':{k:sha(v) for k,v in source.items()},
                'candidate_selection':{k:screening['conditions'][k]['selection'] for k in source},
                'self_scaffold':'failed delivery; no accepted candidate and no numeric test score',
                'total_active_seconds':remaining_seconds, 'no_total_time_limit':remaining_seconds is None, 'new_builder_calls':0,
                'source_lineage':lineage, 'admitted_condition_scope':order,
                'resume_admission':resume_proof,
                'budget_extension':resume_proof.get('budget_extension_authorization') if resume_proof else None,
                'actual_service_config':service_cfg,
                'service_configuration_authorization':resume_proof.get('service_configuration_authorization') if resume_proof else None,
                'evaluator_contract':evaluator_contract,
                'claim':'Previously observed development-test set; no test feedback to Builder or candidate changes.'}
    if prepare_only:
        return manifest
    directory.mkdir();(directory/'snapshots').mkdir();(directory/'candidates').mkdir()
    for name in files:shutil.copy2(ROOT/name,directory/'snapshots'/name)
    shutil.copy2(data,directory/'snapshots/hidden.jsonl')
    for key,value in source.items():(directory/'candidates'/(key+'.py')).write_text(value)
    if resume_proof:
        for key,item in completed_cache.items():
            cache=directory/key;cache.mkdir()
            for name in ('predictions.jsonl','summary.json','answers.journal.jsonl','errors.jsonl','budget_alerts.jsonl'):
                file=Path(item['source_directory'])/name
                if file.exists():(cache/name).symlink_to(file)
            write_json(cache/'source-reference.json',{'read_only_reuse':True,**item})
        if partial_condition is not None:
            dest=directory/partial_condition;dest.mkdir();(dest/'calls').mkdir()
            (dest/'answers.journal.jsonl').write_bytes(success_prefix)
            shutil.copy2(run_path(resume_from)/partial_condition/'answers.journal.jsonl',dest/'source-attempts.journal.jsonl')
            for row in resumed_rows.values():
                for call in row['student_calls']:
                    file=Path(call['api']['call_record'])
                    (dest/'calls'/file.name).symlink_to(file)
            missing={x.id for x in examples}-set(resumed_rows)
            original_lines=(directory/'snapshots/hidden.jsonl').read_bytes().splitlines(keepends=True)
            missing_bytes=b''.join(line for line in original_lines if json.loads(line)['id'] in missing)
            manifest['resume_missing_data_file']=partial_condition+'-remaining.jsonl'
            (directory/'snapshots'/manifest['resume_missing_data_file']).write_bytes(missing_bytes)
            manifest['resume_missing_data_sha256']=sha(missing_bytes)
            write_json(dest/'lineage.json',resume_proof)
            write_json(directory/'manifest.json',manifest)
        shutil.copy2(run_path(resume_from)/'model-file-hashes.json',directory/'model-file-hashes.json')
    config_file = directory/'snapshots/effective-config.yaml'
    config_file.write_text(yaml.safe_dump(service_cfg,allow_unicode=True,sort_keys=False))
    write_json(directory/'manifest.json',manifest)
    state = {'status':'running','stage':'admission','pid':os.getpid(),
             'proc_start_ticks':int(Path('/proc/self/stat').read_text().rsplit(')',1)[1].split()[19]),
             'started_at':timestamp(),'conditions':{k:{'status':'pending'} for k in order}}
    for key,item in completed_cache.items():
        state['conditions'][key]={'status':'completed','summary':item['summary'],'records':str(directory/key),
                                  'reused_complete_condition':True,'source_records':item['source_directory']}
    def save():
        write_json(directory/'status.json.tmp',state);(directory/'status.json.tmp').replace(directory/'status.json')
    def verify():
        if any(sha((ROOT/n).read_bytes())!=h for n,h in hashes.items()) or sha(data.read_bytes())!=manifest['data_sha256']:
            raise ModelServiceError("Frozen test runtime/data changed")
        if sha(analysis_file.read_bytes())!=manifest['screening_analysis_sha256']:
            raise ModelServiceError("Frozen validation selection record changed")
        for k,h in manifest['candidate_hashes'].items():
            if sha((directory/'candidates'/(k+'.py')).read_bytes())!=h:
                raise ModelServiceError("Frozen candidate changed")
        if resume_proof:
            if partial_condition is not None:
                if sha((directory/'snapshots'/manifest['resume_missing_data_file']).read_bytes())!=manifest['resume_missing_data_sha256']:
                    raise ModelServiceError('Frozen missing-only input changed')
                if sha((run_path(resume_from)/partial_condition/'answers.journal.jsonl').read_bytes())!=resume_proof['source_journal_sha256']:
                    raise ModelServiceError('Inherited source journal changed')
                if not (directory/partial_condition/'answers.journal.jsonl').read_bytes().startswith(success_prefix):
                    raise ModelServiceError('Inherited successful journal prefix changed')
            for key,item in completed_cache.items():
                if sha((directory/key/'predictions.jsonl').read_bytes())!=item['predictions_sha256'] or sha((directory/key/'answers.journal.jsonl').read_bytes())!=item['journal_sha256']:
                    raise ModelServiceError('Completed-condition source changed')
    deadline=None if remaining_seconds is None else time.monotonic()+remaining_seconds
    services=ModelServices(service_cfg,config_file,directory/'services')
    save()
    try:
        if 'qwen27_direct' in order and 'qwen27_direct' not in completed_cache:manifest['qwen_api_metadata']=qwen_api_metadata(cfg)
        if 'deepseek_direct' in order and 'deepseek_direct' not in completed_cache:manifest['deepseek_metadata']=deepseek_metadata(cfg)
        write_json(directory/'manifest.json',manifest)
        for key in order:
            if key in completed_cache:continue
            verify();state.update(stage='test',current_condition=key)
            item=state['conditions'][key];item.update(status='running',started_at=timestamp());save()
            role={'qwen27_direct':'qwen_api','deepseek_direct':'deepseek','qwen_direct':'teacher','student_direct':'student'}.get(key,'student')
            if role in ('teacher','student'):services.use(role,deadline=deadline)
            else:services.close()
            if role=='deepseek':
                req=urllib.request.Request(cfg['deepseek']['base_url'].rstrip('/')+'/user/balance',headers={'Authorization':'Bearer '+deepseek_key(cfg)})
                with urllib.request.urlopen(req,timeout=30) as response:balance=json.load(response)
                write_json(directory/'deepseek-before-balance.json',balance)
                if not balance.get('is_available') or not any(float(v.get('total_balance',0))>0 for v in balance.get('balance_infos',[])):
                    raise ModelServiceError('DeepSeek balance unavailable')
            dest=directory/key;dest.mkdir(exist_ok=bool(resume_proof and key==partial_condition))
            if resume_proof and key==partial_condition:
                continued=dest/'continued';continued.mkdir()
                os.link(dest/'answers.journal.jsonl',continued/'answers.journal.jsonl')
                item.update(inherited_predictions=resume_proof['original_successes'],recovery_admission_predictions=resume_proof['recovery_successes'],
                            new_prediction_target=resume_proof['remaining_questions']);save()
                if resume_proof.get('partial_is_scaffold'):
                    frozen_test_run_worker('evaluate',cfg,directory/'snapshots'/manifest['resume_missing_data_file'],source[partial_condition],continued,deadline)
                    summary=frozen_test_save_resumed_scaffold(directory/'snapshots/hidden.jsonl',dest)
                else:
                    frozen_test_run_worker('direct_'+resume_role,cfg,directory/'snapshots'/manifest['resume_missing_data_file'],None,continued,deadline)
                    summary=frozen_test_save_resumed_direct(cfg,directory/'snapshots/hidden.jsonl',dest,resume_role)
            else:
                summary=frozen_test_run_worker('evaluate' if key in source else 'direct_'+role,cfg,directory/'snapshots/hidden.jsonl',source.get(key),dest,deadline)
            check_frozen_test_answering_run(summary,dest,key in source)
            if summary['n']!=3705 or {k:v['n'] for k,v in summary['datasets'].items()}!=manifest['data_counts']:
                raise ModelServiceError('Incomplete3705 fixed denominator')
            verify();item.update(status='completed',summary=summary,records=str(dest),finished_at=timestamp());save()
            print('FROZEN TEST PHASE COMPLETE: '+key+' '+json.dumps(summary['macro']),flush=True)
        state.update(status='completed',stage='finished',current_condition=None,finished_at=timestamp())
    except BaseException as exc:
        state.update(status='interrupted_by_user' if isinstance(exc,KeyboardInterrupt) else 'failed',error=f'{type(exc).__name__}: {exc}',finished_at=timestamp())
        write_json(directory/'host-error.json',{'error':state['error'],'traceback':traceback.format_exc()})
        raise
    finally:
        services.close();state['owned_services_exited']=not services.owned_pids();save()
    return directory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    builder = commands.add_parser("build", help="Teacher 编写 → scaffold 验证 → 反馈迭代")
    builder.add_argument("--rounds", type=int, help="覆盖配置中的最大候选轮数")
    builder.add_argument("--seconds", type=int, help="覆盖配置中的构建总时限")
    builder.add_argument("--run-id")
    builder.add_argument("--builder", choices=("qwen", "deepseek", "self", "qwen_api"), default="qwen")
    builder.add_argument("--evaluate", action="store_true", help="选择完成后冻结代码，评估原3705题及配对Vanilla")
    testing = commands.add_parser("evaluate", help="评估 Teacher 选择的 checkpoint，同时重跑 Vanilla 对照")
    testing.add_argument("--run", required=True)
    testing.add_argument("--split", choices=("validation", "hidden"), default="hidden")
    reporting = commands.add_parser("report", help="生成三个条件的表 A 主结果")
    reporting.add_argument("--runs", nargs="+", required=True)
    reporting.add_argument("--split", choices=("validation", "hidden"), default="hidden")
    five = commands.add_parser("suite", help=f"统一{PROTOCOL['max_tokens']}预算：三组关闭思考直答，加两组从零Builder")
    five.add_argument("--run-id")
    three = commands.add_parser("scaffold-suite", help="三组独立Builder：统一4K验证、选定与评估，使用数据集差异提示")
    three.add_argument("--run-id", required=True)
    three.add_argument("--after-run", required=True)
    validation = commands.add_parser("validation-suite", help="八组仅195验证筛查；四Builder从STUB使用统一成对反馈")
    validation.add_argument("--run-id", required=True)
    validation.add_argument("--conditions", nargs="+", choices=tuple(VALIDATION_CONDITIONS),
                            help="只运行明确选定的条件；其余标deferred，不作生成请求")
    frozen = commands.add_parser("frozen-test", help="原八组筛查中七个有效冻结条件，仅原3705开发测试；不调用Builder")
    frozen.add_argument("--run-id", required=True)
    frozen.add_argument("--prepare-only", action="store_true")
    frozen.add_argument("--conditions", nargs="+", choices=("student_direct", "qwen_direct", "qwen27_direct", "deepseek_direct", "qwen_scaffold", "qwen27_scaffold", "deepseek_scaffold"))
    frozen.add_argument("--after-run", help="只补故障父段从未开始的条件；扣除已用预算，不重发未完条件")
    frozen.add_argument("--resume-from", help="用户授权后复用已完成直答条件与成功记录，仅补当前直答缺失及未开始条件")
    frozen.add_argument("--recovery-admission", help="已验证、可复用为首条缺失题正式成功的恢复记录目录")
    ablation = commands.add_parser("prompt-ablation", help="人工控制2x2提示消融：任务策略×分析输出，无Builder或远程调用")
    ablation.add_argument("--run-id", required=True)
    ablation.add_argument("--prepare-only", action="store_true")
    ablation.add_argument("--resume-from", help="复用已审计的用户暂停记录，仅补未完成调用，保留原attempt")
    args = parser.parse_args()
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    if args.command == "prompt-ablation":
        result = prompt_ablation(cfg, args.run_id, args.prepare_only, args.resume_from)
        print(json.dumps(result, ensure_ascii=False, indent=2) if isinstance(result, dict) else result)
        return
    if args.command == "report":
        print(main_results(args.runs, args.split))
        return
    if args.command == "scaffold-suite":
        scaffold_suite(cfg, args.run_id, args.after_run)
        return
    with (ROOT / ".gpu.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("已有实验正在使用模型，请等待完成")
        if args.command == "frozen-test":
            result=frozen_test_suite(cfg,args.run_id,args.prepare_only,args.conditions,args.after_run,args.resume_from,args.recovery_admission)
            print(json.dumps(result,ensure_ascii=False,indent=2) if isinstance(result,dict) else result)
        elif args.command == "validation-suite":
            print(validation_suite(cfg, args.run_id, args.conditions))
        elif args.command == "suite":
            suite_id = args.run_id or "five-" + timestamp()
            existed = run_path(suite_id).exists()
            try:
                suite(cfg, suite_id)
            except BaseException as exc:
                if not existed and run_path(suite_id).exists():
                    path = run_path(suite_id) / "status.json"
                    state = json.loads(path.read_text()) if path.exists() else {}
                    state.update(status="failed", error=f"{type(exc).__name__}: {exc}", finished_at=timestamp())
                    write_json(path, state)
                raise
        elif args.command == "build":
            directory = build(cfg, args.rounds, args.seconds, args.run_id, args.builder)
            if args.evaluate:
                effective = yaml.safe_load((directory / "snapshots/config.yaml").read_text(encoding="utf-8"))
                write_json(directory / "campaign-status.json", {"status": "evaluating", "pid": os.getpid(), "builder": args.builder})
                try:
                    output = evaluate_run(effective, directory.name, "hidden")
                except BaseException as exc:
                    write_json(directory / "campaign-status.json", {"status": "failed", "error": f"{type(exc).__name__}: {exc}"})
                    raise
                write_json(directory / "campaign-status.json", {"status": "completed", "evaluation": str(output), "finished_at": timestamp()})
        else:
            recorded = run_path(args.run) / "snapshots/config.yaml"
            evaluate_run(yaml.safe_load(recorded.read_text(encoding="utf-8")), args.run, args.split)


if __name__ == "__main__":
    main()
