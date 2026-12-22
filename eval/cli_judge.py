"""Judge calls through a logged-in local CLI, not a single hosted API.

The harness picks the backend from judge.yaml `provider`. `google` stays the
hosted path in llm.py. `grok` (Grok Build; `cursor` is the same CLI), `claude`,
and `pi` answer here. Each call runs in a temp directory.

Grok Build does not see `--prompt-json` image blocks: a solid green PNG came
back as black, then as a dark UI. The same image is read correctly when it is
written into that directory and the CLI is allowed only the Read tool. Text
calls keep tools off. A source hunt copies the world into the temp directory
and likewise allows only Read.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from pydantic import BaseModel

PROVIDERS = ("grok", "cursor", "claude", "pi")
_GROK = {"grok", "cursor"}


def _which(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise FileNotFoundError(f"{name} is not on PATH")
    return path


def _stage_images(cwd: Path, images: list[Path]) -> list[str]:
    names = []
    for i, src in enumerate(images):
        suffix = src.suffix.lower() if src.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"} else ".png"
        name = f"frame_{i:02d}{suffix}"
        shutil.copy2(src, cwd / name)
        names.append(name)
    return names


def _grok_text(payload_text: str) -> str:
    try:
        payload = json.loads(payload_text)
    except json.JSONDecodeError:
        return payload_text
    if payload.get("is_error") or payload.get("stopReason") in {"cancelled", "error"}:
        raise RuntimeError(f"grok stopped ({payload.get('stopReason')}): {str(payload.get('text') or '')[:400]}")
    return str(payload.get("text") or payload.get("result") or payload_text)


def complete(
    provider: str,
    prompt: str,
    images: list[Path] | None = None,
    timeout: int = 300,
    source_text: str | None = None,
) -> str:
    env = os.environ.copy()
    for key in ("OPENROUTER_API_KEY", "GOOGLE_API_KEY", "NVIDIA_API_KEY", "LANGSMITH_API_KEY"):
        env.pop(key, None)
    images = [Path(p) for p in (images or [])]
    with tempfile.TemporaryDirectory(prefix="wb-cli-judge-") as tmp:
        cwd = Path(tmp)
        if provider in _GROK:
            names = _stage_images(cwd, images) if images else []
            if source_text is not None:
                (cwd / "world.html").write_text(source_text, encoding="utf-8")
            if names or source_text is not None:
                bits = []
                if names:
                    bits.append("Read these image files in the current directory, in order: " + ", ".join(names) + ".")
                    bits.append("Judge only what those images show.")
                if source_text is not None:
                    bits.append("Read world.html in the current directory. Quote only lines that are really in that file.")
                bits.append("Do not use any other tool.")
                prompt = "\n".join(bits) + "\n\n" + prompt
            cmd = [
                _which("grok"),
                "-p",
                prompt,
                "--tools",
                "Read" if (names or source_text is not None) else "",
                "--permission-mode",
                "dontAsk",
                "--disable-web-search",
                "--max-turns",
                "8" if (names or source_text is not None) else "3",
                "--output-format",
                "json",
                "--verbatim",
                "--no-memory",
                "--no-subagents",
                "--no-plan",
            ]
        elif provider == "claude":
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
            if images:
                prompt = prompt + "\n\nImages were requested, but this Claude CLI path is text-only in the current bridge."
                cmd[-1] = prompt
        elif provider == "pi":
            cmd = [
                _which("pi"),
                "-p",
                "--no-tools",
                "--no-session",
                "--no-context-files",
                "--no-skills",
                "--thinking",
                "off",
                prompt,
            ]
        else:
            raise ValueError(f"unknown CLI provider {provider!r}")
        proc = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout)
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()[:800]
        raise RuntimeError(f"{provider} exited {proc.returncode}: {err}")
    text = (proc.stdout or "").strip()
    if provider in _GROK:
        text = _grok_text(text)
    return text.strip()


def invoke(
    schema: type[BaseModel],
    prompt: str,
    images: list[Path] | None,
    provider: str,
    source_text: str | None = None,
) -> BaseModel:
    schema_text = json.dumps(schema.model_json_schema(), indent=2)
    full = (
        prompt
        + "\n\nReturn JSON only, no markdown, matching this schema:\n"
        + schema_text
    )
    text = complete(provider, full, images, source_text=source_text)
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        raise ValueError(f"{provider} reply was not JSON: {text[:500]}")
    return schema.model_validate(json.loads(text[start : end + 1]))
