"""
Google Calendar integration.
Creates astrophotography session events on the user's calendar.

Credential resolution order (first match wins):
  1. GOOGLE_TOKEN_JSON env var   — JSON string of token (cloud/CI)
  2. token.json file             — written after local OAuth flow
  3. Interactive OAuth flow      — local only, requires credentials.json
"""
import json
import os
from datetime import datetime
from typing import Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from config import CALENDAR_ID, GOOGLE_CREDENTIALS_FILE, GOOGLE_TOKEN_FILE, GOOGLE_SCOPES

_TOKEN_JSON_ENV = os.environ.get("GOOGLE_TOKEN_JSON")
_CREDENTIALS_JSON_ENV = os.environ.get("GOOGLE_CREDENTIALS_JSON")


def _get_calendar_service():
    creds = None

    # Cloud mode: token supplied via env var
    if _TOKEN_JSON_ENV:
        creds = Credentials.from_authorized_user_info(json.loads(_TOKEN_JSON_ENV), GOOGLE_SCOPES)

    # Local mode: token file on disk
    elif os.path.exists(GOOGLE_TOKEN_FILE):
        creds = Credentials.from_authorized_user_file(GOOGLE_TOKEN_FILE, GOOGLE_SCOPES)

    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        # Persist refreshed token locally if running outside cloud
        if not _TOKEN_JSON_ENV:
            with open(GOOGLE_TOKEN_FILE, "w") as f:
                f.write(creds.to_json())

    if not creds or not creds.valid:
        if _TOKEN_JSON_ENV:
            raise RuntimeError(
                "GOOGLE_TOKEN_JSON is set but the token is invalid and could not be refreshed.\n"
                "Re-run `python get_token.py` locally and update the secret."
            )
        # Interactive OAuth — local only
        if _CREDENTIALS_JSON_ENV:
            import tempfile
            with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as tmp:
                tmp.write(_CREDENTIALS_JSON_ENV)
                tmp_path = tmp.name
            flow = InstalledAppFlow.from_client_secrets_file(tmp_path, GOOGLE_SCOPES)
            os.unlink(tmp_path)
        elif os.path.exists(GOOGLE_CREDENTIALS_FILE):
            flow = InstalledAppFlow.from_client_secrets_file(GOOGLE_CREDENTIALS_FILE, GOOGLE_SCOPES)
        else:
            raise FileNotFoundError(
                f"No credentials found. Set GOOGLE_TOKEN_JSON env var, or place credentials.json at {GOOGLE_CREDENTIALS_FILE}"
            )
        creds = flow.run_local_server(port=0)
        with open(GOOGLE_TOKEN_FILE, "w") as f:
            f.write(creds.to_json())

    return build("calendar", "v3", credentials=creds)


def _session_label(index: int, total: int) -> str:
    if total == 1:
        return "Night Session"
    labels = ["Early Night", "Mid Night", "Late Night"]
    if index < len(labels):
        return labels[index]
    return f"Session {index + 1}"


def _format_time(dt: Optional[datetime]) -> str:
    if dt is None:
        return "—"
    return dt.strftime("%H:%M")


def _build_event_title(session: dict, session_index: int, total_sessions: int) -> str:
    label = _session_label(session_index, total_sessions)
    objects = session["objects"]
    top = objects[:3]
    top_names = []
    for o in top:
        display = o["name"] if o["name"] else o["id"]
        top_names.append(display)
    joined = ", ".join(top_names)
    if len(objects) > 3:
        joined += f" +{len(objects) - 3} more"
    return f"Astro Night: {joined} [{label}]"


