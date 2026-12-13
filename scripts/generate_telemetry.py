#!/usr/bin/env python3
"""Generate assets/telemetry.svg from Manila local time, Open-Meteo, and public GitHub events."""

from __future__ import annotations

import html
import json
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_SVG = ROOT / "assets" / "telemetry.svg"
GITHUB_USER = "Herodot0s"
PROFILE_REPO = "Herodot0s/Herodot0s"
MANILA_TZ = timezone(timedelta(hours=8))

OPEN_METEO_URL = (
    "https://api.open-meteo.com/v1/forecast"
    "?latitude=14.5995&longitude=120.9842"
    "&current=temperature_2m,apparent_temperature,weather_code,is_day"
    "&timezone=Asia%2FManila"
)
PUBLIC_EVENTS_URL = f"https://api.github.com/users/{GITHUB_USER}/events/public?per_page=15"

WMO_CODES: dict[int, str] = {
    0: "Clear Sky",
    1: "Mainly Clear",
    2: "Partly Cloudy",
    3: "Overcast",
    45: "Foggy",
    48: "Rime Fog",
    51: "Light Drizzle",
    53: "Drizzle",
    55: "Dense Drizzle",
    56: "Freezing Drizzle",
    57: "Heavy Freezing Drizzle",
    61: "Light Rain",
    63: "Moderate Rain",
    65: "Heavy Rain",
    66: "Freezing Rain",
    67: "Heavy Freezing Rain",
    71: "Light Snow",
    73: "Moderate Snow",
    75: "Heavy Snow",
    77: "Snow Grains",
    80: "Rain Showers",
    81: "Moderate Showers",
    82: "Heavy Showers",
    85: "Snow Showers",
    86: "Heavy Snow Showers",
    95: "Thunderstorm",
    96: "Storm + Hail",
    99: "Severe Storm",
}


def fetch_json(url: str, timeout: int = 10) -> object | None:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Herodot0s-Telemetry/1.0",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, ValueError):
        return None


def describe_weather(code: int | None) -> str:
    if code is None:
        return "Telemetry Synced"
    return WMO_CODES.get(code, "Variable Skies")


