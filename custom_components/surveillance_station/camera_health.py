"""ICEPRO-HEALTH: camera disconnects, read from Surveillance Station's own log.

SS writes a log line when it loses a camera ("Camera [X] is disconnected and
trying to reconnect." / "Camera [X] connection was lost.") and when it gets it
back ("Camera [X] connection was restored."). The log lives on the NAS, so the
history survives Home Assistant restarts and needs nothing recorded on HA.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import re
from typing import Any
from zoneinfo import ZoneInfo

LOG_API = "SYNO.SurveillanceStation.Log"
# How far before the window the log is read, to know who was already down when it starts.
LOOKBACK_SECONDS = 6 * 3600
PAGE = 500
MAX_PAGES = 60
MAX_WINDOW_SECONDS = 31 * 86400

_NAME = re.compile(r"Camera \[(?P<name>.*)\]")
_DOWN = ("connection was lost", "is disconnected")
_UP = ("connection was restored",)


@dataclass
class _Camera:
    id: int
    name: str
    down_since: float | None = None
    seen: bool = False
    outages: list[tuple[float, float, bool]] = field(default_factory=list)


def classify(desc: str) -> str | None:
    """"down", "up", or None for a log line that is not about a camera's connection."""
    low = desc.lower()
    if not low.startswith("camera ["):
        return None
    if any(k in low for k in _UP):
        return "up"
    if any(k in low for k in _DOWN):
        return "down"
    return None


def parse_time(text: str, tz: ZoneInfo) -> float | None:
    try:
        return datetime.strptime(text, "%Y/%m/%d %H:%M:%S").replace(tzinfo=tz).timestamp()
    except (TypeError, ValueError):
        return None


async def read_log(client: Any, tz: ZoneInfo, since: float) -> tuple[list[dict[str, Any]], bool]:
    """Connection lines back to ``since`` (newest first, as SS lists them), and
    whether the log reached that far (False: it was cut by MAX_PAGES)."""
    lines: list[dict[str, Any]] = []
    for page in range(MAX_PAGES):
        data = await client._call(LOG_API, "List", 3, offset=page * PAGE, limit=PAGE, keyword="connect")
        got = data.get("log") or []
        lines += got
        oldest = parse_time(got[-1].get("time"), tz) if got else None
        if len(got) < PAGE or (oldest is not None and oldest < since):
            return lines, True
    return lines, False


def summarize(
    lines: list[dict[str, Any]], tz: ZoneInfo, start: float, end: float, now: float,
    cameras: list[tuple[int, str]],
) -> list[dict[str, Any]]:
    """Per camera: the outages that overlap [start, end], clipped to it."""
    cams: dict[int, _Camera] = {cid: _Camera(cid, name) for cid, name in cameras}
    events = []
    for line in lines:
        kind = classify(str(line.get("desc", "")))
        t = parse_time(line.get("time"), tz)
        if kind is None or t is None or t > end:
            continue
        try:
            cid = int(line.get("item_id"))
        except (TypeError, ValueError):
            continue
        events.append((t, int(line.get("id") or 0), cid, kind, str(line.get("desc", ""))))
    # SS log ids grow with time: they order lines written in the same second.
    events.sort(key=lambda e: (e[0], e[1]))
    first_seen = events[0][0] if events else start
    for t, _, cid, kind, desc in events:
        cam = cams.get(cid)
        if cam is None:
            m = _NAME.match(desc)
            cam = cams[cid] = _Camera(cid, m.group("name") if m else f"Camera {cid}")
        if kind == "down":
            if cam.down_since is None:
                cam.down_since = t
        elif cam.down_since is not None:
            cam.outages.append((cam.down_since, t, False))
            cam.down_since = None
        elif not cam.seen:
            # Back up with no loss read before it: it went down before the log we read.
            cam.outages.append((min(first_seen, start), t, False))
        cam.seen = True
    out = []
    for cam in cams.values():
        if cam.down_since is not None:
            cam.outages.append((cam.down_since, now, True))
        clipped = []
        for s, e, ongoing in cam.outages:
            cs, ce = max(s, start), min(e, end)
            if ce < cs or e < start or s > end:
                continue
            clipped.append({"start": int(s), "end": int(e), "seconds": int(ce - cs), "ongoing": ongoing})
        durations = [o["seconds"] for o in clipped]
        out.append({
            "id": cam.id,
            "name": cam.name,
            "count": len(clipped),
            "total": sum(durations),
            "longest": max(durations, default=0),
            "down": cam.down_since is not None,
            "last": clipped[-1]["start"] if clipped else None,
            "outages": clipped,
        })
    out.sort(key=lambda c: (-c["count"], -c["total"], c["name"].lower()))
    return out
