"""一道题怎么答、怎么评分：固定 Student 协议、Vanilla、scaffold 和三层指标。"""
from __future__ import annotations

import ast
import builtins
import inspect
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from contextlib import contextmanager
from pathlib import Path

PROTOCOL = {"version": "local-tom-v5-budget4096", "temperature": 0.0, "max_tokens": 4096,
            "thinking": False, "messages": "user-only", "answer_source": "scaffold_or_student"}
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
MODULES = {"re", "math", "json", "collections", "itertools", "string"}
SAFE = {name: getattr(builtins, name) for name in
        "abs all any bool chr dict enumerate filter float format frozenset int isinstance len list map max min next ord range repr reversed round set sorted str sum tuple zip Exception ValueError KeyError TypeError".split()}


class StudentReply(str):
    """仍向 scaffold 返回字符串，API 元数据仅由宿主保存。"""
    def __new__(cls, text, metadata):
        reply = super().__new__(cls, text)
        reply.metadata = metadata
        return reply


@contextmanager
def observe_exceptions(events):
    """记录 scaffold 帧的异常事件，包括被候选自己捕获的异常；不改控制流。"""
    previous, observed = sys.gettrace(), {}
    def trace(frame, event, arg):
        if frame.f_code.co_filename != "<scaffold>":
            return None
        frame.f_trace_lines = False
        if event == "exception":
            kind, exc, _ = arg
            if issubclass(kind, Exception) and kind is not StopIteration:
                key = (frame.f_lineno, kind.__name__, str(exc))
                if key not in observed:
                    observed[key] = {"line": key[0], "type": key[1], "message": key[2], "events": 0}
                    events.append(observed[key])
                observed[key]["events"] += 1
        return trace
    sys.settrace(trace)  # sys.settrace 仅影响当前评测线程。
    try:
        yield
    finally:
        sys.settrace(previous)


@dataclass
class Example:
    id: str
    dataset: str
    context: str
    question: str
    choices: list[str]
    answer_index: int
    source: dict = field(default_factory=dict)  # 来源和分组信息；public() 不向答题代码暴露。

    @property
    def gold(self):
        return LETTERS[self.answer_index]

    def public(self):
        return {"dataset": self.dataset, "context": self.context,
                "question": self.question, "choices": list(self.choices)}


