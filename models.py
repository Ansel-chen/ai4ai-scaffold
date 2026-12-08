"""本机 16 GB 显卡上的模型服务切换；实验算法在 run.py。"""
from __future__ import annotations

import argparse
import json
import os
import shlex
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import yaml


class ModelServiceError(RuntimeError):
    """模型服务配置或启动失败，不能作为 Builder 候选失败继续迭代。"""


class ModelServices:
    def __init__(self, cfg, config_file, logs):
        self.cfg, self.config_file, self.logs = cfg, Path(config_file), Path(logs)
        self.process = None

    def ready(self, role, verify=True, timeout=2):
        port = self.cfg[role]["port"]
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(f"http://127.0.0.1:{port}/v1/models", timeout=timeout) as response:
                models = json.load(response)["data"]
            return bool(models) and (not verify or any(
                m["id"] == self.cfg[role]["name"] and m.get("max_model_len") == self.cfg[role]["context"]
                for m in models))
        except Exception:
            return False

    def owned_pids(self):
        """只选使用本次配置中的模型权重目录的 vLLM 服务。"""
        owned = {Path(self.cfg[role]["path"]).resolve() for role in ("teacher", "student")}
        output = subprocess.check_output(["ps", "-eo", "pid=,args="], text=True)
        pids = []
        for line in output.splitlines():
            try:
                pid, command = line.strip().split(None, 1)
                args = shlex.split(command)
                if "vllm.entrypoints.openai.api_server" in args and Path(args[args.index("--model") + 1]).resolve() in owned:
                    pids.append(int(pid))
            except (ValueError, IndexError):
                continue
        return pids

    def close(self):
        """关闭本项目权重对应的服务；最多等待 5 秒，随后强制清理。"""
        pids = self.owned_pids()
        for pid in pids:
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        if self.process is not None and self.process.poll() is None:
            try:
                self.process.wait(timeout=4)
            except subprocess.TimeoutExpired:
                os.killpg(self.process.pid, signal.SIGKILL)
                self.process.wait(timeout=1)
        else:
            for pid in pids:
                try:
                    os.kill(pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass

    def use(self, role, deadline=None):
        end = min(time.monotonic() + 600, deadline if deadline is not None else float("inf"))
        def left():
            seconds = end - time.monotonic()
            if seconds <= 0:
                raise ModelServiceError(f"{role} 模型服务阶段耗尽总预算")
            return seconds
        recorded = yaml.safe_load(self.config_file.read_text(encoding="utf-8"))
        if recorded[role] != self.cfg[role]:
            raise ModelServiceError(f"{role} runtime config differs from its saved snapshot")
        if self.ready(role, True, min(2, left())):
            return
        for pid in self.owned_pids():
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        for _ in range(30):
            if not self.ready("teacher", False, min(2, left())) and not self.ready("student", False, min(2, left())):
                break
            time.sleep(min(1, left()))
        else:
            raise ModelServiceError("模型端口仍被占用，请检查已有服务")
        time.sleep(min(3, left()))
        self.logs.mkdir(parents=True, exist_ok=True)
        log_path = self.logs / f"{role}.log"
        env = {**os.environ, "PATH": f"{Path(sys.executable).parent}:{os.environ['PATH']}",
               "VLLM_USE_FLASHINFER_SAMPLER": "0"}
        with log_path.open("ab") as log:
            process = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--serve", role,
                "--config", str(self.config_file)], stdout=log, stderr=subprocess.STDOUT,
                env=env, start_new_session=True)
        self.process = process
        try:
            while left():
                if self.ready(role, True, min(2, left())):
                    return
                if process.poll() is not None:
                    raise ModelServiceError(f"{role} 启动失败：{log_path}")
                time.sleep(min(2, left()))
        except BaseException:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=1)
            raise


def serve(cfg, role):
    model = cfg[role]
    command = [sys.executable, "-m", "vllm.entrypoints.openai.api_server", "--model", model["path"],
               "--served-model-name", model["name"], "--host", "127.0.0.1", "--port", str(model["port"]),
               "--max-model-len", str(model["context"]), "--gpu-memory-utilization", str(model["gpu_memory"]),
               "--max-num-seqs", "8"]
    if role == "teacher":
        command += ["--language-model-only", "--enable-auto-tool-choice", "--tool-call-parser", "qwen3_xml", "--reasoning-parser", "qwen3"]
        if model.get("dtype"):
            command += ["--dtype", model["dtype"]]
    else:
        command += ["--dtype", "bfloat16", "--no-enable-prefix-caching"]
    subprocess.run(command, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="由 run.py 调用的模型服务进程")
    parser.add_argument("--serve", required=True, choices=("teacher", "student"))
    parser.add_argument("--config", required=True)
    args = parser.parse_args()
    serve(yaml.safe_load(Path(args.config).read_text()), args.serve)
