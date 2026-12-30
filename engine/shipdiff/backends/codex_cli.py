"""Local Codex CLI extraction adapter with explicit rate-limit and timeout guards.

Points to `/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex` by default
and supports dependency-injected subprocess execution for deterministic unit tests.
"""

from __future__ import annotations

import json
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from shipdiff.backends.openai_batch import (
    build_static_system_prompt,
    format_record_user_prompt,
)

DEFAULT_CODEX_BIN = "/Applications/ChatGPT.app/Contents/Resources/codex-cli/bin/codex"


class RateLimitExceeded(RuntimeError):
    """Raised when the Codex CLI call budget (`max_calls`) is exhausted."""


class CodexExecutionError(RuntimeError):
    """Raised when Codex CLI fails, times out, or emits invalid JSON."""


@dataclass
class RateLimitConfig:
    max_calls: int = 50
    min_interval_sec: float = 1.5
    timeout_sec: float = 90.0


def extract_json_object(text: str) -> dict[str, Any]:
    """Extract the first valid JSON object from raw CLI output."""
    stripped = text.strip()
    if not stripped:
        raise CodexExecutionError("Empty response from Codex CLI")

    # Handle fenced JSON blocks first
    if "```" in stripped:
        parts = stripped.split("```")
        for idx in range(1, len(parts), 2):
            block = parts[idx].strip()
            if block.lower().startswith("json"):
                block = block[4:].strip()
            if block.startswith("{") and block.endswith("}"):
                try:
                    parsed = json.loads(block)
                    if isinstance(parsed, dict):
                        return parsed
                except json.JSONDecodeError:
                    continue

    # Direct JSON parse
    if stripped.startswith("{") and stripped.endswith("}"):
        parsed = json.loads(stripped)
        if isinstance(parsed, dict):
            return parsed

    # Fallback: locate outermost {...}
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start != -1 and end > start:
        parsed = json.loads(stripped[start : end + 1])
        if isinstance(parsed, dict):
            return parsed

    raise CodexExecutionError(f"Could not parse JSON object from Codex output: {stripped[:200]}")


def _validate_required_keys(payload: dict[str, Any]) -> None:
    required = {
        "record_id",
        "category",
        "sub_issue",
        "severity",
        "lifecycle_stage",
        "sentiment",
        "verbatim_quote",
        "summary_zh",
        "summary_en",
        "confidence",
        "is_ironic_or_implicit",
    }
    missing = sorted(required - set(payload.keys()))
    if missing:
        raise CodexExecutionError(f"Codex JSON missing required keys: {missing}")


class CodexCLIRunner:
    """Rate-limited wrapper around the local Codex CLI binary."""

    def __init__(
        self,
        codex_bin: str | Path = DEFAULT_CODEX_BIN,
        config: RateLimitConfig | None = None,
        runner_fn: Callable[..., subprocess.CompletedProcess[str]] | None = None,
        clock_fn: Callable[[], float] | None = None,
        sleep_fn: Callable[[float], None] | None = None,
    ) -> None:
        self.codex_bin = str(codex_bin)
        self.config = config or RateLimitConfig()
        self._runner_fn = runner_fn or subprocess.run
        self._clock_fn = clock_fn or time.monotonic
        self._sleep_fn = sleep_fn or time.sleep
        self.calls_made = 0
        self._last_call_ts: float | None = None

    def _enforce_rate_limit(self) -> None:
        if self.calls_made >= self.config.max_calls:
            raise RateLimitExceeded(
                f"Codex CLI call budget exceeded: {self.calls_made}/{self.config.max_calls}"
            )
        now = self._clock_fn()
        if self._last_call_ts is not None:
            elapsed = now - self._last_call_ts
            wait = self.config.min_interval_sec - elapsed
            if wait > 0:
                self._sleep_fn(wait)
                now = self._clock_fn()
        self._last_call_ts = now
        self.calls_made += 1

    def build_prompt(self, record: Any) -> str:
        return (
            f"{build_static_system_prompt()}\n\n"
            "Return ONLY a single JSON object (no markdown commentary) for this record:\n"
            f"{format_record_user_prompt(record)}"
        )

    def extract_record(self, record: Any) -> dict[str, Any]:
        """Run one rate-limited Codex CLI extraction and return validated JSON dict."""
        self._enforce_rate_limit()
        prompt = self.build_prompt(record)
        cmd = [self.codex_bin, "exec", "--sandbox", "read-only", prompt]

        try:
            proc = self._runner_fn(
                cmd,
                capture_output=True,
                text=True,
                timeout=self.config.timeout_sec,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise CodexExecutionError(
                f"Codex CLI timed out after {self.config.timeout_sec}s"
            ) from exc
        except FileNotFoundError as exc:
            raise CodexExecutionError(f"Codex CLI binary not found: {self.codex_bin}") from exc

        if proc.returncode != 0:
            stderr = (proc.stderr or "").strip()
            raise CodexExecutionError(
                f"Codex CLI exited with code {proc.returncode}: {stderr[:300]}"
            )

        try:
            payload = extract_json_object(proc.stdout or "")
        except json.JSONDecodeError as exc:
            raise CodexExecutionError(f"Invalid JSON from Codex CLI: {exc}") from exc

        _validate_required_keys(payload)
        return payload
