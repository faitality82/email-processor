#!/usr/bin/env python3
"""
Email Attachment Processor — Core Logic

Connects to Gmail via IMAP, checks sender against Google Contacts,
downloads attachments into LastNameFirstName/YYYY-MM-DD/ folders,
and writes a JSON-lines log of everything moved.

Can be used standalone (CLI) or imported by the GUI.
"""

import imaplib
import email as email_lib
from email.header import decode_header
from email.utils import parseaddr, parsedate_to_datetime
from dataclasses import dataclass, field
from pathlib import Path
from datetime import date, datetime, timezone
import json
import os
import re
import sys

from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

SCOPES = ["https://www.googleapis.com/auth/contacts.readonly"]


# ---------------------------------------------------------------------------
# Data Models
# ---------------------------------------------------------------------------
@dataclass
class Contact:
    first_name: str
    last_name: str
    emails: list[str] = field(default_factory=list)

    def folder_name(self) -> str:
        """Returns 'LastNameFirstName' with no separator."""
        last = self.last_name.strip() or "Unknown"
        first = self.first_name.strip() or "Unknown"
        return f"{last}{first}"


@dataclass
class Attachment:
    filename: str
    data: bytes


@dataclass
class ParsedEmail:
    uid: bytes
    message_id: str
    sender_address: str
    sender_display: str
    subject: str
    email_date: date
    attachments: list[Attachment] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Google Contacts