def _build_event_description(session: dict, night_times: dict, weather: dict, moon: dict, session_index: int, total_sessions: int, image_urls: dict | None = None) -> str:
    label = _session_label(session_index, total_sessions)
    tonight_date = night_times["date"]
    lines = []
    lines.append(f"Astrophotography Session — {tonight_date} | {label}")
    lines.append("")
    lines.append("SKY CONDITIONS")
    lines.append(f"  Weather rating: {weather['rating'].upper()}")
    lines.append(f"  Cloud cover: {weather.get('avg_cloud_cover', 0):.0f}% avg | {weather.get('clear_fraction', 1)*100:.0f}% of night clear")
    if weather.get("max_wind", 0) > 20:
        lines.append(f"  Wind: {weather['max_wind']:.0f} km/h")
    lines.append("")
    lines.append("MOON")
    lines.append(f"  {moon['phase_name']} — {moon['illumination_pct']:.0f}% illuminated")
    if moon["moon_rise"]:
        lines.append(f"  Rises: {_format_time(moon['moon_rise'])}")
    if moon["moon_set"]:
        lines.append(f"  Sets: {_format_time(moon['moon_set'])}")
    if moon["is_problematic"]:
        lines.append("  ⚠ Bright moon — consider narrowband filters")
    lines.append("")
    lines.append("NIGHT WINDOW")
    lines.append(f"  Sunset: {_format_time(night_times['sunset'])}")
    lines.append(f"  Astro dark: {_format_time(night_times['astro_night_start'])} → {_format_time(night_times['astro_night_end'])}")
    lines.append(f"  Sunrise: {_format_time(night_times['sunrise'])}")
    lines.append("")
    lines.append(f"OBJECTS FOR THIS SESSION ({_format_time(session['start'])} – {_format_time(session['end'])})")
    lines.append("-" * 50)

    img_map = image_urls or {}
    for obj in session["objects"]:
        display_name = f"{obj['id']}"
        if obj["name"]:
            display_name += f" {obj['name']}"
        lines.append(f"\n{display_name}")
        lines.append(f"  Type: {obj['type']} | Magnitude: {obj['mag']}")
        lines.append(f"  Best in this session: {_format_time(obj.get('session_peak_time'))} | Peak altitude: {obj['peak_alt']:.0f}°")
        lines.append(f"  Visible in session for: {obj['session_visibility_min']:.0f} min")
        if obj.get("notes"):
            lines.append(f"  Note: {obj['notes']}")
        img_data = img_map.get(obj["id"], {})
        if img_data.get("image_url"):
            lines.append(f"  Image: {img_data['image_url']}")
        if img_data.get("page_url"):
            lines.append(f"  Info:  {img_data['page_url']}")

    lines.append("")
    lines.append("-" * 50)
    lines.append(f"Total objects in session: {len(session['objects'])}")
    lines.append("")
    lines.append("Generated by Astro Agent")
    return "\n".join(lines)


def create_astro_events(night_times: dict, sessions: list[dict], weather: dict, moon: dict, image_urls: dict | None = None) -> list[str]:
    """
    Creates calendar events for each session. Returns list of created event IDs.
    """
    service = _get_calendar_service()
    event_ids = []
    total = len(sessions)
    tz_str = night_times["astro_night_start"].strftime("%z")
    # Google Calendar wants RFC3339: 2024-01-15T21:00:00+01:00
    def to_rfc3339(dt: datetime) -> str:
        return dt.isoformat()

    for i, session in enumerate(sessions):
        title = _build_event_title(session, i, total)
        description = _build_event_description(session, night_times, weather, moon, i, total, image_urls)

        event_body = {
            "summary": title,
            "description": description,
            "start": {
                "dateTime": to_rfc3339(session["start"]),
                "timeZone": night_times["astro_night_start"].tzinfo.zone if hasattr(night_times["astro_night_start"].tzinfo, "zone") else "Europe/Zurich",
            },
            "end": {
                "dateTime": to_rfc3339(session["end"]),
                "timeZone": night_times["astro_night_start"].tzinfo.zone if hasattr(night_times["astro_night_start"].tzinfo, "zone") else "Europe/Zurich",
            },
            "colorId": "9",  # blueberry — distinct from work events
            "reminders": {
                "useDefault": False,
                "overrides": [
                    {"method": "popup", "minutes": 60},
                ],
            },
        }

        try:
            created = service.events().insert(calendarId=CALENDAR_ID, body=event_body).execute()
            event_ids.append(created["id"])
            print(f"  Created event: {title} ({_format_time(session['start'])} – {_format_time(session['end'])})")
        except HttpError as e:
            print(f"  Failed to create event '{title}': {e}")

    return event_ids


def delete_existing_astro_events(for_date) -> int:
    """Removes any previously created astro events for the given night to avoid duplicates."""
    service = _get_calendar_service()
    from datetime import timezone
    import pytz
    tz = pytz.timezone("Europe/Zurich")

    day_start = tz.localize(datetime(for_date.year, for_date.month, for_date.day, 18, 0))
    day_end = day_start.replace(hour=23, minute=59, second=59)
    next_day_end = tz.localize(datetime(for_date.year, for_date.month, for_date.day + 1, 9, 0))

    deleted = 0
    for time_min, time_max in [(day_start, day_end), (day_end, next_day_end)]:
        try:
            events_result = service.events().list(
                calendarId=CALENDAR_ID,
                timeMin=time_min.isoformat(),
                timeMax=time_max.isoformat(),
                singleEvents=True,
                orderBy="startTime",
            ).execute()
            for event in events_result.get("items", []):
                if event.get("summary", "").startswith("Astro Night:"):
                    service.events().delete(calendarId=CALENDAR_ID, eventId=event["id"]).execute()
                    deleted += 1
        except HttpError:
            pass

    return deleted
