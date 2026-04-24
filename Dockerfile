FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Pre-download the ephemeris so it's baked into the image (~17MB).
# This avoids a network download on every container start.
ENV SKYFIELD_DATA_DIR=/app/skyfield_data
RUN python -c "from skyfield.api import Loader; Loader('/app/skyfield_data')('de421.bsp')"

COPY . .

# Default: run once and exit (suitable for Cloud Run Jobs, Fly Machines, Railway cron).
# Override with --daemon for a persistent process.
CMD ["python", "agent.py"]