def read_data(path: Path) -> list[Example]:
    rows = [Example(**json.loads(line)) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not rows or len({r.id for r in rows}) != len(rows):
        raise ValueError("dataset is empty or contains duplicate IDs")
    if any(not isinstance(r.choices, list) or not 1 <= len(r.choices) <= 26
           or type(r.answer_index) is not int or not 0 <= r.answer_index < len(r.choices)
           or any(not isinstance(c, str) or not c.strip() for c in r.choices)
           or len({" ".join(c.split()).casefold() for c in r.choices}) != len(r.choices)
           or not all(isinstance(text, str) and text.strip() for text in (r.id, r.dataset, r.context, r.question))
           or not isinstance(r.source, dict) for r in rows):
        raise ValueError("invalid choices or answer_index")
    return rows


def vanilla_prompt(example):
    choices = "\n".join(f"{chr(65 + i)}. {choice}" for i, choice in enumerate(example["choices"]))
    return (
        f"Context:\n{example['context']}\n\n"
        f"Question: {example['question']}\n"
        f"Choices:\n{choices}\n\n"
        "Return exactly one final line in this format:\n"
        "ANSWER: <letter>\n"
        "Do not include any other text."
    )


def demo_source() -> str:
    """固定 Vanilla demo，直接取上面的函数源码，避免基线与 demo 提示漂移。"""
    return inspect.getsource(vanilla_prompt) + "\ndef answer(example, student_call):\n    return student_call(vanilla_prompt(example))\n"


def student_request(cfg, prompt):
    if not isinstance(prompt, str):
        raise TypeError("Student prompt must be a string")
    return {"model": cfg["student"]["name"], "messages": [{"role": "user", "content": prompt}],
            "temperature": PROTOCOL["temperature"], "max_tokens": PROTOCOL["max_tokens"],
            "chat_template_kwargs": {"enable_thinking": PROTOCOL["thinking"]}}


def direct_request(cfg, role, prompt):
    """三个直接答题模型共用 Vanilla、温度和预算；均明确关闭思考。"""
    body = student_request(cfg, prompt)
    if role in ("student", "teacher"):
        body["model"] = cfg[role]["name"]
    elif role == "deepseek":
        body["model"] = cfg["deepseek"]["model"]
        body.pop("chat_template_kwargs")
        body["thinking"] = {"type": "disabled"}
    elif role == "qwen_api":
        body["model"] = cfg[role]["model"]
        body.pop("chat_template_kwargs")
        body["enable_thinking"] = False
    else:
        raise ValueError("unsupported direct evaluation model")
    return body


def call_model(cfg, role, prompt, api_key=None, preserve_raw=True):
    body = direct_request(cfg, role, prompt)
    remote = role in ("deepseek", "qwen_api")
    endpoint = cfg[role]["base_url"].rstrip("/") if remote else f"http://127.0.0.1:{cfg[role]['port']}/v1"
    headers = {"Content-Type": "application/json"}
    if remote:
        if not api_key:
            raise ValueError("Remote direct evaluation requires an API key")
        headers["Authorization"] = "Bearer " + api_key
    request = urllib.request.Request(
        endpoint + "/chat/completions", data=json.dumps(body).encode(), headers=headers)
    record_file, attempt = None, None
    if cfg.get("request_log_directory"):
        folder = Path(cfg["request_log_directory"])
        folder.mkdir(parents=True, exist_ok=True)
        record_file = folder / f"{time.time_ns()}-{threading.get_ident()}.json"
        attempt = {"status": "requested", "role": role, "endpoint": endpoint + "/chat/completions", "request": body}
        record_file.write_text(json.dumps(attempt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    opener = urllib.request.build_opener() if remote else urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=300) as response:
            raw_body = response.read()
            if record_file is not None:
                import base64
                import hashlib
                attempt.update(status="response_received", http_status=response.status,
                               raw_body_base64=base64.b64encode(raw_body).decode("ascii"),
                               raw_body_sha256=hashlib.sha256(raw_body).hexdigest())
                record_file.write_text(json.dumps(attempt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            payload = json.loads(raw_body)
            if record_file is not None:
                attempt["raw_response"] = payload
                record_file.write_text(json.dumps(attempt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            choice = payload["choices"][0]
            metadata = {
                "model": payload.get("model"), "response_id": payload.get("id"),
                "finish_reason": choice.get("finish_reason"), "usage": payload.get("usage"),
                "max_tokens": PROTOCOL["max_tokens"], "context_limit": cfg[role].get("context"),
                "thinking_requested": False,
                "reasoning_present": bool(choice["message"].get("reasoning_content"))
                    or bool(((payload.get("usage") or {}).get("completion_tokens_details") or {}).get("reasoning_tokens")),
                "output_limit_hit": choice.get("finish_reason") == "length"
                    or (payload.get("usage") or {}).get("completion_tokens", -1) >= PROTOCOL["max_tokens"]}
            if preserve_raw:
                metadata["raw_response"] = payload
            if record_file is not None:
                attempt.update(status="completed", raw_response=payload)
                record_file.write_text(json.dumps(attempt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                metadata["call_record"] = str(record_file)
            return StudentReply(choice["message"].get("content") or "", metadata)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")
        if api_key:
            detail = detail.replace(api_key, "[REDACTED]")
        if record_file is not None:
            attempt.update(status="api_error", http_status=exc.code, error=detail)
            record_file.write_text(json.dumps(attempt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        raise RuntimeError(f"{role} HTTP {exc.code}: {detail[:2000]}") from None
    except Exception as exc:
        if record_file is not None:
            attempt.update(status="host_error", error_type=type(exc).__name__)
            record_file.write_text(json.dumps(attempt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        raise


def call_student(cfg, prompt):
    return call_model(cfg, "student", prompt, preserve_raw=False)


def valid(letter, count):
    return letter.upper() if letter.upper() in LETTERS[:count] else None


def strict_answer(text, choices):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    match = re.fullmatch(r"(?i)ANSWER\s*:\s*\(?([A-Z])\)?", lines[-1]) if lines else None
    return valid(match[1], len(choices)) if match else None


def content_answer(text, choices):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return None
    clean = lambda text: re.sub(r"[`*_#]", "", text).strip()
    normalize = lambda text: re.sub(r"\s+", " ", clean(text)).strip(" .:;,-").casefold()
    phrase = re.compile(r"(?i)^(?:therefore,?\s*)?(?:the\s+)?(?:correct\s+)?"
                        r"(?:answer|final answer|choice|option)\s*(?:is)?\s*[:\-]?\s*\(?([A-Z])\)?(?:[.)]|\b)")
    candidates = [match[1] for line in lines[-3:] if (match := phrase.search(clean(line)))]
    match = re.match(r"^\(?([A-Za-z])\)?(?:[.)](?:\s+.*)?|\s*)$", clean(lines[-1]))
    if match:
        candidates.append(match[1])
    for i, choice in enumerate(choices):
        if normalize(lines[-1]) and normalize(lines[-1]) == normalize(choice):
            candidates.append(LETTERS[i])
    return next((label for item in reversed(candidates) if (label := valid(item, len(choices)))), None)


def safe_import(name, globals=None, locals=None, fromlist=(), level=0):
    if level or name.split(".")[0] not in MODULES:
        raise ImportError(f"scaffold cannot import {name}")
    return __import__(name, globals, locals, fromlist, level)


def load_answer(source):
    for node in ast.walk(ast.parse(source)):
        imports = [a.name for a in node.names] if isinstance(node, ast.Import) else (
            [node.module or ""] if isinstance(node, ast.ImportFrom) else [])
        if any(name.split(".")[0] not in MODULES for name in imports) or (
                isinstance(node, ast.ImportFrom) and node.level):
            raise ValueError("scaffold import is outside the standard-library whitelist")
    namespace = {"__builtins__": {**SAFE, "__import__": safe_import}}
    exec(compile(source, "<scaffold>", "exec"), namespace)
    if not callable(namespace.get("answer")):
        raise ValueError("scaffold must define answer(example, student_call)")
    return namespace["answer"]


def preflight(source, examples=()):
    for dataset, count in (("BigToM", 2), ("Hi-ToM", 15), ("MMToM-QA", 2), ("MuMA-ToM", 3)):
        example = Example("stub", dataset, "context", "question", [str(i) for i in range(count)], 0)
        for label in ("A", LETTERS[count - 1]):
            def stub(prompt):
                if not isinstance(prompt, str):
                    raise TypeError("Student prompt must be a string")
                return f"ANSWER: {label}"
            if not isinstance(load_answer(source)(example.public(), stub), str):
                raise TypeError("scaffold answer must return a string")
    issues = []
    for example in examples:
        row = answer_one(example, source, lambda prompt: "ANSWER: A")
        contract_errors = [e for e in row["scaffold_exceptions"] if e["type"] in ("NameError", "ImportError")]
        if row["error"] or contract_errors:
            issues.append({"id": example.id, "dataset": example.dataset,
                           "error": row["error"], "contract_errors": contract_errors})
    return {"ok": not issues, "synthetic_cases": 8, "real_cases": len(examples), "issues": issues,
            "scope": "CPU execution with stub Student replies; no accuracy or semantic guarantee"}


def answer_one(example, source, student):
    calls, error, final, exceptions = [], None, "", []
    started = time.monotonic()
    def recorded(prompt):
        call = {"prompt": prompt, "response": None, "error": None}
        began = time.monotonic()
        try:
            reply = student(prompt)
            call["api"] = getattr(reply, "metadata", None)
            call["response"] = str(reply)
            if call["api"] and call["api"]["output_limit_hit"]:
                print(json.dumps({"event": "student_output_limit", "id": example.id, "dataset": example.dataset,
                                  **{k: v for k, v in call["api"].items() if k != "raw_response"},
                                  "loop_status": "not_established"}), flush=True)
            return call["response"]
        except Exception as exc:
            call["error"] = str(exc)
            call["invalid_request"] = isinstance(exc, (TypeError, ValueError)) or "HTTP 400:" in str(exc)
            raise
        finally:
            call["seconds"] = time.monotonic() - began
            calls.append(call)
    try:
        with observe_exceptions(exceptions):
            returned = recorded(vanilla_prompt(example.public())) if source is None else load_answer(source)(example.public(), recorded)
        if not isinstance(returned, str):
            raise TypeError("scaffold answer must return a string")
        final = returned
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
    strict, content = strict_answer(final, example.choices), content_answer(final, example.choices)
    raw = calls[-1]["response"] or "" if calls else ""
    raw_ok = bool(calls) and calls[-1]["response"] is not None and calls[-1]["error"] is None
    return {"id": example.id, **example.public(), "gold": example.gold, "final": final,
            "answer_path": "student_called" if calls else "no_student_call",
            "student_final_choice": content_answer(raw, example.choices) if raw_ok else None,
            "scaffold_final_choice": content,
            "strict_predicted": strict, "content_predicted": content,
            "strict_correct": strict == example.gold and error is None,
            "content_correct": content == example.gold and error is None,
            "format_ok": strict is not None and error is None,
            "last_student_strict": strict_answer(raw, example.choices) == example.gold if raw_ok else None,
            "last_student_content": content_answer(raw, example.choices) == example.gold if raw_ok else None,
            "last_student_format": strict_answer(raw, example.choices) is not None if raw_ok else None,
            "student_calls": calls, "scaffold_exceptions": exceptions,
            "error": error, "seconds": time.monotonic() - started}


def diagnostics(rows):
    calls = [call for row in rows for call in row["student_calls"]]
    observed = [call for call in calls if call.get("api") is not None]
    return {"scaffold_exception_items": sum(bool(row.get("scaffold_exceptions")) for row in rows),
            "student_call_errors": sum(call["error"] is not None for call in calls),
            "student_invalid_request_errors": sum(bool(call.get("invalid_request")) for call in calls),
            "student_api_observed_calls": len(observed),
            "student_output_limit_hits": sum(call["api"]["output_limit_hit"] for call in observed),
            "api_metadata_incomplete_calls": sum(call["api"].get("finish_reason") is None
                or call["api"].get("usage") is None for call in observed),
            "unexpected_reasoning_calls": sum(bool(call["api"].get("reasoning_present")) for call in observed),
            "last_student_unparsed_items": sum(row["student_final_choice"] is None for row in rows if row["student_calls"]),
            "exception_types": sorted({exc["type"] for row in rows for exc in row.get("scaffold_exceptions", [])})}


def summarize(rows):
    groups = {name: [r for r in rows if r["dataset"] == name] for name in sorted({r["dataset"] for r in rows})}
    scores = {}
    fields = {"strict": "strict_correct", "content": "content_correct", "format": "format_ok",
              "raw_strict": "last_student_strict", "raw_content": "last_student_content", "raw_format": "last_student_format"}
    for name, items in groups.items():
        scores[name] = {}
        for metric, field in fields.items():
            values = [r[field] for r in items if r[field] is not None]
            scores[name][metric] = sum(bool(value) for value in values) / len(values) if values else None
        scores[name].update(n=len(items), execution_errors=sum(r["error"] is not None for r in items),
                            diagnostics=diagnostics(items),
                            raw_n=sum(r["last_student_strict"] is not None for r in items),
                            no_student_call_n=sum(not r["student_calls"] for r in items),
                            no_student_call_fraction=sum(not r["student_calls"] for r in items) / len(items),
                            gold_labels={letter: sum(r["gold"] == letter for r in items) for letter in sorted({r["gold"] for r in items})},
                            predicted_labels={letter or "unparsed": sum(r["strict_predicted"] == letter for r in items)
                                              for letter in sorted({r["strict_predicted"] for r in items}, key=lambda letter: letter or "")})
    macro = {}
    for key in fields:
        values = [s[key] for s in scores.values() if s[key] is not None]
        macro[key] = sum(values) / len(values) if values else None
    return {"protocol": PROTOCOL, "datasets": scores, "n": len(rows), "macro": macro,
            "diagnostics": diagnostics(rows),
            "execution_errors": sum(r["error"] is not None for r in rows),
            "raw_n": sum(r["last_student_strict"] is not None for r in rows),
            "no_student_call_n": sum(not r["student_calls"] for r in rows),
            "no_student_call_fraction": sum(not r["student_calls"] for r in rows) / len(rows),
            "student_calls": sum(len(r["student_calls"]) for r in rows)}


def evaluate(records, cfg, source=None, student=None, record_directory=None):
    student = student or (lambda prompt: call_student(cfg, prompt))
    journal_lock, halted = threading.Lock(), threading.Event()
    def checked(prompt):
        if halted.is_set():
            raise RuntimeError("not sent after an earlier API/mode/usage failure")
        try:
            reply = student(prompt)
            api = getattr(reply, "metadata", None)
            if api is not None and (api.get("reasoning_present") or not api.get("usage") or not api.get("finish_reason")):
                raise RuntimeError("Unexpected reasoning or incomplete actual API usage/finish metadata")
            return reply
        except Exception as exc:
            if not isinstance(exc, (TypeError, ValueError)) and "HTTP 400:" not in str(exc):
                halted.set()
            raise
    def solve(record):
        if record_directory is not None and halted.is_set():
            raise RuntimeError("evaluation halted after an API/mode/usage failure")
        row = answer_one(record, source, checked if record_directory is not None else student)
        if record_directory is not None:
            with journal_lock:
                with (Path(record_directory) / "answers.journal.jsonl").open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(row, ensure_ascii=False) + "\n")
                    handle.flush()
                    os.fsync(handle.fileno())
            if halted.is_set():
                raise RuntimeError("API/mode/usage failure retained in calls and journal; no complete score")
        return row
    with ThreadPoolExecutor(max_workers=cfg["workers"]) as pool:
        rows = list(pool.map(solve, records))
    return {"summary": summarize(rows), "predictions": rows}


def evaluate_direct(records, cfg, role, api_key=None, record_directory=None):
    halted = threading.Event()
    def direct(prompt):
        if halted.is_set():
            raise RuntimeError("not sent after an earlier model/API failure")
        try:
            reply = call_model(cfg, role, prompt, api_key)
            if reply.metadata["reasoning_present"]:
                halted.set()
            return reply
        except Exception:
            halted.set()
            raise
    report = evaluate(records, cfg, student=direct, record_directory=record_directory)
    summary = report["summary"]
    summary.update(evaluated_model=direct_request(cfg, role, "")["model"], evaluation_mode="direct_no_scaffold")
    if role == "student":
        return report
    summary["protocol"] = {**PROTOCOL, "answer_source": "model_direct", "role": role}
    summary["model_calls"] = summary.pop("student_calls")
    for score in (summary, *summary["datasets"].values()):
        score.pop("no_student_call_n", None)
        score.pop("no_student_call_fraction", None)
        score["diagnostics"] = {key.replace("student", "model"): value for key, value in score["diagnostics"].items()}
    for row in report["predictions"]:
        row.update(answer_path="model_direct", evaluated_model=summary["evaluated_model"])
        row.pop("scaffold_final_choice")
        for key in list(row):
            if "student" in key:
                row[key.replace("student", "model")] = row.pop(key)
    return report


def save_report(directory, report):
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "summary.json").write_text(json.dumps(report["summary"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for name, rows in (("predictions", report["predictions"]), ("errors", [r for r in report["predictions"] if not r["strict_correct"]])):
        (directory / f"{name}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    alerts = [{"id": row["id"], "dataset": row["dataset"], "model": call["api"]["model"],
               "stage": str(directory), "call_index": index,
               **{k: v for k, v in call["api"].items() if k != "raw_response"},
               "loop_status": "not_established", "saved_progress": "predictions.jsonl contains prompt, raw reply and final answer"}
              for row in report["predictions"] for index, call in enumerate(row.get("model_calls", row.get("student_calls", [])))
              if (call.get("api") or {}).get("output_limit_hit")]
    (directory / "budget_alerts.jsonl").write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in alerts), encoding="utf-8")
