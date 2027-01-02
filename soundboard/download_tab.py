"""The Download tab: fetching a clip with yt-dlp and adding it to the board."""

import os
import sys
import threading
import webbrowser

import customtkinter as ctk
import yt_dlp
import yt_dlp.version

from .config import save_config
from .downloader import (
    DOWNLOADER_STALE_DAYS,
    RELEASES_URL,
    ClipUnavailable,
    downloader_age_days,
    fetch_clip,
    parse_time,
    source_for,
    update_hint,
)
from .theme import (
    COLOR_ACCENT_TEXT,
    COLOR_BG,
    COLOR_BORDER,
    COLOR_ERROR,
    COLOR_ON_ACCENT,
    COLOR_ORANGE,
    COLOR_ORANGE_HOVER,
    COLOR_ROW,
    COLOR_ROW_HOVER,
    COLOR_SURFACE,
    COLOR_TEXT,
    COLOR_TEXT_DIM,
    wrap_to_width,
)


class DownloadMixin:
    """Download tab UI and its worker thread. Expects `root` from
    Soundboard, `_find_sound`/`_add_sound_entry` from SoundListMixin and
    the search panel from FreesoundMixin."""

    def _build_download_tab(self, tab):
        # Scrolls, because a page of search results is taller than the
        # window.
        parent = ctk.CTkScrollableFrame(tab, fg_color=COLOR_BG)
        parent.pack(fill="both", expand=True)
        frame = ctk.CTkFrame(parent, fg_color=COLOR_SURFACE)
        frame.pack(fill="x", padx=4, pady=4)

        ctk.CTkLabel(
            frame, text="Video/clip URL (YouTube, TikTok, Instagram, ...):", text_color=COLOR_TEXT
        ).pack(anchor="w", padx=8, pady=(8, 2))
        self.download_url_entry = ctk.CTkEntry(
            frame,
            placeholder_text="https://...",
            fg_color=COLOR_ROW,
            text_color=COLOR_TEXT,
            border_color=COLOR_BORDER,
        )
        self.download_url_entry.pack(fill="x", padx=8, pady=(0, 8))

        times = ctk.CTkFrame(frame, fg_color="transparent")
        times.pack(anchor="w", padx=8, pady=(0, 8))
        entries = []
        for label, placeholder in (("Start:", "0:00"), ("End:", "end")):
            ctk.CTkLabel(times, text=label, text_color=COLOR_TEXT).pack(side="left", padx=(0, 4))
            entry = ctk.CTkEntry(
                times, width=80, placeholder_text=placeholder,
                fg_color=COLOR_ROW, text_color=COLOR_TEXT, border_color=COLOR_BORDER,
            )
            entry.pack(side="left", padx=(0, 12))
            entries.append(entry)
        self.download_start_entry, self.download_end_entry = entries
        ctk.CTkLabel(
            times, text="(optional, e.g. 1:30)", text_color=COLOR_TEXT_DIM,
        ).pack(side="left")

        buttons = ctk.CTkFrame(frame, fg_color="transparent")
        buttons.pack(anchor="w", padx=8, pady=(0, 8))
        self.download_button = ctk.CTkButton(
            buttons, text="Download as MP3", command=self._start_download,
            fg_color=COLOR_ORANGE, hover_color=COLOR_ORANGE_HOVER, text_color=COLOR_ON_ACCENT,
        )
        self.download_button.pack(side="left")
        self.download_cancel_button = ctk.CTkButton(
            buttons, text="Cancel", command=self._cancel_download,
            fg_color=COLOR_ROW, hover_color=COLOR_ROW_HOVER, text_color=COLOR_TEXT,
            border_width=1, border_color=COLOR_BORDER,
        )

        self.download_progress = ctk.CTkProgressBar(
            frame, progress_color=COLOR_ORANGE, fg_color=COLOR_ROW,
        )
        self.download_status = wrap_to_width(ctk.CTkLabel(
            frame, text="", text_color=COLOR_TEXT, anchor="w", justify="left",
        ))
        self.download_status.pack(fill="x", padx=8, pady=(0, 8))
        self._download_cancel = None
        self.download_update_button = ctk.CTkButton(
            frame, text="Open releases page", command=lambda: webbrowser.open(RELEASES_URL),
            fg_color=COLOR_ROW, hover_color=COLOR_ROW_HOVER, text_color=COLOR_TEXT,
            border_width=1, border_color=COLOR_BORDER,
        )

        version_text = f"Downloader: yt-dlp {yt_dlp.version.__version__}"
        age = downloader_age_days()
        if age is not None and age > DOWNLOADER_STALE_DAYS:
            version_text += f" ({age} days old; if downloads fail, {update_hint()})"
        wrap_to_width(ctk.CTkLabel(
            frame, text=version_text, text_color=COLOR_TEXT_DIM,
            anchor="w", justify="left",
        )).pack(fill="x", padx=8, pady=(0, 8))

        self._build_freesound_panel(parent)

        ctk.CTkLabel(
            parent,
            text=(
                "Downloads are saved into the Sounds folder and added to your board "
                "automatically. Only download content you have the right to use - "
                "this may be against the source site's terms of service."
            ),
            text_color=COLOR_TEXT_DIM,
            anchor="w",
            justify="left",
            wraplength=480,
        ).pack(fill="x", padx=12, pady=(0, 8))

    def _start_download(self):
        url = self.download_url_entry.get().strip()
        if not url:
            return
        try:
            start = parse_time(self.download_start_entry.get())
            end = parse_time(self.download_end_entry.get())
            if start is not None and end is not None and end <= start:
                raise ValueError("The end time must be after the start time.")
        except ValueError as e:
            self.download_status.configure(text=str(e), text_color=COLOR_ERROR)
            return
        self._begin_download(url, start, end)

    def _begin_download(self, url, start=None, end=None, credit=None):
        """Fetch one link onto the board. `credit` is the title, author
        and licence to keep with it, when they are known. Returns whether
        it started: one download runs at a time."""
        if self._download_cancel is not None:
            return False
        self.download_update_button.pack_forget()
        self.download_button.configure(state="disabled")
        self.download_cancel_button.configure(state="normal")
        self.download_cancel_button.pack(side="left", padx=(8, 0))
        self.download_progress.set(0)
        self.download_progress.pack(fill="x", padx=8, pady=(0, 8), before=self.download_status)
        self.download_status.configure(text="Starting download...", text_color=COLOR_TEXT)
        self._download_cancel = cancel = threading.Event()
        threading.Thread(
            target=self._download_worker, args=(url, start, end, cancel, credit), daemon=True
        ).start()
        return True

    def _cancel_download(self):
        if self._download_cancel is not None:
            self._download_cancel.set()
            self.download_cancel_button.configure(state="disabled")
            self.download_status.configure(text="Cancelling...", text_color=COLOR_TEXT)

    def _download_worker(self, url, start, end, cancel, credit=None):
        def progress(fraction, text):
            self.root.after(0, lambda: self._on_download_progress(cancel, fraction, text))

        try:
            path, title = fetch_clip(url, start, end, progress, cancel)
        except ClipUnavailable as e:
            message = str(e)
            self.root.after(0, lambda: self._on_download_error(message, hint=False))
            return
        except yt_dlp.utils.DownloadCancelled:
            self.root.after(0, self._on_download_cancelled)
            return
        except Exception as e:
            if cancel.is_set():
                self.root.after(0, self._on_download_cancelled)
                return
            message = str(e)
            self.root.after(0, lambda: self._on_download_error(message))
            return
        # Keep where it came from and how it was trimmed, so the same clip
        # can be rebuilt from a shared board file.
        source = source_for(url, start, end)
        if credit:
            source.update(credit)
            title = credit["title"]
        self.root.after(0, lambda: self._on_download_done(path, title, source))

    def _on_download_progress(self, cancel, fraction, text):
        if cancel is not self._download_cancel or cancel.is_set():
            return
        if fraction is None:
            self.download_progress.configure(mode="indeterminate")
            self.download_progress.start()
        else:
            if self.download_progress.cget("mode") != "determinate":
                self.download_progress.stop()
                self.download_progress.configure(mode="determinate")
            self.download_progress.set(fraction)
        self.download_status.configure(text=text, text_color=COLOR_TEXT)
        if fraction == 1.0:
            # Conversion can't be interrupted cleanly.
            self.download_cancel_button.configure(state="disabled")

    def _finish_download(self, added=False):
        self._download_cancel = None
        self._freesound_add_ended(added)
        self.download_button.configure(state="normal")
        self.download_cancel_button.pack_forget()
        self.download_progress.stop()
        self.download_progress.configure(mode="determinate")
        self.download_progress.pack_forget()

    def _on_download_cancelled(self):
        self._finish_download()
        self.download_status.configure(text="Download cancelled.", text_color=COLOR_TEXT_DIM)

    def _on_download_error(self, message, hint=True):
        self._finish_download()
        if not hint:
            self.download_status.configure(text=message, text_color=COLOR_ERROR)
            return
        self.download_status.configure(
            text=(
                f"Download failed: {message}\n\nIf the link works in your browser, the built-in "
                f"downloader (yt-dlp {yt_dlp.version.__version__}) may be outdated, since sites "
                f"change often. To update, {update_hint()}."
            ),
            text_color=COLOR_ERROR,
        )
        if getattr(sys, "frozen", False):
            self.download_update_button.pack(anchor="w", padx=8, pady=(0, 8), after=self.download_status)

    def _on_download_done(self, path, title, source=None):
        self._finish_download(added=True)
        credited = bool(source and source.get("license"))
        if not credited:  # a search result was added; what is typed here stays
            for entry in (self.download_url_entry, self.download_start_entry, self.download_end_entry):
                entry.delete(0, "end")
        existing = self._find_sound(path)
        if existing is not None:
            if credited and not (existing.get("source") or {}).get("license"):
                # It was added by its link, which says nothing of a licence.
                existing["source"] = source
                save_config(self.config)
                self._refresh_sound_list()
            self.download_status.configure(
                text=f"Already on your board as '{existing['name']}'.", text_color=COLOR_ACCENT_TEXT
            )
            return
        self.download_status.configure(text=f"Saved: {os.path.basename(path)}", text_color=COLOR_ACCENT_TEXT)
        # Keep where it came from and how it was trimmed, so the same clip
        # can be rebuilt from a shared board file.
        self._add_sound_entry(title, os.path.basename(path), source)
