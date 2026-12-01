"""Google-OAuth und explizites Erstellen eines Termins."""
import os
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/calendar.events"]
APP_DATA = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "KalenderAgent"
TOKEN_FILE = APP_DATA / "token.json"
CREDENTIALS_FILE = Path(__file__).resolve().parent / "credentials.json"


def calendar_service():
    if not CREDENTIALS_FILE.exists():
        raise FileNotFoundError("credentials.json fehlt. Siehe README: Google Cloud einrichten.")
    APP_DATA.mkdir(parents=True, exist_ok=True)
    creds = None
    if TOKEN_FILE.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN_FILE), SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS_FILE), SCOPES)
            creds = flow.run_local_server(port=0, open_browser=True)
        TOKEN_FILE.write_text(creds.to_json(), encoding="utf-8")
    return build("calendar", "v3", credentials=creds, cache_discovery=False)


def create_event(*, title: str, start_iso: str, end_iso: str, location: str,
                 description: str, tentative: bool, calendar_id: str) -> str:
    body = {
        "summary": title,
        "start": {"dateTime": start_iso, "timeZone": "Europe/Berlin"},
        "end": {"dateTime": end_iso, "timeZone": "Europe/Berlin"},
        "description": description,
        "status": "tentative" if tentative else "confirmed",
    }
    if location.strip():
        body["location"] = location.strip()
    item = calendar_service().events().insert(calendarId=calendar_id, body=body).execute()
    return item.get("htmlLink", "")
