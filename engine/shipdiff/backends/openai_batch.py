"""Production OpenAI Batch API JSONL generator and response parser.

Uses Structured Outputs (`strict: true`, `json_schema`) and a static, versioned
system prompt prefix so OpenAI Prompt Caching hits across every batch request.
Unit-testable completely offline without a live API key.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

from shipdiff import taxonomy


def _record_field(rec: Any, key: str, default: Any = None) -> Any:
    if isinstance(rec, dict):
        return rec.get(key, default)
    return getattr(rec, key, default)


def build_static_system_prompt() -> str:
    """Return the immutable system prompt prefix anchored to taxonomy version."""
    categories = ", ".join(taxonomy.CATEGORIES)
    sub_issues = ", ".join(taxonomy.SUB_ISSUES)
    severities = ", ".join(taxonomy.SEVERITIES)
    lifecycle = ", ".join(taxonomy.LIFECYCLE_STAGES)
    sentiments = ", ".join(taxonomy.SENTIMENTS)

    return (
        f"You are a deterministic product-feedback attribution extractor "
        f"(ShipDiff taxonomy {taxonomy.TAXONOMY_VERSION}).\n"
        "Classify each user review strictly using the fixed enums below.\n"
        f"- category: [{categories}]\n"
        f"- sub_issue: [{sub_issues}]\n"
        f"- severity: [{severities}]\n"
        f"- lifecycle_stage: [{lifecycle}]\n"
        f"- sentiment: [{sentiments}]\n"
        "Ground-truth rules:\n"
        "1. `verbatim_quote` MUST be an exact, contiguous, character-for-character substring "
        "copied directly from `full_text` (no paraphrasing, no ellipses, no translation).\n"
        "2. If a review is vague, sarcastic without clear root cause, spam, or insufficient to "
        "attribute reliably, set `category='ABSTAIN'`, `sub_issue='abstain_ambiguous'`.\n"
        "3. Mark `is_ironic_or_implicit=true` whenever the sentiment is conveyed via irony, "
        "sarcasm, or indirect complaint (e.g., praising a crash or rating 5★ with a complaint).\n"
        "4. Write concise, neutral, factual `summary_zh` and `summary_en` without hype or slang.\n"
        "5. Output strictly conforming JSON with no extra keys."
    )


def build_extraction_json_schema() -> dict[str, Any]:
    """Build OpenAI Structured Outputs strict JSON schema from taxonomy v1.0.0."""
    return {
        "name": "shipdiff_extraction",
        "strict": True,
        "schema": {
            "type": "object",
            "additionalProperties": False,
            "required": [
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
            ],
            "properties": {
                "record_id": {"type": "string"},
                "category": {"type": "string", "enum": list(taxonomy.CATEGORIES)},
                "sub_issue": {"type": "string", "enum": list(taxonomy.SUB_ISSUES)},
                "severity": {"type": "string", "enum": list(taxonomy.SEVERITIES)},
                "lifecycle_stage": {
                    "type": "string",
                    "enum": list(taxonomy.LIFECYCLE_STAGES),
                },
                "sentiment": {"type": "string", "enum": list(taxonomy.SENTIMENTS)},
                "verbatim_quote": {"type": "string"},
                "summary_zh": {"type": "string"},
                "summary_en": {"type": "string"},
                "confidence": {"type": "number", "minimum": 0.0, "maximum": 1.0},
                "is_ironic_or_implicit": {"type": "boolean"},
            },
        },
    }


def format_record_user_prompt(rec: Any) -> str:
    """Format a single record into a compact deterministic user message."""
    payload = {
        "record_id": _record_field(rec, "record_id"),
        "source": _record_field(rec, "source"),
        "market": _record_field(rec, "market"),
        "lang": _record_field(rec, "lang"),
        "rating": _record_field(rec, "rating"),
        "version": _record_field(rec, "version"),
        "full_text": _record_field(rec, "full_text") or "",
    }
    return json.dumps(payload, ensure_ascii=False)


def build_batch_request_line(
    rec: Any,
    model: str = "gpt-4.1-mini",
    custom_id: str | None = None,
    system_prompt: str | None = None,
    json_schema: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Create one OpenAI Batch API JSONL request object."""
    rid = str(_record_field(rec, "record_id"))
    cid = custom_id or f"shipdiff:{rid}"
    sys_msg = system_prompt if system_prompt is not None else build_static_system_prompt()
    schema = json_schema if json_schema is not None else build_extraction_json_schema()

    return {
        "custom_id": cid,
        "method": "POST",
        "url": "/v1/chat/completions",
        "body": {
            "model": model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": sys_msg},
                {"role": "user", "content": format_record_user_prompt(rec)},
            ],
            "response_format": {
                "type": "json_schema",
                "json_schema": schema,
            },
        },
    }


