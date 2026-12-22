"""Local OpenAI-compatible endpoint that borrows a logged-in coding CLI.

    uv run python -m eval.cli_endpoint --backend claude --port 8765

Then point a judge client at http://127.0.0.1:8765/v1. The CLI is invoked
in print / bare mode with tools off, in an empty temp directory, so it
answers as a model rather than as a coding agent that has read this repo.

This is a development bridge, not a production gateway: each call starts
a process, sampling flags are ignored, and subscription terms still apply.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import tempfile
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


BACKENDS = ("claude", "grok", "pi")


def _which(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise FileNotFoundError(f"{name} is not on PATH")
    return path


def complete(backend: str, prompt: str, timeout: int = 180) -> str:
    env = os.environ.copy()
    # Keep the CLI on its own login; do not leak repo keys into the child.
    for key in ("OPENROUTER_API_KEY", "GOOGLE_API_KEY", "NVIDIA_API_KEY", "LANGSMITH_API_KEY"):
        env.pop(key, None)
    with tempfile.TemporaryDirectory(prefix="wb-cli-judge-") as tmp:
        cwd = Path(tmp)
        if backend == "claude":
            cmd = [
                _which("claude"),
                "--tools",
                "",
                "--permission-mode",
                "dontAsk",
                "--permission-prompts",
                "none",
                "--output-format",
                "text",
                "-p",
                prompt,
            ]
        elif backend == "grok":
            cmd = [
                _which("grok"),
                "-p",
                prompt,
                "--tools",
                "",
                "--permission-mode",
                "dontAsk",
                "--disable-web-search",
                "--max-turns",
                "3",
                "--output-format",
                "plain",
                "--verbatim",
            ]
        elif backend == "pi":
            cmd = [
                _which("pi"),
                "-p",
                "--no-tools",
                "--no-session",
                "--no-context-files",
                "--no-skills",
                "--thinking",
                "off",
                "--model",
                "google/gemma-4-26b-a4b-it:free",
                prompt,
            ]
        else:
            raise ValueError(f"unknown backend {backend!r}")
        proc = subprocess.run(
            cmd,
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()[:800]
        raise RuntimeError(f"{backend} exited {proc.returncode}: {err}")
    return (proc.stdout or "").strip()


def _messages_to_prompt(messages: list[dict]) -> str:
    parts = []
    for msg in messages:
        role = msg.get("role", "user")
        content = msg.get("content", "")
        if isinstance(content, list):
            texts = []
            for part in content:
                if isinstance(part, dict) and part.get("type") == "text":
                    texts.append(part.get("text", ""))
                elif isinstance(part, dict) and part.get("type") == "image_url":
                    texts.append("[image omitted: this CLI bridge is text-only]")
            content = "\n".join(texts)
        parts.append(f"{role}: {content}")
    return "\n\n".join(parts)


class Handler(BaseHTTPRequestHandler):
    backend = "claude"

    def log_message(self, fmt: str, *args) -> None:
        return

    def _send(self, code: int, payload: dict) -> None:
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        if self.path.rstrip("/") in ("/v1/models", "/models"):
            self._send(
                200,
                {
                    "object": "list",
                    "data": [{"id": self.backend, "object": "model", "owned_by": "local-cli"}],
                },
            )
            return
        self._send(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        if self.path.rstrip("/") not in ("/v1/chat/completions", "/chat/completions"):
            self._send(404, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length)
        try:
            req = json.loads(raw.decode() or "{}")
            prompt = _messages_to_prompt(req.get("messages") or [])
            text = complete(self.backend, prompt)
        except Exception as exc:
            self._send(500, {"error": str(exc)[:500]})
            return
        self._send(
            200,
            {
                "id": f"cli-{int(time.time())}",
                "object": "chat.completion",
                "model": req.get("model") or self.backend,
                "choices": [
                    {
                        "index": 0,
                        "message": {"role": "assistant", "content": text},
                        "finish_reason": "stop",
                    }
                ],
            },
        )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Local CLI judge endpoint")
    parser.add_argument("--backend", choices=BACKENDS, default="claude")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args(argv)
    Handler.backend = args.backend
    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"cli endpoint  {args.backend}  http://{args.host}:{args.port}/v1", flush=True)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
