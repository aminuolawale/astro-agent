"""
Checks tonight's weather via Open-Meteo (free, no API key required).
Returns a structured assessment of astrophotography conditions.
"""
from datetime import datetime, timedelta, timezone
import requests
import pytz

from config import LOCATION, ASTRO


def check_tonight_weather() -> dict:
    """
    Fetches hourly forecast for tonight and evaluates astrophotography suitability.
    Returns a dict with keys: is_good, rating, reason, hourly_conditions, summary.
    """
    tz = pytz.timezone(LOCATION["timezone"])
    now = datetime.now(tz)
    tonight_date = now.date() if now.hour < 12 else (now + timedelta(days=1)).date()
    # We want forecast for tomorrow night too, so fetch 2 days
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={LOCATION['latitude']}&longitude={LOCATION['longitude']}"
        "&hourly=cloud_cover,precipitation,visibility,wind_speed_10m,weather_code"
        f"&timezone={LOCATION['timezone']}"
        "&forecast_days=3"
    )
    try:
        resp = requests.get(url, timeout=15)
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        return {"is_good": False, "rating": "unknown", "reason": f"Weather API error: {exc}", "hourly_conditions": [], "summary": ""}

    hourly = data["hourly"]
    # Build lookup by datetime string
    times = hourly["time"]
    cloud_covers = hourly["cloud_cover"]
    precipitations = hourly["precipitation"]
    visibilities = hourly["visibility"]
    wind_speeds = hourly["wind_speed_10m"]
    weather_codes = hourly["weather_code"]

    # Filter to nighttime hours for tonight_date (20:00 – 06:00 next day)
    night_start = tz.localize(datetime(tonight_date.year, tonight_date.month, tonight_date.day, 20, 0))
    night_end = night_start + timedelta(hours=10)

    night_hours = []
    for i, t_str in enumerate(times):
        t = tz.localize(datetime.fromisoformat(t_str))
        if night_start <= t <= night_end:
            night_hours.append({
                "time": t,
                "cloud_cover": cloud_covers[i],
                "precipitation": precipitations[i],
                "visibility_m": visibilities[i],
                "wind_speed": wind_speeds[i],
                "weather_code": weather_codes[i],
            })

    if not night_hours:
        return {"is_good": False, "rating": "unknown", "reason": "No forecast data for tonight", "hourly_conditions": [], "summary": ""}

    # Evaluate conditions
    clear_hours = sum(1 for h in night_hours if h["cloud_cover"] <= ASTRO["max_cloud_cover_pct"])
    rain_hours = sum(1 for h in night_hours if h["precipitation"] > 0.1)
    poor_visibility_hours = sum(1 for h in night_hours if h["visibility_m"] < 10_000)
    avg_cloud = sum(h["cloud_cover"] for h in night_hours) / len(night_hours)
    max_wind = max(h["wind_speed"] for h in night_hours)

    clear_fraction = clear_hours / len(night_hours)

    if rain_hours > 0:
        rating, is_good = "poor", False
        reason = f"Precipitation expected during {rain_hours} hour(s) tonight"
    elif clear_fraction >= 0.8 and avg_cloud < 20:
        rating, is_good = "excellent", True
        reason = f"Mostly clear skies all night (avg cloud cover {avg_cloud:.0f}%)"
    elif clear_fraction >= 0.6 and avg_cloud < ASTRO["max_cloud_cover_pct"]:
        rating, is_good = "good", True
        reason = f"Largely clear with some cloud ({avg_cloud:.0f}% avg, {clear_fraction*100:.0f}% of hours clear)"
    elif clear_fraction >= 0.4:
        rating, is_good = "fair", True
        reason = f"Partly cloudy — some gaps for imaging ({clear_fraction*100:.0f}% of hours clear)"
    else:
        rating, is_good = "poor", False
        reason = f"Too cloudy for astrophotography (avg cloud cover {avg_cloud:.0f}%)"

    if max_wind > 40:
        reason += f" — high winds ({max_wind:.0f} km/h) may cause tracking issues"

    summary_lines = [f"Weather on night of {tonight_date}:"]
    summary_lines.append(f"  Rating: {rating.upper()}")
    summary_lines.append(f"  Avg cloud cover: {avg_cloud:.0f}%")
    summary_lines.append(f"  Clear hours: {clear_hours}/{len(night_hours)}")
    if rain_hours:
        summary_lines.append(f"  Rain hours: {rain_hours}")
    summary_lines.append(f"  Max wind: {max_wind:.0f} km/h")

    return {
        "is_good": is_good,
        "rating": rating,
        "reason": reason,
        "hourly_conditions": night_hours,
        "summary": "\n".join(summary_lines),
        "avg_cloud_cover": avg_cloud,
        "clear_fraction": clear_fraction,
        "max_wind": max_wind,
        "rain_hours": rain_hours,
        "tonight_date": tonight_date,
    }
