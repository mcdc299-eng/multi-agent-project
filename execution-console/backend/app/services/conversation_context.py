from __future__ import annotations

import re

from app.db import get_connection

from app.services.provider_run_store import list_provider_runs
from app.services.run_store import get_run, list_prior_runs_in_conversation


def _strip_for_context(text: str, max_len: int) -> str:
    """Remove heading noise; keep a bounded plain excerpt (no provider ids in source text)."""
    lines_out: list[str] = []
    for ln in text.splitlines():
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        if s.startswith("```"):
            continue
        lines_out.append(s)
    blob = " ".join(lines_out)
    blob = re.sub(r"\s+", " ", blob).strip()
    if len(blob) <= max_len:
        return blob
    return blob[: max_len - 1] + "…"


def build_conversation_context(run_id: str, max_turns: int = 3) -> str:
    """
    Prior turns only (excludes current run.raw_ask). Natural-language excerpts; no reframe text or run ids.
    """
    current = get_run(run_id)
    priors = list_prior_runs_in_conversation(current, max_turns)
    if not priors:
        return ""
    blocks: list[str] = []
    for prun in priors:
        blocks.append(f"User: {prun.raw_ask.strip()}")
        prs = list_provider_runs(prun.id)
        excerpts: list[str] = []
        for pr in prs:
            if pr.status in ("success", "ok") and pr.output:
                excerpts.append(_strip_for_context(pr.output, 360))
        if excerpts:
            blocks.append("Earlier perspectives (short excerpts): " + " · ".join(excerpts[:4]))
        # Include recent actual deliberation results, not internal prompts or reasoning.
        with get_connection() as conn:
            rows = conn.execute("SELECT phase,output FROM deliberation_messages WHERE run_id=? AND status='success' ORDER BY id DESC LIMIT 3", (prun.id,)).fetchall()
        for row in reversed(rows):
            if row["output"]:
                label = "Earlier synthesis" if row["phase"] == "synthesis" else "Earlier peer review"
                blocks.append(f"{label} (short excerpt): " + _strip_for_context(row["output"], 360))
        blocks.append("")
    text = "\n".join(blocks).strip()
    return text[:6000]


def build_fanout_user_prompt(run_id: str, raw_ask: str) -> str:
    ctx = build_conversation_context(run_id, max_turns=3)
    msg = (raw_ask or "").strip()
    if not ctx:
        return msg
    return f"Conversation so far:\n{ctx}\n\nCurrent user message:\n{msg}"
