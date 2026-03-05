#!/usr/bin/env python3
"""
Email Attachment Processor — GUI Application

Dark-themed customtkinter window with:
- Settings panel (Gmail, download dir, OAuth, interval)
- Check Email Now / Stop Auto buttons
- Scrollable activity log
- System tray icon (minimize on close, right-click menu)
- Auto-check timer
- Donate button
"""

import threading
import queue
import webbrowser
import tkinter as tk
from tkinter import filedialog
from datetime import datetime
from pathlib import Path

import customtkinter as ctk

from config_manager import load_config, save_config
from email_processor import process_inbox
from icon import get_icon_image, get_icon_path

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
DONATE_URL = "https://www.paypal.com/donate/?hosted_button_id=4AM22J9AMNCEE"
APP_TITLE = "Email Attachment Processor"


# ---------------------------------------------------------------------------
# Main Application
# ---------------------------------------------------------------------------
class EmailProcessorApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        # --- Window setup ---
        self.title(APP_TITLE)
        self.geometry("580x700")
        self.minsize(520, 600)
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        # Set window icon
        try:
            ico_path = get_icon_path()
            self.iconbitmap(ico_path)
        except Exception:
            pass

        # --- State ---
        self.config = load_config()
        self.log_queue: queue.Queue = queue.Queue()
        self.auto_timer: threading.Timer | None = None
        self.is_checking = False
        self.auto_enabled = False
        self.tray_icon = None

        # --- Build UI ---
        self._build_settings_frame()
        self._build_buttons_frame()
        self._build_log_frame()
        self._build_status_bar()

        # --- Override close button to minimize to tray ---
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        # --- Start tray icon ---
        self._start_tray()

        # --- Start log queue poller ---
        self._poll_log_queue()

        # --- Load saved settings into fields ---
        self._load_fields()

    # -----------------------------------------------------------------------
    # UI Construction
    # -----------------------------------------------------------------------
    def _build_settings_frame(self):
        frame = ctk.CTkFrame(self, corner_radius=10)
        frame.pack(fill="x", padx=15, pady=(15, 5))

        ctk.CTkLabel(frame, text="Settings", font=ctk.CTkFont(size=16, weight="bold")).pack(
            anchor="w", padx=15, pady=(10, 5)
        )

        grid = ctk.CTkFrame(frame, fg_color="transparent")
        grid.pack(fill="x", padx=15, pady=(0, 10))
        grid.columnconfigure(1, weight=1)

        # Gmail User
        ctk.CTkLabel(grid, text="Gmail User:").grid(row=0, column=0, sticky="w", pady=4)
        self.gmail_user_var = ctk.StringVar()
        ctk.CTkEntry(grid, textvariable=self.gmail_user_var, width=300).grid(
            row=0, column=1, columnspan=2, sticky="ew", padx=(10, 0), pady=4
        )

        # App Password
        ctk.CTkLabel(grid, text="App Password:").grid(row=1, column=0, sticky="w", pady=4)
        self.gmail_pass_var = ctk.StringVar()
        ctk.CTkEntry(grid, textvariable=self.gmail_pass_var, show="•", width=300).grid(
            row=1, column=1, columnspan=2, sticky="ew", padx=(10, 0), pady=4
        )

        # Download Dir
        ctk.CTkLabel(grid, text="Download Dir:").grid(row=2, column=0, sticky="w", pady=4)
        self.dl_dir_var = ctk.StringVar()
        ctk.CTkEntry(grid, textvariable=self.dl_dir_var, width=240).grid(
            row=2, column=1, sticky="ew", padx=(10, 5), pady=4
        )
        ctk.CTkButton(grid, text="Browse", width=70, command=self._browse_dl_dir).grid(
            row=2, column=2, pady=4
        )

        # OAuth File
        ctk.CTkLabel(grid, text="OAuth File:").grid(row=3, column=0, sticky="w", pady=4)
        self.oauth_var = ctk.StringVar()
        ctk.CTkEntry(grid, textvariable=self.oauth_var, width=240).grid(
            row=3, column=1, sticky="ew", padx=(10, 5), pady=4
        )
        ctk.CTkButton(grid, text="Browse", width=70, command=self._browse_oauth).grid(
            row=3, column=2, pady=4
        )

        # Check Interval
        ctk.CTkLabel(grid, text="Check Every:").grid(row=4, column=0, sticky="w", pady=4)
        interval_frame = ctk.CTkFrame(grid, fg_color="transparent")
        interval_frame.grid(row=4, column=1, columnspan=2, sticky="w", padx=(10, 0), pady=4)
        self.interval_var = ctk.StringVar(value="15")
        ctk.CTkEntry(interval_frame, textvariable=self.interval_var, width=60).pack(side="left")
        ctk.CTkLabel(interval_frame, text=" minutes").pack(side="left")

        # Save button
        ctk.CTkButton(frame, text="Save Settings", command=self._save_settings).pack(pady=(0, 12))

    def _build_buttons_frame(self):
        frame = ctk.CTkFrame(self, fg_color="transparent")
        frame.pack(fill="x", padx=15, pady=5)

        self.check_btn = ctk.CTkButton(
            frame, text="▶  Check Email Now", command=self._check_now,
            font=ctk.CTkFont(size=14), height=40
        )
        self.check_btn.pack(side="left", expand=True, fill="x", padx=(0, 5))

        self.auto_btn = ctk.CTkButton(
            frame, text="▶  Start Auto", command=self._toggle_auto,
            font=ctk.CTkFont(size=14), height=40, fg_color="#2d8a4e",
            hover_color="#236b3d"
        )
        self.auto_btn.pack(side="left", expand=True, fill="x", padx=(5, 0))

    def _build_log_frame(self):
        frame = ctk.CTkFrame(self, corner_radius=10)
        frame.pack(fill="both", expand=True, padx=15, pady=5)

        ctk.CTkLabel(frame, text="Activity Log", font=ctk.CTkFont(size=14, weight="bold")).pack(
            anchor="w", padx=15, pady=(10, 5)
        )

        self.log_text = ctk.CTkTextbox(frame, state="disabled", wrap="word",
                                        font=ctk.CTkFont(family="Consolas", size=12))
        self.log_text.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    def _build_status_bar(self):
        bar = ctk.CTkFrame(self, fg_color="transparent", height=30)
        bar.pack(fill="x", padx=15, pady=(0, 10))

        self.status_label = ctk.CTkLabel(bar, text="Ready", font=ctk.CTkFont(size=12))
        self.status_label.pack(side="left")

        ctk.CTkButton(
            bar, text="Donate", width=80, height=28,
            fg_color="#f0ad4e", hover_color="#ec971f", text_color="#333",
            command=lambda: webbrowser.open(DONATE_URL)
        ).pack(side="right")

    # -----------------------------------------------------------------------
    # Settings I/O
    # -----------------------------------------------------------------------
    def _load_fields(self):
        self.gmail_user_var.set(self.config.get("gmail_user", ""))
        self.gmail_pass_var.set(self.config.get("gmail_app_password", ""))
        self.dl_dir_var.set(self.config.get("downloads_dir", ""))
        self.oauth_var.set(self.config.get("google_credentials_path", "credentials.json"))
        self.interval_var.set(str(self.config.get("check_interval_minutes", 15)))

    def _save_settings(self):
        self.config["gmail_user"] = self.gmail_user_var.get().strip()
        self.config["gmail_app_password"] = self.gmail_pass_var.get().strip()
        self.config["downloads_dir"] = self.dl_dir_var.get().strip()
        self.config["google_credentials_path"] = self.oauth_var.get().strip()
        try:
            self.config["check_interval_minutes"] = max(1, int(self.interval_var.get()))
        except ValueError:
            self.config["check_interval_minutes"] = 15
        save_config(self.config)
        self._append_log("Settings saved.")

    def _browse_dl_dir(self):
        path = filedialog.askdirectory(title="Select Download Directory")
        if path:
            self.dl_dir_var.set(path)

    def _browse_oauth(self):
        path = filedialog.askopenfilename(
            title="Select OAuth credentials.json",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
        )
        if path:
            self.oauth_var.set(path)

    def _get_current_config(self) -> dict:
        """Build config dict from current field values."""
        return {
            "gmail_user": self.gmail_user_var.get().strip(),
            "gmail_app_password": self.gmail_pass_var.get().strip(),
            "downloads_dir": self.dl_dir_var.get().strip(),
            "google_credentials_path": self.oauth_var.get().strip(),
            "google_token_path": self.config.get("google_token_path", "token.json"),
            "log_file": self.config.get("log_file", "email_processor.jsonl"),
        }

    # -----------------------------------------------------------------------
    # Email Processing
    # -----------------------------------------------------------------------
    def _check_now(self):
        if self.is_checking:
            return
        self.is_checking = True
        self.check_btn.configure(state="disabled", text="Checking...")
        self._set_status("Checking email...")

        config = self._get_current_config()

        def run():
            try:
                result = process_inbox(config, log_fn=self._thread_log)
                self._thread_log(f"Done — {result['processed']} saved, "
                                 f"{result['skipped']} skipped, {result['errors']} errors")
            except Exception as exc:
                self._thread_log(f"✗ Error: {exc}")
            finally:
                self.log_queue.put(("__done__", None))

        threading.Thread(target=run, daemon=True).start()

    def _thread_log(self, msg: str):
        """Called from background thread — enqueues message for GUI."""
        self.log_queue.put(("log", msg))

    def _poll_log_queue(self):
        """Runs on the main thread, drains the queue into the log widget."""
        try:
            while True:
                kind, data = self.log_queue.get_nowait()
                if kind == "log":
                    self._append_log(data)
                elif kind == "__done__":
                    self.is_checking = False
                    self.check_btn.configure(state="normal", text="▶  Check Email Now")
                    now = datetime.now().strftime("%H:%M")
                    self._set_status(f"Last check: {now}" + (
                        f"  |  Auto-checking every {self.config.get('check_interval_minutes', 15)} min"
                        if self.auto_enabled else ""
                    ))
                    self._update_tray_tooltip(f"Last check: {now}")
        except queue.Empty:
            pass
        self.after(200, self._poll_log_queue)

    def _append_log(self, text: str):
        now = datetime.now().strftime("%H:%M")
        self.log_text.configure(state="normal")
        self.log_text.insert("end", f"{now}  {text}\n")
        self.log_text.see("end")
        self.log_text.configure(state="disabled")

    # -----------------------------------------------------------------------
    # Auto-Check Timer
    # -----------------------------------------------------------------------
    def _toggle_auto(self):
        if self.auto_enabled:
            self._stop_auto()
        else:
            self._start_auto()

    def _start_auto(self):
        self.auto_enabled = True
        self.auto_btn.configure(text="⏸  Stop Auto", fg_color="#c0392b",
                                hover_color="#96281b")
        interval = max(1, self.config.get("check_interval_minutes", 15))
        self._set_status(f"Auto-checking every {interval} min")
        self._append_log(f"Auto-check started (every {interval} min)")
        self._schedule_auto_check()

    def _stop_auto(self):
        self.auto_enabled = False
        if self.auto_timer:
            self.auto_timer.cancel()
            self.auto_timer = None
        self.auto_btn.configure(text="▶  Start Auto", fg_color="#2d8a4e",
                                hover_color="#236b3d")
        self._set_status("Auto-check stopped")
        self._append_log("Auto-check stopped.")

    def _schedule_auto_check(self):
        if not self.auto_enabled:
            return
        interval = max(1, self.config.get("check_interval_minutes", 15))
        self.auto_timer = threading.Timer(interval * 60, self._auto_check_fire)
        self.auto_timer.daemon = True
        self.auto_timer.start()

    def _auto_check_fire(self):
        """Fired by timer — triggers a check and reschedules."""
        if not self.auto_enabled:
            return
        # Schedule the check on the main thread
        self.after(0, self._check_now)
        self._schedule_auto_check()

    # -----------------------------------------------------------------------
    # Status Bar
    # -----------------------------------------------------------------------
    def _set_status(self, text: str):
        self.status_label.configure(text=text)

    # -----------------------------------------------------------------------
    # System Tray
    # -----------------------------------------------------------------------
    def _start_tray(self):
        try:
            import pystray
            icon_img = get_icon_image()

            menu = pystray.Menu(
                pystray.MenuItem("Open", self._tray_open, default=True),
                pystray.MenuItem("Check Now", self._tray_check_now),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Exit", self._tray_exit),
            )

            self.tray_icon = pystray.Icon(
                "EmailProcessor", icon_img, APP_TITLE, menu
            )
            threading.Thread(target=self.tray_icon.run, daemon=True).start()
        except Exception:
            pass  # pystray not available — skip tray

    def _tray_open(self, icon=None, item=None):
        self.after(0, self._show_window)

    def _tray_check_now(self, icon=None, item=None):
        self.after(0, self._check_now)

    def _tray_exit(self, icon=None, item=None):
        self.auto_enabled = False
        if self.auto_timer:
            self.auto_timer.cancel()
        if self.tray_icon:
            self.tray_icon.stop()
        self.after(0, self.destroy)

    def _show_window(self):
        self.deiconify()
        self.lift()
        self.focus_force()

    def _on_close(self):
        """Minimize to tray instead of exiting."""
        if self.tray_icon:
            self.withdraw()
        else:
            # No tray available — actually exit
            self._tray_exit()

    def _update_tray_tooltip(self, text: str):
        if self.tray_icon:
            try:
                self.tray_icon.title = f"{APP_TITLE}\n{text}"
            except Exception:
                pass


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    app = EmailProcessorApp()
    app.mainloop()