def format_relative_age(iso_ts: str, now: datetime) -> str:
    try:
        dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
        delta = max(timedelta(0), now.astimezone(timezone.utc) - dt.astimezone(timezone.utc))
        hours = int(delta.total_seconds() // 3600)
        if hours < 1:
            mins = max(1, int(delta.total_seconds() // 60))
            return f"{mins}m ago"
        if hours < 24:
            return f"{hours}h ago"
        days = delta.days
        return f"{days}d ago"
    except ValueError:
        return "recent"


def extract_public_pulse(events: object, now: datetime) -> tuple[str, str]:
    """Extract the latest strictly public GitHub activity without leaking private repos."""
    if not isinstance(events, list) or not events:
        return "Idle // Synced", "Public stream standby"

    # Prefer notable public project activity over automated profile README commits.
    chosen = None
    fallback = None
    for ev in events:
        if not isinstance(ev, dict):
            continue
        if ev.get("public") is False:
            continue
        repo_name = (ev.get("repo") or {}).get("name", "")
        if not repo_name:
            continue
        if fallback is None:
            fallback = ev
        if repo_name.lower() != PROFILE_REPO.lower():
            chosen = ev
            break

    target = chosen or fallback
    if not target:
        return "Idle // Synced", "Public stream standby"

    repo_full = (target.get("repo") or {}).get("name", "")
    repo_short = repo_full.split("/", 1)[-1][:24]
    ev_type_raw = str(target.get("type") or "Event")
    ev_labels = {
        "PushEvent": "Push",
        "CreateEvent": "Created",
        "WatchEvent": "Starred",
        "PullRequestEvent": "PR",
        "IssuesEvent": "Issue",
        "ReleaseEvent": "Release",
        "ForkEvent": "Forked",
    }
    ev_type = ev_labels.get(ev_type_raw, ev_type_raw.removesuffix("Event"))
    age = format_relative_age(str(target.get("created_at") or ""), now)
    return repo_short, f"{ev_type} • {age}"


def fetch_telemetry(now: datetime | None = None) -> dict[str, str]:
    now = now or datetime.now(MANILA_TZ)
    manila_now = now.astimezone(MANILA_TZ)
    local_time = manila_now.strftime("%H:%M UTC+8")
    local_date = manila_now.strftime("%a, %b %d %Y")
    is_day_clock = 6 <= manila_now.hour < 18

    weather_data = fetch_json(OPEN_METEO_URL)
    if isinstance(weather_data, dict) and isinstance(weather_data.get("current"), dict):
        cur = weather_data["current"]
        temp = cur.get("temperature_2m")
        feels = cur.get("apparent_temperature")
        code = cur.get("weather_code")
        is_day_val = cur.get("is_day")
        is_day = bool(is_day_val) if is_day_val is not None else is_day_clock
        temp_str = f"{round(float(temp))}°C" if temp is not None else "--°C"
        feels_str = f"Feels {round(float(feels))}°C" if feels is not None else "Manila Metro"
        cond = describe_weather(int(code) if code is not None else None)
        weather_primary = f"{temp_str} • {cond}"
        weather_sub = f"{feels_str} • {'Daylight' if is_day else 'Night Phase'}"
    else:
        weather_primary = "--°C • Standby"
        weather_sub = f"Manila • {'Daylight' if is_day_clock else 'Night Phase'}"

    phase_tag = "DAYLIGHT" if is_day_clock else "NIGHT PHASE"
    events_data = fetch_json(PUBLIC_EVENTS_URL)
    pulse_primary, pulse_sub = extract_public_pulse(events_data, manila_now)

    return {
        "local_time": local_time,
        "local_date": f"{local_date} • {phase_tag}",
        "weather_primary": weather_primary[:30],
        "weather_sub": weather_sub[:34],
        "pulse_primary": pulse_primary[:26],
        "pulse_sub": pulse_sub[:34],
    }


def render_telemetry_svg(data: dict[str, str]) -> str:
    local_time = html.escape(data["local_time"], quote=True)
    local_date = html.escape(data["local_date"], quote=True)
    weather_primary = html.escape(data["weather_primary"], quote=True)
    weather_sub = html.escape(data["weather_sub"], quote=True)
    pulse_primary = html.escape(data["pulse_primary"], quote=True)
    pulse_sub = html.escape(data["pulse_sub"], quote=True)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="840" height="104" viewBox="0 0 840 104" role="img" aria-label="Live Manila Telemetry Strip">
  <defs>
    <linearGradient id="telGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#E21B22" />
      <stop offset="48%" stop-color="#F23D92" />
      <stop offset="100%" stop-color="#69208E" />
    </linearGradient>
    <style>
      .mono {{ font-family: 'JetBrains Mono', 'Fira Code', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }}
      .sans {{ font-family: system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif; }}
    </style>
  </defs>

  <rect x="2" y="2" width="836" height="100" rx="12" fill="#0b0a10" stroke="#2b1c3d" stroke-width="1.2" />
  <rect x="20" y="2" width="800" height="2" rx="1" fill="url(#telGrad)" opacity="0.85" />

  <!-- Column 1: Local Time -->
  <rect x="16" y="14" width="260" height="76" rx="9" fill="#110e1a" stroke="#241936" stroke-width="1" />
  <circle cx="31" cy="30" r="3.5" fill="#22c55e" />
  <text x="41" y="33.5" class="mono" font-size="10" font-weight="700" fill="#f23d92" letter-spacing="0.8">MANILA, PH // LOCAL TIME</text>
  <text x="30" y="59" class="sans" font-size="19" font-weight="700" fill="#f4f1fa">{local_time}</text>
  <text x="30" y="78" class="mono" font-size="10.2" fill="#7c7096">{local_date}</text>

  <!-- Column 2: Weather -->
  <rect x="290" y="14" width="260" height="76" rx="9" fill="#110e1a" stroke="#241936" stroke-width="1" />
  <text x="304" y="33.5" class="mono" font-size="10" font-weight="700" fill="#CA3AB0" letter-spacing="0.8">WEATHER // OPEN-METEO</text>
  <text x="304" y="59" class="sans" font-size="18" font-weight="700" fill="#f4f1fa">{weather_primary}</text>
  <text x="304" y="78" class="mono" font-size="10.2" fill="#7c7096">{weather_sub}</text>

  <!-- Column 3: Public Pulse -->
  <rect x="564" y="14" width="260" height="76" rx="9" fill="#110e1a" stroke="#241936" stroke-width="1" />
  <text x="578" y="33.5" class="mono" font-size="10" font-weight="700" fill="#E21B22" letter-spacing="0.8">PUBLIC PULSE // GITHUB</text>
  <text x="578" y="59" class="sans" font-size="18" font-weight="700" fill="#f4f1fa">{pulse_primary}</text>
  <text x="578" y="78" class="mono" font-size="10.2" fill="#7c7096">{pulse_sub}</text>
</svg>
"""


def main() -> int:
    data = fetch_telemetry()
    OUTPUT_SVG.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_SVG.write_text(render_telemetry_svg(data), encoding="utf-8")
    print(f"Wrote {OUTPUT_SVG}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
