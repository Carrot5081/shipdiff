"""Unit tests for UTF-16 offset calculation with emoji surrogate pairs & L1 gate."""

from __future__ import annotations

import pytest

from shipdiff.schemas import ExtractionResult, compute_utf16_offsets, verify_extraction_l1


def _js_slice(text: str, utf16_start: int, utf16_end: int) -> str:
    """Exact Python simulation of JavaScript String.prototype.slice(start, end) in UTF-16."""
    raw = text.encode("utf-16-le")
    return raw[utf16_start * 2 : utf16_end * 2].decode("utf-16-le")


@pytest.mark.parametrize(
    ("full_text", "quote"),
    [
        # Leading emojis before CJK + quote
        ("😡🔥💀更新后直接闪退，导出4K必崩！", "导出4K必崩"),
        # Emojis INSIDE the quote
        ("太烂了😡🔥根本连不上蓝牙", "😡🔥根本连不上"),
        # Trailing emojis inside mixed EN/CJK
        ("Worst update ever! Export crashes💀🔥 真的无语", "Export crashes💀🔥"),
        # Multiple leading/middle surrogate pairs (each emoji = 1 Python char, 2 UTF-16 units)
        ("😡🔥💀 结算延迟 ORD-123456 急死我了😭", "结算延迟 ORD-123456 急死我了😭"),
        # Pure ASCII baseline
        ("Paywall blocked my saved video after export.", "blocked my saved video"),
        # Leading quote starting at index 0 with emoji
        ("💀Bluetooth keeps disconnecting", "💀Bluetooth keeps disconnecting"),
    ],
)
def test_utf16_offsets_match_js_slice(full_text: str, quote: str) -> None:
    res = compute_utf16_offsets(full_text, quote)
    assert res is not None
    py_s, py_e, u16_s, u16_e = res

    assert full_text[py_s:py_e] == quote
    assert _js_slice(full_text, u16_s, u16_e) == quote

    # When emoji appears BEFORE quote, UTF-16 start strictly exceeds Python code-point start!
    has_non_bmp_before = any(ord(ch) > 0xFFFF for ch in full_text[:py_s])
    if has_non_bmp_before:
        assert u16_s > py_s
    # When emoji appears INSIDE quote, UTF-16 span strictly exceeds Python length!
    has_non_bmp_inside = any(ord(ch) > 0xFFFF for ch in quote)
    if has_non_bmp_inside:
        assert (u16_e - u16_s) > (py_e - py_s)


def test_l1_gate_passes_emoji_and_rejects_ghost_quote() -> None:
    text = "😡🔥升级后导出4K视频100%崩溃💀太耽误交付了"
    good = ExtractionResult(
        record_id="r-emoji",
        matchup_id="capcut_vs_filmora",
        model_backend="test",
        category="stability_performance",
        sub_issue="export_crash",
        severity="critical",
        lifecycle_stage="post_update_regression",
        sentiment="negative",
        verbatim_quote="导出4K视频100%崩溃💀",
        confidence=0.95,
    )
    chk = verify_extraction_l1(text, good)
    assert chk.passed is True
    assert chk.quote_start_py == 5
    assert chk.quote_start_utf16 == 7  # 2 emojis ahead add +2 UTF-16 units!
    assert _js_slice(text, chk.quote_start_utf16, chk.quote_end_utf16) == good.verbatim_quote

    ghost = good.model_copy(update={"verbatim_quote": "导出1080P偶尔卡顿"})
    chk_ghost = verify_extraction_l1(text, ghost)
    assert chk_ghost.passed is False
    assert "ghost_quote" in (chk_ghost.error or "")

    bad_tax = good.model_copy(update={"category": "hallucinated_category"})
    chk_bad_tax = verify_extraction_l1(text, bad_tax)
    assert chk_bad_tax.passed is False
    assert "invalid category" in (chk_bad_tax.error or "")
