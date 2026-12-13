#!/usr/bin/env python3
"""Update data/signals.json and render assets/signal-log.svg from sanitized issue signals."""

from __future__ import annotations

import argparse
import html
import json
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SIGNALS_PATH = ROOT / "data" / "signals.json"
OUTPUT_SVG = ROOT / "assets" / "signal-log.svg"
MAX_MESSAGE_LEN = 80
MAX_ENTRIES = 5
MANILA_TZ = timezone(timedelta(hours=8))

ALLOWED_MOODS = ("⚡", "🔥", "👾", "🛰️", "🌙", "🚀", "💜")
MOOD_ALIASES = {"🛰": "🛰️"}

SIGNAL_PREFIX_RE = re.compile(r"^\s*\[signal\]\s*[:\-–—]?\s*", re.IGNORECASE)
SCRIPT_STYLE_RE = re.compile(r"<(script|style)\b[^>]*>.*?</\1>", re.IGNORECASE | re.DOTALL)
HTML_TAG_RE = re.compile(r"<[^>]*>")
MD_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
MD_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")
URL_RE = re.compile(
    r"(?:https?://\S+|www\.\S+|(?:t\.co|bit\.ly|tinyurl\.com|goo\.gl)/\S+|"
    r"\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|net|org|io|dev|app|xyz|gg|ly|co)/\S*)",
    re.IGNORECASE,
)
CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f`]+")
WHITESPACE_RE = re.compile(r"\s+")


def sanitize_message(raw_title: str) -> tuple[str | None, str]:
    """Validate and sanitize a [SIGNAL] issue title down to <=80 safe plain chars."""
    if not raw_title or not SIGNAL_PREFIX_RE.match(raw_title):
        return None, "Title must start with [SIGNAL]."

    text = SIGNAL_PREFIX_RE.sub("", raw_title, count=1)
    if "replace with your message" in text.lower():
        return None, "Placeholder message was not replaced."

    text = MD_IMAGE_RE.sub(" ", text)
    text = MD_LINK_RE.sub(r"\1", text)
    text = SCRIPT_STYLE_RE.sub(" ", text)
    text = HTML_TAG_RE.sub(" ", text)
    text = URL_RE.sub(" ", text)
    text = CONTROL_CHARS_RE.sub(" ", text)
    text = WHITESPACE_RE.sub(" ", text).strip()

    if not text:
        return None, "Signal message is empty after sanitization."

    if len(text) > MAX_MESSAGE_LEN:
        text = text[:MAX_MESSAGE_LEN].rstrip()

    return text, "ok"


def _find_first_mood(text: str) -> str | None:
    best_idx = None
    best_mood = None
    candidates = list(ALLOWED_MOODS) + list(MOOD_ALIASES.keys())
    for token in candidates:
        idx = text.find(token)
        if idx != -1 and (best_idx is None or idx < best_idx):
            best_idx = idx
            best_mood = MOOD_ALIASES.get(token, token)
    return best_mood


def extract_mood(raw_body: str) -> str:
    """Extract an allowlisted mood emoji, handling pre-filled template lines cleanly."""
    if not raw_body:
        return "⚡"

    for line in raw_body.splitlines():
        if "mood" in line.lower() and ":" in line:
            after_colon = line.split(":", 1)[1]
            picked = _find_first_mood(after_colon)
            if picked:
                return picked

    picked = _find_first_mood(raw_body)
    return picked or "⚡"


def upsert_signal(
    signals: list[dict[str, str]],
    author: str,
    mood: str,
    message: str,
    date_str: str,
    max_entries: int = MAX_ENTRIES,
) -> list[dict[str, str]]:
    """Enforce 1 active slot per GitHub author (case-insensitive) and cap at max_entries."""
    clean_author = (author or "anonymous").strip().lstrip("@")[:24] or "anonymous"
    clean_mood = mood if mood in ALLOWED_MOODS else "⚡"
    clean_date = (date_str or datetime.now(MANILA_TZ).strftime("%Y-%m-%d"))[:10]

    filtered = [
        entry
        for entry in signals
        if str(entry.get("author", "")).strip().lower() != clean_author.lower()
    ]
    updated = [
        {
            "author": clean_author,
            "mood": clean_mood,
            "message": message[:MAX_MESSAGE_LEN],
            "date": clean_date,
        }
    ] + filtered
    return updated[:max_entries]


def render_svg(signals: list[dict[str, str]]) -> str:
    """Render the dark obsidian Terminal Signal Log SVG (840x248)."""
    rows_svg = []
    visible = signals[:MAX_ENTRIES]
    for idx, entry in enumerate(visible):
        y = 76 + idx * 29
        date_val = html.escape(str(entry.get("date", ""))[:10], quote=True)
        mood_val = html.escape(str(entry.get("mood", "⚡")), quote=True)
        author_raw = str(entry.get("author", "anonymous"))[:16]
        author_val = html.escape(f"@{author_raw}", quote=True)
        msg_val = html.escape(str(entry.get("message", ""))[:MAX_MESSAGE_LEN], quote=True)

        row_bg = "#141020" if idx % 2 == 0 else "#100d19"
        rows_svg.append(
            f'  <rect x="18" y="{y - 17}" width="804" height="24" rx="6" fill="{row_bg}" />'
        )
        rows_svg.append(
            f'  <text x="28" y="{y - 1}" class="mono" font-size="10.5" clip-path="url(#rowClip)">'
            f'<tspan fill="#7c7096">[{date_val}]</tspan>'
            f'<tspan fill="#f4f1fa">  {mood_val} </tspan>'
            f'<tspan fill="#f23d92" font-weight="700">{author_val}</tspan>'
            f'<tspan fill="#7c7096">: </tspan>'
            f'<tspan fill="#d8d2e6">{msg_val}</tspan>'
            f"</text>"
        )

    count_label = f"{len(visible)} / {MAX_ENTRIES} LOGGED"
    rows_joined = "\n".join(rows_svg)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="840" height="248" viewBox="0 0 840 248" role="img" aria-label="Terminal Signal Log">
  <defs>
    <linearGradient id="sigGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#E21B22" />
      <stop offset="48%" stop-color="#F23D92" />
      <stop offset="100%" stop-color="#69208E" />
    </linearGradient>
    <clipPath id="rowClip">
      <rect x="24" y="48" width="790" height="162" />
    </clipPath>
    <style>
      .mono {{ font-family: 'JetBrains Mono', 'Fira Code', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }}
      @keyframes sigBlink {{
        0%, 49% {{ opacity: 1; }}
        50%, 100% {{ opacity: 0; }}
      }}
      .sig-cursor {{ animation: sigBlink 1.1s steps(1, end) infinite; }}
    </style>
  </defs>

  <rect x="2" y="2" width="836" height="244" rx="14" fill="#0b0a10" stroke="#2b1c3d" stroke-width="1.3" />
  <rect x="2" y="2" width="836" height="36" rx="14" fill="#110e1a" />
  <rect x="2" y="24" width="836" height="14" fill="#110e1a" />
  <line x1="2" y1="38" x2="838" y2="38" stroke="#2b1c3d" stroke-width="1" />
  <rect x="24" y="2" width="792" height="2" rx="1" fill="url(#sigGrad)" />

  <circle cx="24" cy="20" r="4.5" fill="#E21B22" />
  <circle cx="40" cy="20" r="4.5" fill="#F23D92" />
  <circle cx="56" cy="20" r="4.5" fill="#69208E" />
  <text x="74" y="24" class="mono" font-size="11.5" font-weight="700" fill="#f4f1fa" letter-spacing="0.9">SIGNAL_LOG // RECENT TRANSMISSIONS</text>
  <text x="816" y="24" text-anchor="end" class="mono" font-size="10.5" fill="#7c7096">{count_label}</text>

{rows_joined}

  <line x1="20" y1="210" x2="820" y2="210" stroke="#201630" stroke-width="1" />
  <text x="28" y="230" class="mono" font-size="11"><tspan fill="#f23d92">&gt;</tspan><tspan fill="#7c7096"> awaiting next transmission</tspan></text>
  <rect x="220" y="220" width="7" height="12" rx="1" fill="#F71746" class="sig-cursor" />
</svg>
"""


def load_signals(path: Path = SIGNALS_PATH) -> list[dict[str, str]]:
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return data if isinstance(data, list) else []


def save_signals(signals: list[dict[str, str]], path: Path = SIGNALS_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(signals, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def write_github_output(status: str, reason: str) -> None:
    output_file = os.environ.get("GITHUB_OUTPUT")
    if not output_file:
        return
    with open(output_file, "a", encoding="utf-8") as fh:
        fh.write(f"status={status}\n")
        fh.write(f"reason={reason}\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Update and render the Terminal Signal Log.")
    parser.add_argument("--render-only", action="store_true", help="Only render SVG from data/signals.json.")
    args = parser.parse_args()

    signals = load_signals()
    if args.render_only:
        OUTPUT_SVG.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT_SVG.write_text(render_svg(signals), encoding="utf-8")
        print(f"Rendered {OUTPUT_SVG} ({len(signals)} entries)")
        return 0

    raw_title = os.environ.get("ISSUE_TITLE", "")
    raw_body = os.environ.get("ISSUE_BODY", "")
    author = os.environ.get("ISSUE_AUTHOR", "")
    created_at = os.environ.get("ISSUE_CREATED_AT", "")

    cleaned, reason = sanitize_message(raw_title)
    if cleaned is None:
        write_github_output("rejected", reason)
        print(json.dumps({"status": "rejected", "reason": reason}))
        return 0

    date_str = (
        created_at[:10]
        if len(created_at) >= 10 and created_at[4] == "-"
        else datetime.now(MANILA_TZ).strftime("%Y-%m-%d")
    )
    mood = extract_mood(raw_body)
    updated = upsert_signal(signals, author=author, mood=mood, message=cleaned, date_str=date_str)
    save_signals(updated)
    OUTPUT_SVG.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_SVG.write_text(render_svg(updated), encoding="utf-8")

    write_github_output("accepted", "Signal logged.")
    print(json.dumps({"status": "accepted", "author": author, "mood": mood, "message": cleaned}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
