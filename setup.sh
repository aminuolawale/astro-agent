#!/usr/bin/env bash
# Sets up the astro-agent: virtualenv, dependencies, and launchd daemon.
set -e

AGENT_DIR="$(cd "$(dirname "$0")" && pwd)"
VENV_DIR="$AGENT_DIR/.venv"
PLIST_NAME="com.astro-agent"
PLIST_SRC="$AGENT_DIR/$PLIST_NAME.plist"
PLIST_DEST="$HOME/Library/LaunchAgents/$PLIST_NAME.plist"
LOG_DIR="$HOME/Library/Logs"

echo "=== Astro Agent Setup ==="
echo "Agent directory: $AGENT_DIR"

# Create virtualenv
if [ ! -d "$VENV_DIR" ]; then
    echo "Creating virtual environment..."
    python3 -m venv "$VENV_DIR"
fi

echo "Installing dependencies..."
"$VENV_DIR/bin/pip" install --quiet --upgrade pip
"$VENV_DIR/bin/pip" install --quiet -r "$AGENT_DIR/requirements.txt"

# Download skyfield ephemeris data
echo "Downloading skyfield ephemeris (de421.bsp, ~17MB, one-time)..."
"$VENV_DIR/bin/python" -c "from skyfield.api import load; load('de421.bsp')"

# Check for .env
if [ ! -f "$AGENT_DIR/.env" ]; then
    cp "$AGENT_DIR/.env.example" "$AGENT_DIR/.env"
    echo ""
    echo "⚠  Created .env from .env.example."
    echo "   Edit $AGENT_DIR/.env to set your CALENDAR_ID if needed."
fi

# Google credentials reminder
if [ ! -f "$AGENT_DIR/credentials.json" ]; then
    echo ""
    echo "⚠  Google credentials not found."
    echo "   To enable calendar writing:"
    echo "   1. Go to https://console.cloud.google.com/apis/credentials"
    echo "   2. Create an OAuth 2.0 Client ID (Desktop app)"
    echo "   3. Download JSON and save as: $AGENT_DIR/credentials.json"
    echo "   4. Run 'python agent.py --dry-run' once to complete OAuth"
fi

# Install launchd agent
echo ""
echo "Installing launchd agent (runs daemon at login)..."
VENV_PYTHON="$VENV_DIR/bin/python"
AGENT_PY="$AGENT_DIR/agent.py"

sed \
    -e "s|VENV_PYTHON_PLACEHOLDER|$VENV_PYTHON|g" \
    -e "s|AGENT_PATH_PLACEHOLDER|$AGENT_PY|g" \
    -e "s|LOG_PATH_PLACEHOLDER|$LOG_DIR|g" \
    -e "s|AGENT_DIR_PLACEHOLDER|$AGENT_DIR|g" \
    "$PLIST_SRC" > "$PLIST_DEST"

# Unload existing agent if running
launchctl unload "$PLIST_DEST" 2>/dev/null || true
launchctl load "$PLIST_DEST"

echo ""
echo "=== Setup complete ==="
echo ""
echo "The daemon is now running. It will:"
echo "  • Fire every day at noon Zurich time"
echo "  • Check weather via Open-Meteo"
echo "  • Calculate visible Messier objects"
echo "  • Create Google Calendar events if skies are clear"
echo ""
echo "To run manually:    $VENV_PYTHON $AGENT_DIR/agent.py"
echo "To test (no cal):   $VENV_PYTHON $AGENT_DIR/agent.py --dry-run"
echo "To plan a date:     $VENV_PYTHON $AGENT_DIR/agent.py --date 2026-07-15"
echo "Logs:               $LOG_DIR/astro-agent.log"
echo "Stop daemon:        launchctl unload $PLIST_DEST"
