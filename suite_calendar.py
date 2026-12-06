"""Optional phone handoffs and private Google Calendar sync."""
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlencode

from suite_model import BASE_URL, ZONE, stable_id

CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.events"


def task_link(task_id):
    return BASE_URL + "?" + urlencode({"task": task_id})


def apple_shortcut(task_id, task):
    alert = datetime.fromisoformat(task["due"]) - timedelta(minutes=int(task["offset"]))
    lines = [alert.isoformat(), task["title"].replace("\n", " "), task_link(task_id)]
    return "shortcuts://run-shortcut?" + urlencode(
        {"name": "Brokerage Reminder", "input": "text", "text": "\n".join(lines)}, quote_via=quote
    )


def ics(task_id, task):
    def stamp(value):
        return value.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    def escape(value):
        return value.replace("\\", "\\\\").replace("\r\n", "\n").replace("\r", "\n").replace("\n", "\\n").replace(",", "\\,").replace(";", "\\;")

    def fold(line):
        result, piece = [], ""
        for character in line:
            if len((piece + character).encode()) > 75:
                result.append(piece)
                piece = " "
            piece += character
        return "\r\n".join([*result, piece])

    start = datetime.fromisoformat(task["due"])
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Hamza Brokerage Suite//Follow-up//EN",
        "BEGIN:VEVENT", f"UID:{stable_id(task_id)}@stationleads.streamlit.app",
        "DTSTAMP:" + stamp(datetime.now(timezone.utc)), "DTSTART:" + stamp(start),
        "DTEND:" + stamp(start + timedelta(minutes=15)),
        "SUMMARY:" + escape(task["title"]), "DESCRIPTION:" + escape(task_link(task_id)),
        "BEGIN:VALARM", f"TRIGGER:-PT{task['offset']}M", "ACTION:DISPLAY",
        "DESCRIPTION:" + escape(task["title"]), "END:VALARM", "END:VEVENT", "END:VCALENDAR",
    ]
    return "\r\n".join(fold(line) for line in lines) + "\r\n"


def google_ready(config):
    return bool(config and all(config.get(key) for key in ("client_id", "client_secret", "refresh_token")))


def sync_google(config, task_id, task, active, client=None):
    """Upsert by stable ID. Clear the alert on completed tasks or channel changes."""
    if client is None:
        from google.auth.transport.requests import AuthorizedSession
        from google.oauth2.credentials import Credentials
        credentials = Credentials(
            None, refresh_token=config["refresh_token"], client_id=config["client_id"],
            client_secret=config["client_secret"], token_uri="https://oauth2.googleapis.com/token",
            scopes=[CALENDAR_SCOPE],
        )
        with AuthorizedSession(credentials) as session:
            return sync_google(config, task_id, task, active, session)

    calendar_id = quote(config.get("calendar_id", "primary"), safe="")
    collection = f"https://www.googleapis.com/calendar/v3/calendars/{calendar_id}/events"
    event_id = stable_id("brokerage", task_id)
    url = f"{collection}/{event_id}"
    start = datetime.fromisoformat(task["due"]).astimezone(ZONE)
    body = {
        "summary": task["title"] if active else "Completed brokerage follow-up",
        "description": task_link(task_id),
        "start": {"dateTime": start.isoformat()},
        "end": {"dateTime": (start + timedelta(minutes=15)).isoformat()},
        "visibility": "private", "transparency": "transparent",
        "reminders": {"useDefault": False, "overrides": (
            [{"method": "popup", "minutes": int(task["offset"])}] if active else []
        )},
    }
    response = client.patch(url, json=body, timeout=8)
    if response.status_code in (404, 410):
        if not active:
            return
        response = client.post(collection, json={**body, "id": event_id}, timeout=8)
        if response.status_code == 409:
            response = client.patch(url, json={**body, "status": "confirmed"}, timeout=8)
    response.raise_for_status()
