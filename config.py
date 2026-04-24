import os
from dotenv import load_dotenv

load_dotenv()

LOCATION = {
    "city": os.getenv("OBSERVER_CITY", "Zurich"),
    "latitude": float(os.getenv("OBSERVER_LAT", "47.3769")),
    "longitude": float(os.getenv("OBSERVER_LON", "8.5417")),
    "elevation_m": float(os.getenv("OBSERVER_ELEVATION_M", "408")),
    "timezone": os.getenv("OBSERVER_TIMEZONE", "Europe/Zurich"),
}

ASTRO = {
    "min_altitude_deg": float(os.getenv("MIN_ALTITUDE_DEG", "20")),
    "max_cloud_cover_pct": float(os.getenv("MAX_CLOUD_COVER_PCT", "30")),
    "threshold_magnitude": float(os.getenv("THRESHOLD_MAGNITUDE", "14.0")),  # exclude objects fainter than this; default 99 = no filter
    "min_object_visibility_min": 45,   # object must be visible for at least this long
    "session_split_threshold_hours": 4, # nights longer than this get split into sessions
}

CALENDAR_ID = os.getenv("CALENDAR_ID", "primary")

GOOGLE_CREDENTIALS_FILE = os.path.join(os.path.dirname(__file__), "credentials.json")
GOOGLE_TOKEN_FILE = os.path.join(os.path.dirname(__file__), "token.json")
GOOGLE_SCOPES = ["https://www.googleapis.com/auth/calendar.events"]
