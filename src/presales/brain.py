"""Model adapters ("brains"). Each answers: system prompt + user message + JSON schema -> JSON.

- AnthropicBrain: the Anthropic Messages API (your own key).
- ClaudeCodeBrain: the Claude Code CLI in print mode (a logged-in Claude Code). Used for the published runs.
- ReplayBrain: serves outputs saved by an earlier run, by key. No network, no key: tests, CI, `make eval`
  and the demo use it. A replay also checks that the prompt sent today is the prompt sent then.

Every call made through `Recorder` is saved with its key, prompt hash, raw output and usage, so any run
can be replayed exactly.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

# USD per 1M tokens (input, output). Source: Anthropic pricing page, checked 2026-12-14.
PRICES = {
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-opus-5-5": (4.00, 20.00),
}
CLI_ALIASES = {"claude-sonnet-5-5": "sonnet", "claude-haiku-5-5": "haiku", "claude-opus-5-5": "opus"}


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    latency_s: float = 0.0
    extra: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {"input_tokens": self.input_tokens, "output_tokens": self.output_tokens,
                "cost_usd": round(self.cost_usd, 6), "latency_s": round(self.latency_s, 3), **self.extra}


class BrainError(RuntimeError):
    pass


class Brain:
    name = "base"
    model = ""

    def complete_json(self, system: str, user: str, schema: dict, key: str) -> tuple[dict, Usage]:
        raise NotImplementedError


def cost(model: str, inp: int, out: int) -> float:
    pin, pout = PRICES.get(model, (0.0, 0.0))
    return inp / 1e6 * pin + out / 1e6 * pout


def prompt_hash(system: str, user: str) -> str:
    return hashlib.sha256((system + "\x00" + user).encode("utf-8")).hexdigest()[:16]


class AnthropicBrain(Brain):
    name = "anthropic-api"

    def __init__(self, model: str, max_tokens: int = 8000):
        try:
            import anthropic
        except ImportError as e:  # pragma: no cover
            raise BrainError("pip install 'presales-copilot[api]' to use the API adapter") from e
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise BrainError("ANTHROPIC_API_KEY is not set (see .env.example)")
        self.client = anthropic.Anthropic()
        self.model = model
        self.max_tokens = max_tokens

    def complete_json(self, system, user, schema, key):  # pragma: no cover (needs a key)
        t0 = time.monotonic()
        resp = self.client.messages.create(
            model=self.model, max_tokens=self.max_tokens, system=system,
            messages=[{"role": "user", "content": user}],
            output_config={"format": {"type": "json_schema", "schema": schema}},
        )
        text = next(b.text for b in resp.content if b.type == "text")
        u = resp.usage
        inp = u.input_tokens + (u.cache_read_input_tokens or 0) + (u.cache_creation_input_tokens or 0)
        return json.loads(text), Usage(inp, u.output_tokens, cost(self.model, inp, u.output_tokens),
                                       time.monotonic() - t0)


class ClaudeCodeBrain(Brain):
    """`claude -p` with tools off and our own system prompt. The CLI reports the API-equivalent cost."""

    name = "claude-code-cli"

    def __init__(self, model: str, timeout_s: int = 420, binary: str | None = None):
        self.model = model
        self.timeout_s = timeout_s
        self.binary = binary or shutil.which("claude") or "claude"

    def complete_json(self, system, user, schema, key):  # pragma: no cover (needs a login)
        cmd = [self.binary, "-p", "--model", CLI_ALIASES.get(self.model, self.model), "--system-prompt", system,
               "--tools", "", "--output-format", "json", "--json-schema", json.dumps(schema),
               "--no-session-persistence", "--strict-mcp-config"]
        env = {k: os.environ[k] for k in ("HOME", "PATH", "USER", "LANG") if k in os.environ}
        last_err: Exception | None = None
        for attempt in range(3):
            t0 = time.monotonic()
            try:
                proc = subprocess.run(cmd, input=user, capture_output=True, text=True, timeout=self.timeout_s,
                                      env=env)
            except subprocess.TimeoutExpired:
                last_err = BrainError(f"timeout after {self.timeout_s}s")
                time.sleep(3 + attempt * 5)
                continue
            latency = time.monotonic() - t0
            try:
                out = json.loads(proc.stdout)
            except json.JSONDecodeError:
                last_err = BrainError(f"CLI returned non-JSON: {proc.stdout[:200]} {proc.stderr[:200]}")
                time.sleep(3 + attempt * 5)
                continue
            if out.get("is_error"):
                last_err = BrainError(f"CLI error: {str(out.get('result'))[:300]}")
                time.sleep(3 + attempt * 5)
                continue
            data = out.get("structured_output")
            if data is None:
                data = _parse_json_text(out.get("result", ""))
            u = out.get("usage", {})
            inp = (u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0)
                   + u.get("cache_creation_input_tokens", 0))
            return data, Usage(inp, u.get("output_tokens", 0), float(out.get("total_cost_usd") or 0.0), latency,
                               {"api_s": round((out.get("duration_api_ms") or 0) / 1000, 3)})
        raise last_err or BrainError("CLI failed")


def _parse_json_text(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < 0:
        raise BrainError(f"no JSON object in model output: {text[:200]}")
    return json.loads(text[start:end + 1])


class ReplayBrain(Brain):
    """Serves the outputs saved in `<run dir>/model_calls.jsonl` by key."""

    name = "replay"

    def __init__(self, calls: dict[str, dict], model: str = "replay", strict_prompt: bool = True):
        self.calls = calls
        self.model = model
        self.strict_prompt = strict_prompt

    def complete_json(self, system, user, schema, key):
        saved = self.calls.get(key)
        if saved is None:
            raise BrainError(f"no saved model output for {key}")
        if self.strict_prompt and saved.get("prompt_sha") != prompt_hash(system, user):
            raise BrainError(f"the prompt for {key} changed since the saved run (replay would not be the same)")
        u = saved.get("usage", {})
        return saved["raw"], Usage(u.get("input_tokens", 0), u.get("output_tokens", 0), u.get("cost_usd", 0.0),
                                   u.get("latency_s", 0.0), {"api_s": u.get("api_s", 0.0)})


def load_calls(path: Path) -> dict[str, dict]:
    calls: dict[str, dict] = {}
    if path.exists():
        for line in path.read_text("utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                calls[rec["key"]] = rec
    return calls


class CacheBrain(Brain):
    """Reuses a saved output when the key and the exact prompt match; otherwise asks the live brain.
    Lets a run resume after an interruption without paying twice."""

    def __init__(self, live: Brain, calls: dict[str, dict]):
        self.live, self.calls, self.model, self.name = live, calls, live.model, live.name
        self.reused = 0

    def complete_json(self, system, user, schema, key):
        saved = self.calls.get(key)
        if saved and saved.get("prompt_sha") == prompt_hash(system, user) and saved.get("model") == self.model:
            self.reused += 1
            u = saved.get("usage", {})
            return saved["raw"], Usage(u.get("input_tokens", 0), u.get("output_tokens", 0), u.get("cost_usd", 0.0),
                                       u.get("latency_s", 0.0), {"api_s": u.get("api_s", 0.0), "reused": True})
        return self.live.complete_json(system, user, schema, key)


class Recorder:
    """Wraps a brain; remembers every call (for replay files and cost totals). Thread-safe.
    With `log`, each record is also appended to that file as soon as it arrives."""

    def __init__(self, brain: Brain, role: str, log: Path | None = None):
        self.brain = brain
        self.role = role
        self.records: list[dict] = []
        self._lock = threading.Lock()
        self.log = log

    @property
    def model(self) -> str:
        return self.brain.model

    def __call__(self, system: str, user: str, schema: dict, key: str) -> dict:
        raw, usage = self.brain.complete_json(system, user, schema, key)
        rec = {"key": key, "role": self.role, "model": self.brain.model, "prompt_sha": prompt_hash(system, user),
               "raw": raw, "usage": usage.as_dict()}
        with self._lock:
            self.records.append(rec)
            if self.log is not None:
                self.log.parent.mkdir(parents=True, exist_ok=True)
                with self.log.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return raw


def make_brain(kind: str, model: str, replay: dict[str, dict] | None = None) -> Brain:
    kind = kind.lower()
    if kind in ("api", "anthropic"):
        return AnthropicBrain(model)
    if kind in ("cli", "claude-code"):
        return ClaudeCodeBrain(model)
    if kind == "replay":
        return ReplayBrain(replay or {}, model)
    raise ValueError(f"unknown brain: {kind}")
