"""
Run this locally once to generate a Google OAuth token for cloud deployment.

  python get_token.py

It will open your browser, complete the OAuth flow, then print the two values
you need to add as GitHub repository secrets:
  - GOOGLE_TOKEN_JSON
  - GOOGLE_CREDENTIALS_JSON

After adding secrets, you never need to run this again unless the refresh token
is revoked (very rare — tokens are auto-refreshed by the agent at runtime).
"""
import json
import os
import sys

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/calendar.events"]
CREDENTIALS_FILE = os.path.join(os.path.dirname(__file__), "credentials.json")
TOKEN_FILE = os.path.join(os.path.dirname(__file__), "token.json")

if not os.path.exists(CREDENTIALS_FILE):
    print("ERROR: credentials.json not found.")
    print("  1. Go to https://console.cloud.google.com/apis/credentials")
    print("  2. Create an OAuth 2.0 Client ID (Application type: Desktop app)")
    print("  3. Download the JSON and save it as credentials.json in this folder")
    sys.exit(1)

print("Opening browser for Google OAuth flow...")
flow = InstalledAppFlow.from_client_secrets_file(CREDENTIALS_FILE, SCOPES)
creds = flow.run_local_server(port=0)

with open(TOKEN_FILE, "w") as f:
    f.write(creds.to_json())

token_json = creds.to_json()
with open(CREDENTIALS_FILE) as f:
    credentials_json = f.read()

print("\n" + "=" * 60)
print("SUCCESS. Add these two secrets to your GitHub repository:")
print("  Settings → Secrets and variables → Actions → New repository secret")
print("=" * 60)

print("\n── Secret 1 ──────────────────────────────────────────────")
print("Name:  GOOGLE_TOKEN_JSON")
print("Value:")
print(token_json)

print("\n── Secret 2 ──────────────────────────────────────────────")
print("Name:  GOOGLE_CREDENTIALS_JSON")
print("Value:")
print(credentials_json)

print("\n── Secret 3 ──────────────────────────────────────────────")
print("Name:  CALENDAR_ID")
print("Value: primary   (or your specific calendar ID)")

print("\n" + "=" * 60)
print("Also saved token locally as token.json for local use.")