# ---------------------------------------------------------------------------
def get_google_credentials(config: dict, log_fn=print) -> Credentials:
    """Authenticate with Google (browser consent on first run)."""
    token_path = config.get("google_token_path", "token.json")
    creds_path = config.get("google_credentials_path", "credentials.json")

    creds = None
    if os.path.exists(token_path):
        creds = Credentials.from_authorized_user_file(token_path, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(creds_path):
                raise FileNotFoundError(
                    f"Google OAuth file not found: {creds_path}\n"
                    "Download it from console.cloud.google.com -> APIs -> Credentials"
                )
            flow = InstalledAppFlow.from_client_secrets_file(creds_path, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(token_path, "w") as f:
            f.write(creds.to_json())

    return creds


def load_contacts(config: dict, log_fn=print) -> dict[str, Contact]:
    """Fetch all Google Contacts. Returns dict keyed by lowercase email."""
    creds = get_google_credentials(config, log_fn)
    service = build("people", "v1", credentials=creds)

    contacts: dict[str, Contact] = {}
    page_token = None

    while True:
        results = (
            service.people()
            .connections()
            .list(
                resourceName="people/me",
                pageSize=1000,
                personFields="names,emailAddresses",
                pageToken=page_token,
            )
            .execute()
        )

        for person in results.get("connections", []):
            names = person.get("names", [])
            email_addrs = person.get("emailAddresses", [])
            if not names or not email_addrs:
                continue

            name = names[0]
            first = name.get("givenName", "")
            last = name.get("familyName", "")
            addr_list = [e["value"].lower().strip() for e in email_addrs]

            contact = Contact(first_name=first, last_name=last, emails=addr_list)
            for addr in addr_list:
                contacts[addr] = contact

        page_token = results.get("nextPageToken")
        if not page_token:
            break

    return contacts


# ---------------------------------------------------------------------------
# Gmail IMAP
# ---------------------------------------------------------------------------
def _decode_header_value(raw: str) -> str:
    """Decode RFC 2047 encoded header into a plain string."""
    parts = decode_header(raw)
    decoded = []
    for part, enc in parts:
        if isinstance(part, bytes):
            decoded.append(part.decode(enc or "utf-8", errors="replace"))
        else:
            decoded.append(part)
    return "".join(decoded)


def fetch_unread_emails(config: dict, log_fn=print) -> list[ParsedEmail]:
    """Connect to Gmail IMAP and return all UNSEEN emails."""
    gmail_user = config["gmail_user"]
    gmail_pass = config["gmail_app_password"]

    conn = imaplib.IMAP4_SSL("imap.gmail.com", 993)
    conn.login(gmail_user, gmail_pass)
    conn.select("INBOX")

    _, data = conn.search(None, "UNSEEN")
    uids = data[0].split()

    parsed: list[ParsedEmail] = []

    for uid in uids:
        _, msg_data = conn.fetch(uid, "(RFC822)")
        raw = msg_data[0][1]
        msg = email_lib.message_from_bytes(raw)

        # --- Sender ---
        sender_raw = msg.get("From", "")
        display, address = parseaddr(sender_raw)
        if display:
            display = _decode_header_value(display)

        # --- Date ---
        try:
            dt = parsedate_to_datetime(msg.get("Date", ""))
            email_date = dt.date()
        except Exception:
            email_date = date.today()

        # --- Message-ID (globally unique, survives UID changes) ---
        message_id = msg.get("Message-ID", "").strip()

        # --- Subject ---
        subject = _decode_header_value(msg.get("Subject", "(no subject)"))

        # --- Attachments ---
        attachments: list[Attachment] = []
        for part in msg.walk():
            content_disp = part.get("Content-Disposition")
            if not content_disp:
                continue
            if "attachment" not in content_disp.lower():
                continue

            fname = part.get_filename()
            if not fname:
                continue
            fname = _decode_header_value(fname)
            payload = part.get_payload(decode=True)
            if payload:
                attachments.append(Attachment(filename=fname, data=payload))

        parsed.append(
            ParsedEmail(
                uid=uid,
                message_id=message_id,
                sender_address=address.lower().strip(),
                sender_display=display,
                subject=subject,
                email_date=email_date,
                attachments=attachments,
            )
        )

    # Mark processed emails as read
    for uid in uids:
        conn.store(uid, "+FLAGS", "\\Seen")

    conn.close()
    conn.logout()
    return parsed


# ---------------------------------------------------------------------------
# File Manager
# ---------------------------------------------------------------------------
_UNSAFE_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def sanitize_filename(name: str) -> str:
    """Remove characters unsafe for Windows/Linux filenames."""
    clean = _UNSAFE_CHARS.sub("_", name).strip(". ")
    return clean[:200] if clean else "unnamed"


def save_attachment(folder: Path, filename: str, data: bytes) -> Path:
    """Write attachment bytes to folder, handling name collisions."""
    safe_name = sanitize_filename(filename)
    dest = folder / safe_name

    # Handle collision: contract.pdf -> contract_1.pdf
    if dest.exists():
        stem = dest.stem
        suffix = dest.suffix
        counter = 1
        while dest.exists():
            dest = folder / f"{stem}_{counter}{suffix}"
            counter += 1

    dest.write_bytes(data)
    return dest


# ---------------------------------------------------------------------------
# Duplicate Detection — processed email history
# ---------------------------------------------------------------------------
def _history_path(config: dict) -> Path:
    """Returns path to the history file (same dir as config or downloads)."""
    dl = config.get("downloads_dir", "")
    if dl:
        return Path(dl) / ".email_processor_history.json"
    return Path(".email_processor_history.json")


def load_history(config: dict) -> set[str]:
    """Load the set of previously processed Message-IDs."""
    path = _history_path(config)
    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as f:
                return set(json.load(f))
        except (json.JSONDecodeError, OSError):
            return set()
    return set()


def save_history(config: dict, history: set[str]) -> None:
    """Persist the set of processed Message-IDs."""
    path = _history_path(config)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(sorted(history), f)


# ---------------------------------------------------------------------------
# Logger
# ---------------------------------------------------------------------------
def write_log(log_file: str, entry: dict) -> None:
    """Append one JSON line to the log file."""
    log_path = Path(log_file)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------------------
# Main Processor
# ---------------------------------------------------------------------------
def process_inbox(config: dict, log_fn=print) -> dict:
    """
    Main entry point. Accepts a config dict and optional log callback.

    Config keys:
        gmail_user, gmail_app_password, downloads_dir,
        google_credentials_path, google_token_path, log_file

    log_fn: callable that receives status strings (default: print)

    Returns: {"processed": int, "skipped": int, "errors": int}
    """
    # --- Validate config ---
    missing = []
    if not config.get("gmail_user"):
        missing.append("Gmail User")
    if not config.get("gmail_app_password"):
        missing.append("Gmail App Password")
    if not config.get("downloads_dir"):
        missing.append("Download Directory")
    if missing:
        raise ValueError(f"Missing required settings: {', '.join(missing)}")

    base_dir = Path(config["downloads_dir"])
    base_dir.mkdir(parents=True, exist_ok=True)
    log_file = config.get("log_file", "email_processor.jsonl")

    # --- Load contacts ---
    log_fn("Loading Google Contacts...")
    contacts = load_contacts(config, log_fn)
    log_fn(f"  Loaded {len(contacts)} contact email addresses")

    # --- Fetch emails ---
    log_fn("Fetching unread emails from Gmail...")
    emails = fetch_unread_emails(config, log_fn)
    log_fn(f"  Found {len(emails)} unread email(s)")

    if not emails:
        log_fn("No new emails to process.")
        return {"processed": 0, "skipped": 0, "errors": 0}

    # --- Load duplicate history ---
    history = load_history(config)

    processed = 0
    skipped = 0
    already_seen = 0
    errors = 0

    for msg in emails:
        # Skip emails we've already processed
        if msg.message_id and msg.message_id in history:
            already_seen += 1
            continue
        log_entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "sender_email": msg.sender_address,
            "sender_display": msg.sender_display,
            "subject": msg.subject,
            "email_date": msg.email_date.isoformat(),
        }

        # Check if sender is a contact
        contact = contacts.get(msg.sender_address)
        if not contact:
            log_entry["status"] = "not_a_contact"
            log_entry["folder"] = None
            log_entry["files_saved"] = []
            write_log(log_file, log_entry)
            log_fn(f"  ⊘ {msg.sender_address} (not a contact, skipped)")
            skipped += 1
            continue

        # Check for attachments
        if not msg.attachments:
            log_entry["status"] = "no_attachments"
            log_entry["folder"] = None
            log_entry["files_saved"] = []
            write_log(log_file, log_entry)
            log_fn(f"  ⊘ {contact.folder_name()} — no attachments")
            skipped += 1
            continue

        # Build folder: BaseDir / LastNameFirstName / YYYY-MM-DD
        folder = base_dir / contact.folder_name() / msg.email_date.isoformat()
        folder.mkdir(parents=True, exist_ok=True)

        saved_files: list[str] = []
        try:
            for att in msg.attachments:
                dest = save_attachment(folder, att.filename, att.data)
                saved_files.append(dest.name)

            log_entry["status"] = "processed"
            log_entry["folder"] = str(folder)
            log_entry["files_saved"] = saved_files
            log_entry["files_count"] = len(saved_files)
            processed += 1

            files_str = ", ".join(saved_files)
            log_fn(f"  ✓ {contact.folder_name()}/{msg.email_date.isoformat()}/")
            log_fn(f"    {files_str}")

        except Exception as exc:
            log_entry["status"] = "error"
            log_entry["error"] = str(exc)
            log_entry["folder"] = str(folder)
            log_entry["files_saved"] = saved_files
            errors += 1
            log_fn(f"  ✗ ERROR {msg.sender_address}: {exc}")

        write_log(log_file, log_entry)

        # Record this email as processed (even skips/errors, so we don't retry)
        if msg.message_id:
            history.add(msg.message_id)

    # --- Save updated history ---
    save_history(config, history)

    # --- Summary ---
    summary = {"processed": processed, "skipped": skipped, "already_seen": already_seen, "errors": errors}
    parts = [f"{processed} saved", f"{skipped} skipped", f"{errors} errors"]
    if already_seen:
        parts.append(f"{already_seen} already downloaded")
    log_fn(f"── Summary: {', '.join(parts)}")
    return summary


# ---------------------------------------------------------------------------
# CLI entry point (standalone usage)
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass

    cli_config = {
        "gmail_user": os.getenv("GMAIL_USER", ""),
        "gmail_app_password": os.getenv("GMAIL_APP_PASSWORD", ""),
        "downloads_dir": os.getenv("EMAIL_DOWNLOADS_DIR", ""),
        "google_credentials_path": os.getenv("GOOGLE_CREDENTIALS_PATH", "credentials.json"),
        "google_token_path": os.getenv("GOOGLE_TOKEN_PATH", "token.json"),
        "log_file": os.getenv("EMAIL_LOG_FILE", "email_processor.jsonl"),
    }

    try:
        process_inbox(cli_config)
    except ValueError as e:
        print(f"ERROR: {e}")
        print("Copy .env.example to .env and fill in your values.")
        sys.exit(1)
    except FileNotFoundError as e:
        print(f"ERROR: {e}")
        sys.exit(1)
