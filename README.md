# Email Attachment Processor

Windows desktop app that automatically downloads email attachments from known contacts into organized folders.

## What It Does

1. Connects to Gmail via IMAP
2. Checks unread emails against your Google Contacts
3. If the sender is a contact **and** the email has attachments:
   - Creates a folder: `BaseDir/LastNameFirstName/YYYY-MM-DD/`
   - Downloads all attachments into that folder
4. Writes a JSON-lines log of everything processed

## Features

- Dark-themed GUI (customtkinter)
- System tray icon — close minimizes, right-click for quick actions
- Auto-check on a configurable timer
- Browse to pick your download directory
- Saves settings across sessions
- Builds into a single `.exe` via PyInstaller

## Setup

### 1. Gmail App Password

You need a Gmail App Password (not your regular password):
1. Go to [Google Account Security](https://myaccount.google.com/security)
2. Enable 2-Step Verification if not already on
3. Go to App Passwords → generate one for "Mail"

### 2. Google Contacts OAuth

To read your contacts list, you need a Google Cloud OAuth credential:
1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a project (or use an existing one)
3. Enable the **People API**
4. Go to **Credentials** → Create OAuth 2.0 Client ID → Desktop App
5. Download the JSON file and save it as `credentials.json`

### 3. Run

```bash
pip install -r requirements.txt
python gui.py
```

On first run, a browser window opens for Google Contacts authorization.

## Build .exe

```bash
pip install -r requirements.txt
build.bat
```

Output: `dist/EmailProcessor.exe`

## Build Installer

After building the .exe, compile the Inno Setup script:

```bash
iscc installer.iss
```

Output: `installer_output/EmailProcessor_Setup.exe`

## Donate

If this tool helps you, consider a donation:

[![Donate](https://img.shields.io/badge/Donate-PayPal-blue.svg)](https://www.paypal.com/donate/?hosted_button_id=4AM22J9AMNCEE)

## License

MIT
