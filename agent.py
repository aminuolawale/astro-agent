"""
Astro Agent — main entry point.

Usage:
  python agent.py            # run once for tonight
  python agent.py --daemon   # run as a scheduler (fires daily at noon Zurich time)
  python agent.py --date 2026-07-15  # plan a specific night
"""
import argparse
import sys
from datetime import date, datetime

import pytz

from weather import check_tonight_weather
from astronomy import get_night_times, get_visible_objects, get_moon_info, build_sessions
from calendar_client import create_astro_events, delete_existing_astro_events
from images import fetch_image_urls
from config import LOCATION


def run_for_night(for_date=None, dry_run: bool = False):
    tz = pytz.timezone(LOCATION["timezone"])
    now = datetime.now(tz)

    if for_date is None:
        # If called before noon, plan for tonight; after noon, also for tonight (same night)
        for_date = now.date() if now.hour < 12 else now.date()

    print(f"\nAstro Agent — planning night of {for_date}")
    print("=" * 50)

    # 1. Weather check
    print("\n[1/4] Checking weather...")
    weather = check_tonight_weather()
    print(weather["summary"])

    if not weather["is_good"]:
        print(f"\nSkipping calendar update: {weather['reason']}")
        return False

    # 2. Astronomical night window
    print("\n[2/4] Computing night window...")
    night_times = get_night_times(for_date)
    duration = night_times["night_duration_hours"]
    print(f"  Astronomical night: {_fmt(night_times['astro_night_start'])} → {_fmt(night_times['astro_night_end'])} ({duration:.1f}h)")

    if duration < 1.0:
        print("  Night too short for astrophotography (summer solstice?). Skipping.")
        return False

    # 3. Moon info
    moon = get_moon_info(for_date)
    print(f"  Moon: {moon['phase_name']} ({moon['illumination_pct']:.0f}% lit)", end="")
    if moon["moon_rise"]:
        print(f" | Rises {_fmt(moon['moon_rise'])}", end="")
    if moon["moon_set"]:
        print(f" | Sets {_fmt(moon['moon_set'])}", end="")
    print()

    # 4. Visible objects
    print("\n[3/4] Computing object visibility...")
    visible = get_visible_objects(night_times)
    print(f"  Found {len(visible)} visible Messier objects above {LOCATION.get('min_alt', 20)}°")

    if not visible:
        print("  No objects above minimum altitude tonight.")
        return False

    # Top 5 preview
    for obj in visible[:5]:
        name = f"{obj['id']}"
        if obj["name"]:
            name += f" ({obj['name']})"
        print(f"  • {name} — {obj['type']} mag {obj['mag']} — peak {obj['peak_alt']:.0f}° at {_fmt(obj['peak_time'])}")

    if len(visible) > 5:
        print(f"  ... and {len(visible) - 5} more")

    # 5. Build sessions
    sessions = build_sessions(night_times, visible)
    print(f"\n  Organized into {len(sessions)} session(s):")
    for i, s in enumerate(sessions):
        print(f"  Session {i+1}: {_fmt(s['start'])} – {_fmt(s['end'])} | {len(s['objects'])} objects")

    # 6. Fetch Wikipedia images for all visible objects
    print("\n[4/5] Fetching object images from Wikipedia...")
    image_urls = fetch_image_urls(visible)
    found = sum(1 for v in image_urls.values() if v.get("image_url"))
    print(f"  Retrieved images for {found}/{len(visible)} objects")

    # 7. Create calendar events
    if dry_run:
        print("\n[5/5] Dry run — skipping calendar updates")
        return True

    print("\n[5/5] Creating calendar events...")
    deleted = delete_existing_astro_events(for_date)
    if deleted:
        print(f"  Removed {deleted} existing astro event(s) for this night")

    event_ids = create_astro_events(night_times, sessions, weather, moon, image_urls)
    print(f"\nDone. Created {len(event_ids)} event(s) on your calendar.")
    return True


def _fmt(dt) -> str:
    if dt is None:
        return "—"
    return dt.strftime("%H:%M")


def run_daemon():
    """Run as a daily scheduler at noon Zurich time."""
    try:
        from apscheduler.schedulers.blocking import BlockingScheduler
    except ImportError:
        print("APScheduler not installed. Run: pip install apscheduler")
        sys.exit(1)

    zurich_tz = pytz.timezone("Europe/Zurich")
    scheduler = BlockingScheduler(timezone=zurich_tz)
    scheduler.add_job(run_for_night, "cron", hour=12, minute=0, timezone=zurich_tz)
    print("Astro Agent daemon started. Will run daily at noon Zurich time.")
    print("Press Ctrl+C to stop.")
    try:
        scheduler.start()
    except KeyboardInterrupt:
        print("Daemon stopped.")


def main():
    parser = argparse.ArgumentParser(description="Astrophotography planning agent")
    parser.add_argument("--daemon", action="store_true", help="Run as a daily scheduler")
    parser.add_argument("--date", type=str, default=None, help="Plan a specific night (YYYY-MM-DD)")
    parser.add_argument("--dry-run", action="store_true", help="Compute but do not write to calendar")
    args = parser.parse_args()

    if args.daemon:
        run_daemon()
    else:
        for_date = None
        if args.date:
            try:
                for_date = date.fromisoformat(args.date)
            except ValueError:
                print(f"Invalid date format: {args.date}. Use YYYY-MM-DD.")
                sys.exit(1)
        run_for_night(for_date=for_date, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
