"""
Astronomical calculations using skyfield.
Computes night windows, object visibility, and moon info for a given night.
"""
from datetime import date, datetime, timedelta
from typing import Optional
import os

import pytz
from skyfield.api import load, wgs84, Star
from skyfield import almanac

from config import LOCATION, ASTRO
from catalog import MESSIER

_DATA_DIR = os.environ.get(
    "SKYFIELD_DATA_DIR",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "skyfield_data"),
)
os.makedirs(_DATA_DIR, exist_ok=True)

def _get_skyfield_objects():
    from skyfield.api import Loader
    loader = Loader(_DATA_DIR)
    ts = loader.timescale()
    eph = loader("de421.bsp")
    return ts, eph


def get_night_times(for_date: Optional[date] = None) -> dict:
    """
    Returns astronomical twilight start/end (sun 18° below horizon) for the given night.
    for_date: the calendar date of the evening (night runs from that evening to next morning).
    """
    tz = pytz.timezone(LOCATION["timezone"])
    if for_date is None:
        now = datetime.now(tz)
        for_date = now.date() if now.hour < 12 else (now + timedelta(days=1)).date()

    ts, eph = _get_skyfield_objects()
    earth = eph["earth"]
    observer = wgs84.latlon(LOCATION["latitude"], LOCATION["longitude"], elevation_m=LOCATION["elevation_m"])

    # Search window: noon on for_date to noon next day
    noon = tz.localize(datetime(for_date.year, for_date.month, for_date.day, 12, 0))
    next_noon = noon + timedelta(days=1)
    t0 = ts.from_datetime(noon)
    t1 = ts.from_datetime(next_noon)

    f = almanac.dark_twilight_day(eph, observer)
    times, events = almanac.find_discrete(t0, t1, f)

    # events: 0=astronomical night, 1=astronomical twilight, 2=nautical twilight,
    #         3=civil twilight, 4=day
    # We want transitions TO event 0 (astro night start) and FROM event 0 (astro night end)
    astro_night_start = None
    astro_night_end = None
    sunset = None
    sunrise = None

    f_sun = almanac.sunrise_sunset(eph, observer)
    sun_times, sun_events = almanac.find_discrete(t0, t1, f_sun)
    for t, e in zip(sun_times, sun_events):
        if e == 0 and sunset is None:  # sunset (day→night transition)
            sunset = t.astimezone(tz)
        if e == 1 and sunset is not None:  # sunrise
            sunrise = t.astimezone(tz)

    for i, (t, e) in enumerate(zip(times, events)):
        # Transition to astronomical night (event goes 1→0 or comes into 0)
        if e == 0 and astro_night_start is None:
            astro_night_start = t.astimezone(tz)
        # First transition out of astronomical night after it started
        if e != 0 and astro_night_start is not None and astro_night_end is None:
            astro_night_end = t.astimezone(tz)

    if astro_night_start is None or astro_night_end is None:
        # Fallback: use 2h after sunset to 1h before sunrise (summer nights)
        if sunset and sunrise:
            astro_night_start = sunset + timedelta(hours=2)
            astro_night_end = sunrise - timedelta(hours=1)
        else:
            # Last resort defaults
            evening = tz.localize(datetime(for_date.year, for_date.month, for_date.day, 22, 0))
            astro_night_start = evening
            astro_night_end = evening + timedelta(hours=6)

    night_duration_hours = (astro_night_end - astro_night_start).total_seconds() / 3600

    return {
        "date": for_date,
        "sunset": sunset,
        "sunrise": sunrise,
        "astro_night_start": astro_night_start,
        "astro_night_end": astro_night_end,
        "night_duration_hours": night_duration_hours,
    }


