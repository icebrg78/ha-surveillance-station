"""ICEPRO-HEALTH: camera disconnects from Surveillance Station's log."""

from datetime import datetime
from unittest.mock import AsyncMock, MagicMock
from zoneinfo import ZoneInfo

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.surveillance_station import camera_health as ch
from homeassistant.core import HomeAssistant

TZ = ZoneInfo("US/Pacific")


def ts(text: str) -> float:
    return datetime.strptime(text, "%Y/%m/%d %H:%M:%S").replace(tzinfo=TZ).timestamp()


def line(i: int, cam: int, name: str, when: str, what: str) -> dict:
    desc = {
        "try": f"Camera [{name}] is disconnected and trying to reconnect.",
        "lost": f"Camera [{name}] connection was lost.",
        "up": f"Camera [{name}] connection was restored.",
    }.get(what, what)
    return {"id": i, "item_id": cam, "desc": desc, "time": when, "type": 1}


def newest_first(*lines: dict) -> list[dict]:
    return sorted(lines, key=lambda x: x["id"], reverse=True)


def test_classify() -> None:
    assert ch.classify("Camera [A] connection was restored.") == "up"
    assert ch.classify("Camera [A] connection was lost.") == "down"
    assert ch.classify("Camera [A] is disconnected and trying to reconnect.") == "down"
    assert ch.classify("Camera [A] was renamed.") is None
    assert ch.classify("Recording server connection was lost.") is None


def test_parse_time_bad() -> None:
    assert ch.parse_time("not a time", TZ) is None
    assert ch.parse_time(None, TZ) is None


def test_summarize_outages() -> None:
    lines = newest_first(
        line(1, 3, "Kitchen", "2026/12/05 10:00:00", "try"),
        line(2, 3, "Kitchen", "2026/12/05 10:00:00", "lost"),
        line(3, 3, "Kitchen", "2026/12/05 10:01:00", "up"),
        line(4, 3, "Kitchen", "2026/12/05 11:00:00", "try"),
        line(5, 3, "Kitchen", "2026/12/05 11:05:00", "up"),
        line(6, 3, "Kitchen", "2026/12/05 11:05:30", "up"),  # a repeat: no outage
        line(6, 3, "Kitchen", "2026/12/05 11:05:30", "up"),  # the same line read twice
        line(7, 9, "Gate", "2026/12/05 11:30:00", "lost"),  # still down
        line(8, 3, "Kitchen", "2026/12/05 13:00:00", "up"),  # after the window
        {"id": 9, "item_id": "x", "desc": "Camera [Bad] connection was lost.", "time": "2026/12/05 10:00:00"},
        {"id": 10, "item_id": 3, "desc": "Camera [Kitchen] connection was lost.", "time": "garbage"},
    )
    start, end = ts("2026/12/05 09:00:00"), ts("2026/12/05 12:00:00")
    now = ts("2026/12/05 11:40:00")
    out = ch.summarize(lines, TZ, start, end, now, [(3, "Kitchen"), (5, "Porch"), (9, "Gate")])
    by = {c["name"]: c for c in out}
    assert [c["name"] for c in out] == ["Kitchen", "Gate", "Porch"]
    assert by["Kitchen"]["count"] == 2
    assert by["Kitchen"]["total"] == 60 + 300
    assert by["Kitchen"]["longest"] == 300
    assert by["Kitchen"]["down"] is False
    assert by["Kitchen"]["last"] == int(ts("2026/12/05 11:00:00"))
    assert by["Gate"]["down"] is True
    assert by["Gate"]["outages"] == [
        {"start": int(ts("2026/12/05 11:30:00")), "end": int(now), "seconds": 600, "ongoing": True}
    ]
    assert by["Porch"] == {
        "id": 5, "name": "Porch", "count": 0, "total": 0, "longest": 0, "down": False, "last": None, "outages": [],
    }


def test_summarize_clips_and_unknown_cameras() -> None:
    lines = newest_first(
        # Over before the window: not counted.
        line(1, 3, "Kitchen", "2026/12/05 08:00:00", "lost"),
        line(2, 3, "Kitchen", "2026/12/05 08:01:00", "up"),
        # Down before the window, back inside it: only the part inside counts.
        line(3, 3, "Kitchen", "2026/12/05 08:50:00", "lost"),
        # Back up with no loss read before it: down since before the log read.
        line(4, 4, "Old Cam", "2026/12/05 09:05:00", "up"),
        line(5, 3, "Kitchen", "2026/12/05 09:10:00", "up"),
        {"id": 6, "item_id": 8, "desc": "Camera [] connection was lost.", "time": "2026/12/05 09:20:00"},
    )
    start, end = ts("2026/12/05 09:00:00"), ts("2026/12/05 10:00:00")
    out = {c["id"]: c for c in ch.summarize(lines, TZ, start, end, end, [(3, "Kitchen")])}
    assert out[3]["count"] == 1 and out[3]["total"] == 600
    assert out[4]["name"] == "Old Cam" and out[4]["total"] == 300
    assert out[8]["name"] == "" and out[8]["down"] is True