def write_openai_batch_jsonl(
    records: Iterable[Any],
    out_path: str | Path,
    model: str = "gpt-4.1-mini",
) -> int:
    """Write OpenAI Batch API request JSONL file; returns number of lines written."""
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    sys_msg = build_static_system_prompt()
    schema = build_extraction_json_schema()

    count = 0
    with path.open("w", encoding="utf-8") as fh:
        for rec in records:
            line = build_batch_request_line(
                rec, model=model, system_prompt=sys_msg, json_schema=schema
            )
            fh.write(json.dumps(line, ensure_ascii=False) + "\n")
            count += 1
    return count


def _strip_code_fence(text: str) -> str:
    stripped = text.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if len(lines) >= 2 and lines[-1].strip() == "```":
            return "\n".join(lines[1:-1]).strip()
    return stripped


def parse_openai_batch_response_line(
    raw_line: str,
) -> tuple[dict[str, Any] | None, str | None]:
    """Parse one OpenAI Batch API output JSONL line.

    Returns `(parsed_extraction_dict, error_message)`.
    """
    try:
        envelope = json.loads(raw_line)
    except json.JSONDecodeError as exc:
        return None, f"invalid_envelope_json: {exc}"

    custom_id = str(envelope.get("custom_id") or "")
    fallback_rid = custom_id.split("shipdiff:", 1)[1] if custom_id.startswith("shipdiff:") else custom_id

    if envelope.get("error"):
        return None, f"batch_error({fallback_rid}): {envelope['error']}"

    response = envelope.get("response") or {}
    status_code = response.get("status_code")
    if status_code is not None and int(status_code) >= 400:
        return None, f"http_error({fallback_rid}): status={status_code}"

    body = response.get("body") or {}
    choices = body.get("choices") or []
    if not choices:
        return None, f"empty_choices({fallback_rid})"

    message = choices[0].get("message") or {}
    if message.get("refusal"):
        return None, f"model_refusal({fallback_rid}): {message['refusal']}"

    content = message.get("content")
    if not isinstance(content, str) or not content.strip():
        return None, f"empty_content({fallback_rid})"

    try:
        payload = json.loads(_strip_code_fence(content))
    except json.JSONDecodeError as exc:
        return None, f"invalid_payload_json({fallback_rid}): {exc}"

    if not isinstance(payload, dict):
        return None, f"payload_not_object({fallback_rid})"

    if not payload.get("record_id") and fallback_rid:
        payload["record_id"] = fallback_rid

    return payload, None


def parse_openai_batch_response_jsonl(
    in_path: str | Path,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Parse an entire OpenAI Batch API output JSONL file."""
    path = Path(in_path)
    parsed: list[dict[str, Any]] = []
    errors: list[str] = []

    with path.open("r", encoding="utf-8") as fh:
        for lineno, line in enumerate(fh, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            item, err = parse_openai_batch_response_line(stripped)
            if err is not None:
                errors.append(f"line {lineno}: {err}")
            elif item is not None:
                parsed.append(item)

    return parsed, errors