def get_moon_info(for_date: Optional[date] = None) -> dict:
    """Returns moon phase (0-1) and rise/set times for the night."""
    tz = pytz.timezone(LOCATION["timezone"])
    if for_date is None:
        now = datetime.now(tz)
        for_date = now.date() if now.hour < 12 else (now + timedelta(days=1)).date()

    ts, eph = _get_skyfield_objects()
    observer = wgs84.latlon(LOCATION["latitude"], LOCATION["longitude"], elevation_m=LOCATION["elevation_m"])

    noon = tz.localize(datetime(for_date.year, for_date.month, for_date.day, 12, 0))
    next_noon = noon + timedelta(days=1)
    t0 = ts.from_datetime(noon)
    t1 = ts.from_datetime(next_noon)

    # Moon phase at midnight
    midnight = tz.localize(datetime(for_date.year, for_date.month, for_date.day, 23, 0))
    t_mid = ts.from_datetime(midnight)
    moon_phase = almanac.moon_phase(eph, t_mid)
    phase_fraction = moon_phase.degrees / 360.0  # 0 = new, 0.5 = full
    illumination = abs(0.5 - phase_fraction) * 2  # rough illumination proxy; peak at 0 and 1
    # Better: use standard illumination formula
    # Actually moonphase.degrees is the ecliptic longitude difference; illumination:
    phase_deg = moon_phase.degrees
    # Illumination ~ (1 - cos(phase_degrees)) / 2
    import math
    illumination_pct = (1 - math.cos(math.radians(phase_deg))) / 2 * 100

    phase_name = _moon_phase_name(phase_deg)

    # Moon rise/set
    moon_rise = None
    moon_set = None
    f_moon = almanac.risings_and_settings(eph, eph["moon"], observer)
    try:
        moon_times, moon_events = almanac.find_discrete(t0, t1, f_moon)
        for t, e in zip(moon_times, moon_events):
            if e == 1 and moon_rise is None:
                moon_rise = t.astimezone(tz)
            if e == 0 and moon_set is None:
                moon_set = t.astimezone(tz)
    except Exception:
        pass

    return {
        "phase_deg": phase_deg,
        "phase_name": phase_name,
        "illumination_pct": illumination_pct,
        "moon_rise": moon_rise,
        "moon_set": moon_set,
        "is_problematic": illumination_pct > 50,
    }


def _moon_phase_name(phase_deg: float) -> str:
    if phase_deg < 22.5:
        return "New Moon"
    elif phase_deg < 67.5:
        return "Waxing Crescent"
    elif phase_deg < 112.5:
        return "First Quarter"
    elif phase_deg < 157.5:
        return "Waxing Gibbous"
    elif phase_deg < 202.5:
        return "Full Moon"
    elif phase_deg < 247.5:
        return "Waning Gibbous"
    elif phase_deg < 292.5:
        return "Last Quarter"
    elif phase_deg < 337.5:
        return "Waning Crescent"
    return "New Moon"


def get_visible_objects(night_times: dict) -> list[dict]:
    """
    Computes which Messier objects are visible above min_altitude during the night.
    Returns list of objects with their visibility windows, sorted by quality.
    """
    ts, eph = _get_skyfield_objects()
    earth = eph["earth"]
    tz = pytz.timezone(LOCATION["timezone"])
    observer_loc = wgs84.latlon(
        LOCATION["latitude"], LOCATION["longitude"], elevation_m=LOCATION["elevation_m"]
    )
    observer = earth + observer_loc

    night_start = night_times["astro_night_start"]
    night_end = night_times["astro_night_end"]

    if night_start >= night_end:
        return []

    min_alt = ASTRO["min_altitude_deg"]
    threshold_mag = ASTRO["threshold_magnitude"]
    candidates = [obj for obj in MESSIER if obj["mag"] <= threshold_mag]
    step_minutes = 15
    num_steps = int((night_end - night_start).total_seconds() / 60 / step_minutes) + 1

    # Build time array for the night
    time_points = []
    current = night_start
    while current <= night_end:
        time_points.append(current)
        current += timedelta(minutes=step_minutes)

    ts_times = ts.from_datetimes(time_points)

    visible_objects = []

    for obj in candidates:
        star = Star(ra_hours=obj["ra"], dec_degrees=obj["dec"])
        astrometric = observer.at(ts_times).observe(star)
        apparent = astrometric.apparent()
        alts, _, _ = apparent.altaz()
        alt_values = alts.degrees

        # Find continuous windows above min altitude
        windows = []
        in_window = False
        window_start = None
        peak_alt = 0.0
        peak_time = None

        for i, (t, alt) in enumerate(zip(time_points, alt_values)):
            if alt >= min_alt:
                if not in_window:
                    in_window = True
                    window_start = t
                    peak_alt = alt
                    peak_time = t
                else:
                    if alt > peak_alt:
                        peak_alt = alt
                        peak_time = t
            else:
                if in_window:
                    in_window = False
                    window_end = time_points[i - 1] if i > 0 else t
                    duration_min = (window_end - window_start).total_seconds() / 60
                    if duration_min >= ASTRO["min_object_visibility_min"]:
                        windows.append({
                            "start": window_start,
                            "end": window_end,
                            "peak_alt": peak_alt,
                            "peak_time": peak_time,
                            "duration_min": duration_min,
                        })
                    peak_alt = 0.0

        if in_window and window_start:
            window_end = time_points[-1]
            duration_min = (window_end - window_start).total_seconds() / 60
            if duration_min >= ASTRO["min_object_visibility_min"]:
                windows.append({
                    "start": window_start,
                    "end": window_end,
                    "peak_alt": peak_alt,
                    "peak_time": peak_time,
                    "duration_min": duration_min,
                })

        if windows:
            best_window = max(windows, key=lambda w: w["peak_alt"])
            visible_objects.append({
                **obj,
                "windows": windows,
                "best_window": best_window,
                "peak_alt": best_window["peak_alt"],
                "peak_time": best_window["peak_time"],
                "total_visibility_min": sum(w["duration_min"] for w in windows),
            })

    # Sort by imaging priority: higher alt, brighter (lower mag), longer visibility
    def _priority(o):
        alt_score = min(o["peak_alt"] / 90.0, 1.0)
        mag_score = max(0, (12 - o["mag"]) / 12)
        dur_score = min(o["total_visibility_min"] / 300, 1.0)
        return alt_score * 0.4 + mag_score * 0.4 + dur_score * 0.2

    visible_objects.sort(key=_priority, reverse=True)
    return visible_objects