def test_summarize_unnamed_line() -> None:
    lines = [{"id": 1, "item_id": 2, "desc": "camera [x connection was lost.", "time": "2026/12/05 09:30:00"}]
    out = ch.summarize(lines, TZ, ts("2026/12/05 09:00:00"), ts("2026/12/05 10:00:00"), ts("2026/12/05 10:00:00"), [])
    assert out[0]["name"] == "Camera 2"


async def test_read_log_pages_back_to_since() -> None:
    client = MagicMock()
    pages = [
        {"log": [line(i, 3, "K", "2026/12/05 10:00:00", "up") for i in range(ch.PAGE)]},
        {"log": [line(i, 3, "K", "2026/12/04 10:00:00", "up") for i in range(ch.PAGE)]},
    ]
    client._call = AsyncMock(side_effect=pages)
    lines, complete, log_start = await ch.read_log(client, TZ, ts("2026/12/05 00:00:00"))
    assert complete and len(lines) == 2 * ch.PAGE and log_start is None
    assert client._call.await_args_list[1].kwargs["start"] == ch.PAGE


async def test_read_log_short_page_and_cut(monkeypatch: pytest.MonkeyPatch) -> None:
    client = MagicMock()
    client._call = AsyncMock(return_value={"log": []})
    assert await ch.read_log(client, TZ, 0) == ([], True, None)
    # The log ends after "since": the oldest line's time says where it starts.
    client._call = AsyncMock(return_value={"log": [line(1, 3, "K", "2026/12/05 10:00:00", "up")]})
    assert await ch.read_log(client, TZ, 0) == ([line(1, 3, "K", "2026/12/05 10:00:00", "up")], True, ts("2026/12/05 10:00:00"))
    monkeypatch.setattr(ch, "MAX_PAGES", 2)
    client._call = AsyncMock(return_value={"log": [line(i, 3, "K", "2026/12/05 10:00:00", "up") for i in range(ch.PAGE)]})
    lines, complete, _ = await ch.read_log(client, TZ, ts("2026/12/01 00:00:00"))
    assert not complete and len(lines) == 2 * ch.PAGE


async def test_ws_camera_health(
    hass: HomeAssistant, setup_integration: MockConfigEntry, mock_client: MagicMock, hass_ws_client: WebSocketGenerator
) -> None:
    now = datetime.now(TZ).replace(microsecond=0)
    when = now.strftime("%Y/%m/%d %H:%M:%S")
    mock_client.timezone = AsyncMock(return_value=TZ)
    mock_client._call = AsyncMock(return_value={"log": [line(1, 6, "Drive Way", when, "lost")]})
    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id({"type": "surveillance_station/camera_health", "start": now.timestamp() - 3600})
    msg = await ws.receive_json()
    assert msg["success"], msg
    res = msg["result"]
    assert res["complete"] is True
    assert res["log_start"] == int(now.timestamp())  # one line, inside the window
    # Only enabled cameras are listed when quiet; Drive Way is down now.
    assert [(c["name"], c["down"]) for c in res["cameras"]] == [("Drive Way", True)]
    kwargs = mock_client._call.await_args.kwargs
    assert mock_client._call.await_args.args == (ch.LOG_API, "List", 3)
    assert kwargs["keyword"] == "connect"


@pytest.mark.parametrize(
    ("start", "end", "message"),
    [(2000, 1000, "end must be after start"), (1000, 1000 + 40 * 86400, "window is longer than 31 days")],
)
async def test_ws_camera_health_bad_window(
    hass: HomeAssistant, setup_integration: MockConfigEntry, hass_ws_client: WebSocketGenerator,
    start: int, end: int, message: str,
) -> None:
    ws = await hass_ws_client(hass)
    await ws.send_json_auto_id({"type": "surveillance_station/camera_health", "start": start, "end": end})
    msg = await ws.receive_json()
    assert not msg["success"]
    assert msg["error"] == {"code": "invalid_format", "message": message}


async def test_ws_camera_health_admin_only(
    hass: HomeAssistant, setup_integration: MockConfigEntry, hass_ws_client: WebSocketGenerator, hass_read_only_access_token: str
) -> None:
    ws = await hass_ws_client(hass, hass_read_only_access_token)
    await ws.send_json_auto_id({"type": "surveillance_station/camera_health", "start": 1000})
    msg = await ws.receive_json()
    assert not msg["success"]
    assert msg["error"]["code"] == "unauthorized"
