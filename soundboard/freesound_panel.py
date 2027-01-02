"""The Freesound half of the Download tab: search, preview, add."""

import threading
import webbrowser

import customtkinter as ctk

from . import freesound
from .config import save_config
from .theme import (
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
    font,
    wrap_to_width,
)

FREESOUND_PREVIEW_KEY = "freesound-preview"
PREVIEW_POLL_MS = 200
TITLE_MAX = 48


def _plain_button(parent, text, command, width=90):
    return ctk.CTkButton(
        parent, text=text, command=command, width=width,
        fg_color=COLOR_ROW, hover_color=COLOR_ROW_HOVER, text_color=COLOR_TEXT,
        border_width=1, border_color=COLOR_BORDER,
    )


def _shorten(text, limit=TITLE_MAX):
    return text if len(text) <= limit else text[:limit - 3].rstrip() + "..."


class FreesoundMixin:
    """Expects `root`, `config` and `audio_engine` from Soundboard, and
    `_begin_download` from DownloadMixin."""

    def _build_freesound_panel(self, parent):
        self._freesound_query = ""
        self._freesound_page = 1
        self._freesound_rows = []
        self._freesound_search_id = 0  # answers to an older search are dropped
        self._freesound_previewing = None  # the row being loaded or heard
        self._freesound_adding = None  # the row being downloaded

        frame = ctk.CTkFrame(parent, fg_color=COLOR_SURFACE)
        frame.pack(fill="x", padx=4, pady=4)
        ctk.CTkLabel(frame, text="Search Freesound", text_color=COLOR_TEXT,
                     font=font("body_bold")).pack(anchor="w", padx=8, pady=(8, 2))

        # Holds either the key row or the search row, in one place.
        top = ctk.CTkFrame(frame, fg_color="transparent")
        top.pack(fill="x", padx=8, pady=(0, 4))

        self.freesound_key_row = ctk.CTkFrame(top, fg_color="transparent")
        wrap_to_width(ctk.CTkLabel(
            self.freesound_key_row, text_color=COLOR_TEXT_DIM, anchor="w", justify="left",
            text=("Searching needs your own API key, which is free with a Freesound account. "
                  "It is kept in Soundboard's config on this computer."),
        )).pack(fill="x", pady=(0, 4))
        key_line = ctk.CTkFrame(self.freesound_key_row, fg_color="transparent")
        key_line.pack(fill="x")
        _plain_button(key_line, "Get a key", lambda: webbrowser.open(freesound.KEY_URL)).pack(
            side="right", padx=(6, 0))
        _plain_button(key_line, "Save key", self._save_freesound_key).pack(side="right", padx=(6, 0))
        # Masked: people share this window on stream.
        self.freesound_key_entry = ctk.CTkEntry(
            key_line, placeholder_text="API key", show="*",
            fg_color=COLOR_ROW, text_color=COLOR_TEXT, border_color=COLOR_BORDER)
        self.freesound_key_entry.pack(side="left", fill="x", expand=True)
        self.freesound_key_entry.bind("<Return>", lambda e: self._save_freesound_key())

        self.freesound_search_row = ctk.CTkFrame(top, fg_color="transparent")
        _plain_button(self.freesound_search_row, "Change key", self._show_freesound_key).pack(
            side="right", padx=(6, 0))
        self.freesound_search_button = ctk.CTkButton(
            self.freesound_search_row, text="Search", width=90, command=self._start_freesound_search,
            fg_color=COLOR_ORANGE, hover_color=COLOR_ORANGE_HOVER, text_color=COLOR_ON_ACCENT)
        self.freesound_search_button.pack(side="right", padx=(6, 0))
        self.freesound_entry = ctk.CTkEntry(
            self.freesound_search_row, placeholder_text="airhorn, door slam, ...",
            fg_color=COLOR_ROW, text_color=COLOR_TEXT, border_color=COLOR_BORDER)
        self.freesound_entry.pack(side="left", fill="x", expand=True)
        self.freesound_entry.bind("<Return>", lambda e: self._start_freesound_search())

        self.freesound_status = wrap_to_width(ctk.CTkLabel(
            frame, text="", text_color=COLOR_TEXT_DIM, anchor="w", justify="left"))
        self.freesound_status.pack(fill="x", padx=8, pady=(0, 4))
        # Both are packed only while there are results to show.
        self.freesound_results = ctk.CTkFrame(frame, fg_color="transparent")
        self.freesound_pages = ctk.CTkFrame(frame, fg_color="transparent")
        self.freesound_prev_button = _plain_button(
            self.freesound_pages, "Previous page", lambda: self._turn_freesound_page(-1), 110)
        self.freesound_prev_button.pack(side="left", padx=(0, 6))
        self.freesound_next_button = _plain_button(
            self.freesound_pages, "Next page", lambda: self._turn_freesound_page(1), 110)
        self.freesound_next_button.pack(side="left")

        if self.config.get("freesound_key"):
            self.freesound_search_row.pack(fill="x")
        else:
            self.freesound_key_row.pack(fill="x")

    def _say_freesound(self, text, color=COLOR_TEXT_DIM):
        self.freesound_status.configure(text=text, text_color=color)

    # -- the key ------------------------------------------------------------

    def _show_freesound_key(self):
        self.freesound_search_row.pack_forget()
        self.freesound_key_row.pack(fill="x")

    def _save_freesound_key(self):
        """An empty entry keeps the key there is, which makes it the way
        back from a Change key pressed by mistake."""
        key = self.freesound_key_entry.get().strip()
        if key:
            # It goes into an HTTP header, which takes nothing else.
            if not key.isascii() or not key.isprintable() or " " in key:
                self._say_freesound("That doesn't look like an API key.", COLOR_ERROR)
                return
            self.config["freesound_key"] = key
            save_config(self.config)
            self.freesound_key_entry.delete(0, "end")
        elif not self.config.get("freesound_key"):
            return
        self._say_freesound("")
        self.freesound_key_row.pack_forget()
        self.freesound_search_row.pack(fill="x")

    # -- searching ----------------------------------------------------------

    def _start_freesound_search(self):
        query = self.freesound_entry.get().strip()
        if query:
            self._freesound_query = query
            self._search_freesound(1)

    def _turn_freesound_page(self, step):
        self._search_freesound(self._freesound_page + step)

    def _search_freesound(self, page):
        self._freesound_search_id += 1
        search_id, query, key = self._freesound_search_id, self._freesound_query, self.config["freesound_key"]
        for button in (self.freesound_search_button, self.freesound_prev_button, self.freesound_next_button):
            button.configure(state="disabled")
        self._say_freesound("Searching...")

        def work():
            try:
                answer, problem = freesound.search(query, key, page), None
            except freesound.FreesoundError as e:
                answer, problem = None, str(e)
            self.root.after(0, lambda: self._on_freesound_results(search_id, page, answer, problem))

        threading.Thread(target=work, daemon=True).start()

    def _on_freesound_results(self, search_id, page, answer, problem):
        if search_id != self._freesound_search_id:
            return
        self.freesound_search_button.configure(state="normal")
        if problem is not None:
            # What was already found stays, and so does a way to retry.
            for button in (self.freesound_prev_button, self.freesound_next_button):
                button.configure(state="normal")
            self._say_freesound(problem, COLOR_ERROR)
            return
        results, total, has_more = answer
        self._freesound_page = page
        self._stop_freesound_preview()
        for row in self._freesound_rows:
            row["frame"].destroy()
        self._freesound_rows = [self._build_freesound_row(result) for result in results]
        if results:
            self.freesound_results.pack(fill="x", padx=8, pady=(0, 4))
        else:
            self.freesound_results.pack_forget()
        if page > 1 or has_more:
            self.freesound_pages.pack(anchor="w", padx=8, pady=(0, 8))
        else:
            self.freesound_pages.pack_forget()
        self.freesound_prev_button.configure(state="normal" if page > 1 else "disabled")
        self.freesound_next_button.configure(state="normal" if has_more else "disabled")
        if not total:
            self._say_freesound(f"Nothing found for '{_shorten(self._freesound_query)}'.")
        else:
            self._say_freesound(
                f"{total} found, page {page}. Each sound has its own licence: CC BY asks you to "
                "credit the author, and CC BY-NC also rules out commercial use.")

    def _build_freesound_row(self, result):
        frame = ctk.CTkFrame(self.freesound_results, fg_color=COLOR_ROW)
        frame.pack(fill="x", pady=2)
        row = {"frame": frame, "result": result}
        # The buttons first, so a long name gives way to them.
        row["add"] = ctk.CTkButton(
            frame, text="Add", width=80, command=lambda: self._add_from_freesound(row),
            fg_color=COLOR_ORANGE, hover_color=COLOR_ORANGE_HOVER, text_color=COLOR_ON_ACCENT,
            text_color_disabled=COLOR_TEXT_DIM)
        row["add"].pack(side="right", padx=(6, 8), pady=6)
        row["preview"] = _plain_button(frame, "Preview", lambda: self._toggle_freesound_preview(row), 80)
        row["preview"].pack(side="right", pady=6)
        if result["preview"] is None:
            row["preview"].configure(state="disabled")
        text = ctk.CTkFrame(frame, fg_color="transparent")
        text.pack(side="left", fill="x", expand=True, padx=8, pady=4)
        ctk.CTkLabel(text, text=_shorten(result["title"]), text_color=COLOR_TEXT,
                     anchor="w").pack(fill="x")
        meta = _shorten(freesound.short_credit(result))
        if result["duration"] is not None:
            minutes, seconds = divmod(round(result["duration"]), 60)
            meta = f"{minutes}:{seconds:02d}  -  {meta}"
        ctk.CTkLabel(text, text=meta, text_color=COLOR_TEXT_DIM, font=font("small"),
                     anchor="w").pack(fill="x")
        return row

    # -- previewing ---------------------------------------------------------

    def _toggle_freesound_preview(self, row):
        was = self._freesound_previewing
        self._stop_freesound_preview()
        if was is row:
            return
        self._freesound_previewing = row
        row["preview"].configure(text="Stop")
        url = row["result"]["preview"]

        def work():
            try:
                clip, problem = freesound.load_preview(url), None
            except Exception as e:
                clip, problem = None, str(e)
            self.root.after(0, lambda: self._play_freesound_preview(row, clip, problem))

        threading.Thread(target=work, daemon=True).start()

    def _play_freesound_preview(self, row, clip, problem):
        if row is not self._freesound_previewing:
            return  # stopped, or another one was picked, while it loaded
        if problem is None:
            try:
                # To the monitor alone, like every other Preview.
                self.audio_engine.play_data(*clip, key=FREESOUND_PREVIEW_KEY, local_only=True)
            except Exception as e:
                problem = str(e)
        if problem is not None:
            self._stop_freesound_preview()
            self._say_freesound(f"Can't preview that sound: {problem}", COLOR_ERROR)
            return
        self._poll_freesound_preview(row)

    def _poll_freesound_preview(self, row):
        if row is not self._freesound_previewing:
            return
        if FREESOUND_PREVIEW_KEY in self.audio_engine.active_keys():
            self.root.after(PREVIEW_POLL_MS, lambda: self._poll_freesound_preview(row))
        else:
            self._stop_freesound_preview()

    def _stop_freesound_preview(self):
        row, self._freesound_previewing = self._freesound_previewing, None
        self.audio_engine.stop_key(FREESOUND_PREVIEW_KEY)
        if row is not None and row["preview"].winfo_exists():
            row["preview"].configure(text="Preview")

    # -- adding -------------------------------------------------------------

    def _add_from_freesound(self, row):
        result = row["result"]
        credit = {key: result[key] for key in freesound.CREDIT_KEYS}
        if self._begin_download(result["url"], credit=credit):
            self._freesound_adding = row
            row["add"].configure(text="Adding...", state="disabled")

    def _freesound_add_ended(self, added):
        """Every end of a download comes through here; one that was typed
        in as a link has no row to answer to. The row says how it went,
        since the download's own status may be scrolled out of sight."""
        row, self._freesound_adding = self._freesound_adding, None
        if row is not None and row["add"].winfo_exists():
            if added:
                row["add"].configure(text="Added")
            else:
                row["add"].configure(text="Try again", state="normal")