def build_sessions(night_times: dict, visible_objects: list[dict]) -> list[dict]:
    """
    Groups visible objects into observation sessions (calendar blocks).
    Respects the night window and groups by overlapping visibility.
    """
    night_start = night_times["astro_night_start"]
    night_end = night_times["astro_night_end"]
    duration_h = night_times["night_duration_hours"]

    if not visible_objects:
        return []

    # Split night into logical sessions based on duration
    if duration_h < 3:
        session_boundaries = [(night_start, night_end)]
    elif duration_h < 5:
        mid = night_start + (night_end - night_start) / 2
        session_boundaries = [(night_start, mid), (mid, night_end)]
    else:
        # Three sessions: early, middle, late
        third = (night_end - night_start) / 3
        s1_end = night_start + third
        s2_end = s1_end + third
        session_boundaries = [
            (night_start, s1_end),
            (s1_end, s2_end),
            (s2_end, night_end),
        ]

    sessions = []
    for sess_start, sess_end in session_boundaries:
        # Objects visible for at least 30 min during this session
        session_objects = []
        for obj in visible_objects:
            overlap_minutes = 0
            for w in obj["windows"]:
                overlap_start = max(w["start"], sess_start)
                overlap_end = min(w["end"], sess_end)
                if overlap_end > overlap_start:
                    overlap_minutes += (overlap_end - overlap_start).total_seconds() / 60
            if overlap_minutes >= 30:
                session_objects.append({
                    **obj,
                    "session_visibility_min": overlap_minutes,
                    "session_peak_time": _find_peak_in_window(obj, sess_start, sess_end),
                })

        if session_objects:
            sessions.append({
                "start": sess_start,
                "end": sess_end,
                "objects": session_objects,
                "duration_h": (sess_end - sess_start).total_seconds() / 3600,
            })

    return sessions


def _find_peak_in_window(obj: dict, window_start: datetime, window_end: datetime) -> Optional[datetime]:
    best = None
    best_alt = -1
    for w in obj["windows"]:
        overlap_start = max(w["start"], window_start)
        overlap_end = min(w["end"], window_end)
        if overlap_end > overlap_start:
            if w["peak_time"] and overlap_start <= w["peak_time"] <= overlap_end:
                if w["peak_alt"] > best_alt:
                    best_alt = w["peak_alt"]
                    best = w["peak_time"]
            else:
                # Use midpoint of overlap
                mid = overlap_start + (overlap_end - overlap_start) / 2
                if w["peak_alt"] > best_alt:
                    best_alt = w["peak_alt"]
                    best = mid
    return best
