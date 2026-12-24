"""The weather for One: current values and the next days from Open-Meteo, for the place chosen in
the settings or any place named in the question. Read-only, no key, no account."""

from __future__ import annotations

import json
import urllib.parse
from pathlib import Path
from typing import Any

from . import web

NO_PLACE = "Es ist noch kein Ort eingetragen. Das geht in den Einstellungen unter „Meine Angaben“."
GEO_URL = "https://geocoding-api.open-meteo.com/v1/search?count=1&language=de&format=json&name="
FORECAST_URL = (
    "https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&timezone=auto&forecast_days=4"
    "&wind_speed_unit=kmh&current=temperature_2m,apparent_temperature,relative_humidity_2m,precipitation,weather_code,"
    "wind_speed_10m,wind_gusts_10m&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,"
    "precipitation_probability_max,wind_speed_10m_max,sunrise,sunset"
)


def weather_word(code: int) -> str:
    if code == 0:
        return "klar"
    if code == 1:
        return "überwiegend klar"
    if code == 2:
        return "teils bewölkt"
    if code == 3:
        return "bedeckt"
    if code in (45, 48):
        return "Nebel"
    if 51 <= code <= 57:
        return "Nieselregen"
    if code in (61, 80):
        return "leichter Regen"
    if code in (63, 81):
        return "Regen"
    if code in (65, 82):
        return "starker Regen"
    if code in (66, 67):
        return "gefrierender Regen"
    if 71 <= code <= 77:
        return "Schnee"
    if code in (85, 86):
        return "Schneeschauer"
    if code >= 95:
        return "Gewitter"
    return "wechselhaft"


class PlaceStore:
    """The place chosen in the settings, so One knows where "here" is."""

    def __init__(self, state_dir: Path) -> None:
        self.path = state_dir / "place.json"

    def get(self) -> dict[str, Any] | None:
        """The chosen place; None as long as none was entered (4.1.0: none is set in advance)."""
        try:
            p = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(p.get("name"), str) and isinstance(p.get("latitude"), (int, float)) and isinstance(p.get("longitude"), (int, float)):
                return {"name": p["name"], "country": str(p.get("country") or ""), "latitude": float(p["latitude"]), "longitude": float(p["longitude"])}
        except (OSError, ValueError, AttributeError):
            pass
        return None

    def set(self, name: str, country: str, latitude: float, longitude: float) -> dict[str, Any]:
        if not name.strip() or not (-90 <= latitude <= 90) or not (-180 <= longitude <= 180):
            raise ValueError("not a place")
        place = {"name": name.strip()[:80], "country": country.strip()[:80], "latitude": latitude, "longitude": longitude}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(place), encoding="utf-8")
        return place


def find_place(name: str) -> dict[str, Any] | None:
    _url, _ctype, body = web._get(GEO_URL + urllib.parse.quote_plus(name.strip()[:80]), timeout=10.0)
    hits = json.loads(body).get("results") or []
    if not hits:
        return None
    h = hits[0]
    return {"name": str(h.get("name", name)), "country": str(h.get("country", "")), "latitude": float(h["latitude"]), "longitude": float(h["longitude"])}


def read_forecast(body: str, place: dict[str, Any]) -> dict[str, Any]:
    data = json.loads(body)
    now, daily = data.get("current") or {}, data.get("daily") or {}

    def at(key: str, i: int) -> Any:
        values = daily.get(key) or []
        return values[i] if i < len(values) else None

    days = []
    for i, date in enumerate(daily.get("time") or []):
        days.append(
            {
                "date": date,
                "word": weather_word(int(at("weather_code", i) or 0)),
                "max": at("temperature_2m_max", i),
                "min": at("temperature_2m_min", i),
                "rain_mm": at("precipitation_sum", i),
                "rain_chance": at("precipitation_probability_max", i),
                "wind": at("wind_speed_10m_max", i),
                "sunrise": str(at("sunrise", i) or "")[-5:],
                "sunset": str(at("sunset", i) or "")[-5:],
            }
        )
    return {
        "ok": True,
        "place": place,
        "now": {
            "word": weather_word(int(now.get("weather_code") or 0)),
            "temperature": now.get("temperature_2m"),
            "feels": now.get("apparent_temperature"),
            "humidity": now.get("relative_humidity_2m"),
            "rain_mm": now.get("precipitation"),
            "wind": now.get("wind_speed_10m"),
            "gusts": now.get("wind_gusts_10m"),
        },
        "days": days,
    }


def _try_twice(fn, *args):  # noqa: ANN001, ANN202 - the weather service sometimes drops the first connection
    try:
        return fn(*args)
    except OSError:
        return fn(*args)


def weather(store: PlaceStore, place_name: str = "") -> dict[str, Any]:
    try:
        place = _try_twice(find_place, place_name) if place_name.strip() else store.get()
        if place is None and not place_name.strip():
            return {"ok": False, "message": NO_PLACE}
        if place is None:
            return {"ok": False, "message": f"Den Ort „{place_name.strip()}“ kenne ich nicht."}
        _url, _ctype, body = _try_twice(web._get, FORECAST_URL.format(lat=place["latitude"], lon=place["longitude"]), 12.0)
        return read_forecast(body, place)
    except (OSError, ValueError, KeyError) as exc:
        return {"ok": False, "message": f"Der Wetterdienst ist gerade nicht erreichbar. {str(exc)[:120]}"}
