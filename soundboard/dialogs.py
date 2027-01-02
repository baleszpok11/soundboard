"""Small modal dialogs: a one-line text prompt, the hotkey recorder, the
error dialog and the bug report window, plus the placement every popup
in the app goes through.

A popup with no parent is placed by Tk on the primary monitor, which on
a multi-monitor desk puts the app on one screen and its messages on
another. Everything here opens over the window it came from: our own
dialogs are centred by hand, and native message boxes are handed a
parent, which is what Tk centres them on."""

import os
import shutil
import tempfile
import threading
import tkinter as tk
import traceback
import webbrowser
from tkinter import messagebox

import customtkinter as ctk

from . import bug_report
from . import updater
from .config import write_error_log
from .hotkeys import (
    MODIFIER_ORDER,
    MouseButtonListener,
    hotkey_part_for_key,
    modifier_for_keysym,
)
from .theme import (
    COLOR_ACCENT_TEXT,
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
    FADE_SLIDER_MAX_S,
    VOLUME_MAX,
    font,
    register_tk,
)


def center_on_parent(window, parent):
    """Put a dialog over the middle of the window that opened it, a
    little above centre so it doesn't cover what it is asking about.
    Called after the dialog's widgets exist, so it knows its own size."""
    try:
        window.update_idletasks()
        width = window.winfo_width() or window.winfo_reqwidth()
        height = window.winfo_height() or window.winfo_reqheight()
        x = parent.winfo_rootx() + (parent.winfo_width() - width) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - height) // 3
        # wm_geometry, not geometry: these are real pixels on whichever
        # monitor the parent is on, not numbers waiting to be scaled.
        window.wm_geometry(f"+{max(x, 0)}+{max(y, 0)}")
    except tk.TclError:
        pass  # the parent went away; where the dialog lands is the least of it


def _parent(window):
    """Tk centres a message box on its parent, and refuses a parent that
    has been destroyed, which happens while the app is shutting down."""
    try:
        if window is not None and window.winfo_exists():
            return {"parent": window}
    except tk.TclError:
        pass
    return {}


_open_boxes = 0


def _box(show, window, title, message):
    global _open_boxes
    _open_boxes += 1
    try:
        return show(title, message, **_parent(window))
    finally:
        _open_boxes -= 1


def dialog_open(window):
    """Whether a message box or one of our modal dialogs is waiting for an
    answer. Tk keeps running callbacks under one, so a global hotkey could
    otherwise change what the question is about."""
    try:
        return bool(_open_boxes) or window.grab_current() is not None
    except KeyError:
        return True  # grabbed by a widget Tk made itself, such as a menu


def info(window, title, message):
    return _box(messagebox.showinfo, window, title, message)


def warn(window, title, message):
    return _box(messagebox.showwarning, window, title, message)


def error(window, title, message):
    return _box(messagebox.showerror, window, title, message)


def ask_yes_no(window, title, message):
    return _box(messagebox.askyesno, window, title, message)


def ask_yes_no_cancel(window, title, message):
    return _box(messagebox.askyesnocancel, window, title, message)


class TextDialog(ctk.CTkToplevel):
    """Asks for one line of text, prefilled. `get()` returns the stripped
    text, or None when cancelled."""

    def __init__(self, parent, title, prompt, initial=""):
        super().__init__(parent)
        self.title(title)
        self.configure(fg_color=COLOR_SURFACE)
        self.resizable(False, False)
        self.result = None
        ctk.CTkLabel(self, text=prompt, text_color=COLOR_TEXT).pack(anchor="w", padx=16, pady=(16, 6))
        self.entry = ctk.CTkEntry(
            self, width=360, fg_color=COLOR_ROW, text_color=COLOR_TEXT, border_color=COLOR_BORDER,
        )
        self.entry.pack(fill="x", padx=16)
        self.entry.insert(0, initial)
        self.entry.select_range(0, "end")
        buttons = ctk.CTkFrame(self, fg_color=COLOR_SURFACE)
        buttons.pack(fill="x", padx=16, pady=16)
        ctk.CTkButton(
            buttons, text="Cancel", width=90, command=self.destroy,
            fg_color=COLOR_ROW, hover_color=COLOR_ROW_HOVER, text_color=COLOR_TEXT,
            border_width=1, border_color=COLOR_BORDER,
        ).pack(side="right")
        ctk.CTkButton(
            buttons, text="OK", width=90, command=self._ok,
            fg_color=COLOR_ORANGE, hover_color=COLOR_ORANGE_HOVER, text_color=COLOR_ON_ACCENT,
        ).pack(side="right", padx=(0, 6))
        self.entry.bind("<Return>", lambda e: self._ok())
        self.bind("<Escape>", lambda e: self.destroy())
        self.transient(parent)
        center_on_parent(self, parent)
        self.after(50, self._focus)

    def _focus(self):
        self.entry.focus_force()
        try:
            self.grab_set()
        except tk.TclError:
            self.after(50, self._focus)

    def _ok(self):
        self.result = self.entry.get().strip()
        self.destroy()

    def get(self):
        self.wait_window()
        return self.result


class FadeDialog(ctk.CTkToplevel):
    """One sound's fade times, on three sliders.

    Like VolumeDialog, each slider applies as it moves and there is
    nothing to confirm. The crossfade slider is disabled unless the sound
    loops, because a clip that stops at its end has no wrap to smooth.
    """

    def __init__(self, parent, name, fades, looping, on_change):
        super().__init__(parent)
        self.title("Fades")
        self.configure(fg_color=COLOR_SURFACE)
        self.resizable(False, False)
        self._on_change = on_change
        self._values = dict(fades)

        ctk.CTkLabel(
            self, text=name, text_color=COLOR_TEXT, anchor="w",
            font=font("body_bold"),
        ).pack(anchor="w", padx=16, pady=(16, 0))

        self._rows = {}
        for key, label, enabled in (
            ("fade_in", "Fade in", True),
            ("fade_out", "Fade out", True),
            ("crossfade", "Loop crossfade", looping),
        ):
            self._add_row(key, label, enabled)

        if not looping:
            ctk.CTkLabel(
                self, text="Turn on Loop to use a crossfade.",
                text_color=COLOR_TEXT_DIM, font=font("small"), anchor="w",
            ).pack(anchor="w", padx=16)

        ctk.CTkButton(
            self, text="Done", width=90, command=self.destroy,
            fg_color=COLOR_ORANGE, hover_color=COLOR_ORANGE_HOVER,
            text_color=COLOR_ON_ACCENT,
        ).pack(anchor="e", padx=16, pady=(8, 16))

        self.bind("<Escape>", lambda e: self.destroy())
        self.transient(parent)
        center_on_parent(self, parent)
        self.after(50, self._focus)

    def _add_row(self, key, label, enabled):
        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(8, 0))
        ctk.CTkLabel(
            row, text=label, text_color=COLOR_TEXT_DIM, font=font("small"),
            width=104, anchor="w",
        ).pack(side="left")
        value_label = ctk.CTkLabel(
            row, text=self._text(self._values.get(key, 0.0)),
            text_color=COLOR_TEXT_DIM, font=font("small"), width=46,
        )
        # Tenths of a second up to FADE_SLIDER_MAX_S: finer than that is
        # not something anyone sets by ear on a soundboard.
        slider = ctk.CTkSlider(
            row, from_=0, to=FADE_SLIDER_MAX_S, width=220,
            number_of_steps=int(FADE_SLIDER_MAX_S * 10),
            command=lambda value, k=key: self._changed(k, value),
        )
        slider.set(self._values.get(key, 0.0))
        if not enabled:
            slider.configure(state="disabled")
        slider.pack(side="left")
        value_label.pack(side="left", padx=(8, 0))
        self._rows[key] = (slider, value_label)

    @staticmethod
    def _text(seconds):
        return "none" if not seconds else f"{seconds:.1f}s"

    def _changed(self, key, value):
        seconds = round(value, 1)
        self._values[key] = seconds
        self._rows[key][1].configure(text=self._text(seconds))
        self._on_change(key, seconds)

    def _focus(self):
        self._rows["fade_in"][0].focus_force()
        try:
            self.grab_set()
        except tk.TclError:
            self.after(50, self._focus)


class VolumeDialog(ctk.CTkToplevel):
    """One sound's volume, on a slider.

    The list rows carry this slider inline, but a tile is a single button
    and its menu is a tk.Menu, which holds text entries and nothing else -
    so for the grid the slider needs a window of its own. It applies as it
    moves, exactly like the inline one, which is why there is nothing here
    to confirm and no Cancel to promise an undo this never had.
    """

    def __init__(self, parent, name, volume, on_change):
        super().__init__(parent)
        self.title("Volume")
        self.configure(fg_color=COLOR_SURFACE)
        self.resizable(False, False)
        self._on_change = on_change

        ctk.CTkLabel(
            self, text=name, text_color=COLOR_TEXT, anchor="w",
            font=font("body_bold"),
        ).pack(anchor="w", padx=16, pady=(16, 0))

        row = ctk.CTkFrame(self, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=(8, 4))
        self.value_label = ctk.CTkLabel(
            row, text=f"{volume}%", text_color=COLOR_TEXT_DIM,
            font=font("small"), width=46,
        )
        self.slider = ctk.CTkSlider(
            row, from_=0, to=VOLUME_MAX, number_of_steps=VOLUME_MAX, width=240,
            command=self._changed,
        )
        self.slider.set(volume)
        self.slider.pack(side="left")
        self.value_label.pack(side="left", padx=(8, 0))

        ctk.CTkButton(
            self, text="Done", width=90, command=self.destroy,
            fg_color=COLOR_ORANGE, hover_color=COLOR_ORANGE_HOVER,
            text_color=COLOR_ON_ACCENT,
        ).pack(anchor="e", padx=16, pady=(4, 16))

        self.bind("<Escape>", lambda e: self.destroy())
        self.transient(parent)
        center_on_parent(self, parent)
        self.after(50, self._focus)

    def _focus(self):
        self.slider.focus_force()
        try:
            self.grab_set()
        except tk.TclError:
            # The parent still holds the grab from the menu that opened
            # this; try again rather than leaving the window unfocused.
            self.after(50, self._focus)

    def _changed(self, value):
        percent = int(round(value))
        self.value_label.configure(text=f"{percent}%")
        self._on_change(percent)


class HotkeyDialog(ctk.CTkToplevel):
    """Records a hotkey by pressing it, or lets it be typed. `result` is the
    hotkey text, "" to clear, or None when cancelled. `mouse` is whether a
    mouse button will do."""

    def __init__(self, parent, title, current, mouse=True):
        super().__init__(parent)
        self._allow_mouse = mouse
        self._mouse = None
        self.title(title)
        self.configure(fg_color=COLOR_SURFACE)
        self.resizable(False, False)
        self.result = None
        self._held = set()
        self._recording = False

        self.prompt = ctk.CTkLabel(self, text="", text_color=COLOR_TEXT, justify="left")
        self.prompt.pack(anchor="w", padx=16, pady=(16, 6))
        self.entry = ctk.CTkEntry(
            self, width=320, fg_color=COLOR_ROW, text_color=COLOR_TEXT, border_color=COLOR_BORDER,
        )
        self.entry.pack(fill="x", padx=16)
        if current:
            self.entry.insert(0, current)
        self.error = ctk.CTkLabel(self, text="", text_color=COLOR_ERROR, justify="left", wraplength=320)
        self.error.pack(anchor="w", padx=16, pady=(4, 0))

        buttons = ctk.CTkFrame(self, fg_color=COLOR_SURFACE)
        buttons.pack(fill="x", padx=16, pady=(8, 16))
        secondary = dict(
            fg_color=COLOR_ROW, hover_color=COLOR_ROW_HOVER, text_color=COLOR_TEXT,
            border_width=1, border_color=COLOR_BORDER, width=90,
        )
        self.record_button = ctk.CTkButton(buttons, text="Record again", command=self._start_recording, **secondary)
        self.record_button.pack(side="left")
        ctk.CTkButton(buttons, text="Clear", command=self._clear, **secondary).pack(side="left", padx=(6, 0))
        ctk.CTkButton(buttons, text="Cancel", command=self.destroy, **secondary).pack(side="right")
        ctk.CTkButton(
            buttons, text="Save", width=90, command=self._save,
            fg_color=COLOR_ORANGE, hover_color=COLOR_ORANGE_HOVER, text_color=COLOR_ON_ACCENT,
        ).pack(side="right", padx=(0, 6))

        self.bind("<KeyPress>", self._on_key_press)
        self.bind("<KeyRelease>", self._on_key_release)
        self.entry.bind("<FocusIn>", lambda e: self._stop_recording(restore=True))
        self.entry.bind("<Return>", lambda e: self._save())
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.transient(parent)
        center_on_parent(self, parent)
        self.after(50, self._start_recording)

    def _start_recording(self):
        if not self._recording:
            self._before = self.entry.get()
        self._recording = True
        self._held.clear()
        self.error.configure(text="")
        self.prompt.configure(
            text="Press the key combination now (e.g. Ctrl+Alt+1)"
            + (",\nor a middle or side mouse button." if self._allow_mouse else ".")
            + "\nEsc stops recording; you can also type it below."
        )
        self._listen_to_mouse()
        self.record_button.configure(state="disabled")
        self.focus_force()
        try:
            self.grab_set()
        except tk.TclError:
            self.after(50, self._start_recording)  # not visible yet

    def _stop_recording(self, restore=False):
        if restore and self._recording:
            self._show(self._before)  # drop a half-pressed combo
        self._recording = False
        self._stop_mouse()
        self._held.clear()
        self.prompt.configure(text="Hotkey (e.g. <ctrl>+<alt>+1). Leave empty to clear.")
        self.record_button.configure(state="normal")

    def _listen_to_mouse(self):
        """Through pynput rather than Tk's own button events, so what is
        recorded is the button the hotkey will later see: Tk numbers the
        side buttons differently per platform and version."""
        if not self._allow_mouse or self._mouse is not None:
            return
        try:
            self._mouse = MouseButtonListener(self._on_mouse_button)
            self._mouse.start()
        except Exception:
            self._mouse = None  # keys still record, and it can be typed

    def _stop_mouse(self):
        if self._mouse is not None:
            self._mouse.stop()
            self._mouse = None

    def _on_mouse_button(self, part, pressed):
        # Runs on the listener thread.
        if not pressed:
            return
        try:
            self.after(0, self._record_mouse, part)
        except (RuntimeError, tk.TclError):
            pass  # closed in the meantime

    def _record_mouse(self, part):
        if self._recording:
            self._show(self._combo(part))
            self.error.configure(text="")
            self._stop_recording()

    def destroy(self):
        self._recording = False
        self._stop_mouse()
        super().destroy()

    def _on_key_press(self, event):
        if not self._recording:
            return None
        if event.keysym == "Escape":
            self._stop_recording(restore=True)
            return "break"
        modifier = modifier_for_keysym(event.keysym)
        if modifier:
            self._held.add(modifier)
            self._show(self._combo())
            return "break"
        # Shift and Control state bits are the same on every platform.
        if event.state & 0x1:
            self._held.add("shift")
        if event.state & 0x4:
            self._held.add("ctrl")
        part = hotkey_part_for_key(event.keysym, event.keycode)
        if part is None:
            self.error.configure(text="That key can't be used in a hotkey. Try another one.")
            return "break"
        if not self._held and not part.startswith("<"):
            self.error.configure(text="Add a modifier (Ctrl, Alt, ...) so the key doesn't fire while you type.")
            return "break"
        self._show(self._combo(part))
        self.error.configure(text="")
        self._stop_recording()
        return "break"

    def _on_key_release(self, event):
        modifier = modifier_for_keysym(event.keysym)
        if self._recording and modifier:
            self._held.discard(modifier)
            return "break"
        return None

    def _combo(self, key=None):
        parts = [f"<{m}>" for m in MODIFIER_ORDER if m in self._held]
        if key:
            parts.append(key)
        return "+".join(parts)

    def _show(self, text):
        self.entry.delete(0, "end")
        self.entry.insert(0, text)

    def _clear(self):
        self._recording = False
        self._stop_recording()
        self._show("")

    def _save(self):
        self.result = self.entry.get().strip()
        self.destroy()

    def get(self):
        self.wait_window()
        return self.result


class ErrorDialog(ctk.CTkToplevel):
    """Shows an error and offers to report it."""

    def __init__(self, parent, title, message):
        super().__init__(parent)
        self.title(title)
        self.configure(fg_color=COLOR_SURFACE)
        self.report = False
        ctk.CTkLabel(
            self, text=message, text_color=COLOR_TEXT, justify="left", anchor="w", wraplength=460,
        ).pack(anchor="w", padx=16, pady=(16, 8))
        buttons = ctk.CTkFrame(self, fg_color=COLOR_SURFACE)
        buttons.pack(fill="x", padx=16, pady=(0, 16))
        ctk.CTkButton(
            buttons, text="Close", width=90, command=self.destroy,
            fg_color=COLOR_ROW, hover_color=COLOR_ROW_HOVER, text_color=COLOR_TEXT,
            border_width=1, border_color=COLOR_BORDER,
        ).pack(side="right")
        ctk.CTkButton(
            buttons, text="Report bug", width=110, command=self._report,
            fg_color=COLOR_ORANGE, hover_color=COLOR_ORANGE_HOVER, text_color=COLOR_ON_ACCENT,
        ).pack(side="right", padx=(0, 6))
        self.transient(parent)
        center_on_parent(self, parent)
        self.after(50, self._focus)

    def _focus(self):
        self.focus_force()
        try:
            self.grab_set()
        except tk.TclError:
            self.after(50, self._focus)

    def _report(self):
        self.report = True
        self.destroy()

    def wants_report(self):
        self.wait_window()
        return self.report


def show_error(parent, title, message, config=None, host_api=None):
    """Error dialog that can carry straight on into a bug report."""
    if ErrorDialog(parent, title, message).wants_report():
        ReportDialog(parent, config=config, host_api=host_api).wait_window()


def handle_exception(parent, exc_type, exc_value, exc_tb, config=None, host_api=None):
    """Windowed builds have no console, so show UI errors instead of
    losing them. Used as Tk's report_callback_exception."""
    text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
    log_path = write_error_log(text)
    details = f"\n\nDetails were saved to:\n{log_path}" if log_path else ""
    show_error(parent, "Unexpected error", f"{exc_value}{details}", config, host_api)


class ReportDialog(ctk.CTkToplevel):
    """Collects a description and shows the whole report before anything
    is sent."""

    def __init__(self, parent, config=None, host_api=None):
        super().__init__(parent)
        self.title("Report a bug")
        self.configure(fg_color=COLOR_SURFACE)
        self.geometry("620x620")
        self._error_text = bug_report.last_error()
        self._environment = bug_report.environment(config, host_api)
        self._sending = False

        ctk.CTkLabel(
            self, text="What were you doing when it went wrong?", text_color=COLOR_TEXT,
        ).pack(anchor="w", padx=16, pady=(16, 4))
        self.description = ctk.CTkTextbox(
            self, height=90, fg_color=COLOR_ROW, text_color=COLOR_TEXT,
            border_color=COLOR_BORDER, border_width=1,
        )
        self.description.pack(fill="x", padx=16)
        self.description.bind("<KeyRelease>", lambda e: self._refresh_preview())

        ctk.CTkLabel(
            self, text="Contact (optional, only if you want a reply):", text_color=COLOR_TEXT,
        ).pack(anchor="w", padx=16, pady=(10, 4))
        self.contact = ctk.CTkEntry(
            self, fg_color=COLOR_ROW, text_color=COLOR_TEXT, border_color=COLOR_BORDER,
        )
        self.contact.pack(fill="x", padx=16)
        self.contact.bind("<KeyRelease>", lambda e: self._refresh_preview())

        ctk.CTkLabel(
            self,
            text=(
                "This is everything that would be sent. Nothing leaves your computer "
                "until you press Send. Your folder names are replaced with ~ and no "
                "sound file names are included."
            ),
            text_color=COLOR_TEXT_DIM, justify="left", anchor="w", wraplength=580,
        ).pack(anchor="w", padx=16, pady=(12, 4))
        self.preview = ctk.CTkTextbox(
            self, fg_color=COLOR_ROW, text_color=COLOR_TEXT_DIM,
            border_color=COLOR_ROW, border_width=1,
        )
        self.preview.pack(fill="both", expand=True, padx=16)

        self.status = ctk.CTkLabel(self, text="", text_color=COLOR_TEXT, anchor="w", wraplength=580)
        self.status.pack(fill="x", padx=16, pady=(6, 0))

        buttons = ctk.CTkFrame(self, fg_color=COLOR_SURFACE)
        buttons.pack(fill="x", padx=16, pady=(6, 16))
        secondary = dict(
            fg_color=COLOR_ROW, hover_color=COLOR_ROW_HOVER, text_color=COLOR_TEXT,
            border_width=1, border_color=COLOR_BORDER,
        )
        ctk.CTkButton(buttons, text="Cancel", width=90, command=self.destroy, **secondary).pack(side="right")
        self.send_button = ctk.CTkButton(
            buttons, text="Send", width=110, command=self._send,
            fg_color=COLOR_ORANGE, hover_color=COLOR_ORANGE_HOVER, text_color=COLOR_ON_ACCENT,
        )
        self.send_button.pack(side="right", padx=(0, 6))
        ctk.CTkButton(buttons, text="Copy report", width=110, command=self._copy, **secondary).pack(side="left")

        self._refresh_preview()
        self.transient(parent)
        center_on_parent(self, parent)
        self.after(50, self._focus)

    def _focus(self):
        self.description.focus_force()
        try:
            self.grab_set()
        except tk.TclError:
            self.after(50, self._focus)

    def _body(self):
        return bug_report.build(
            self.description.get("1.0", "end"), self.contact.get(), self._error_text, self._environment
        )

    def _refresh_preview(self):
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        self.preview.insert("1.0", self._body())
        self.preview.configure(state="disabled")

    def _copy(self):
        self.clipboard_clear()
        self.clipboard_append(self._body())
        self.status.configure(text="Report copied to your clipboard.", text_color=COLOR_ACCENT_TEXT)

    def _send(self):
        if not self.description.get("1.0", "end").strip():
            self.status.configure(
                text="Please say what you were doing first.", text_color=COLOR_ERROR
            )
            return
        title = bug_report.title_for(self.description.get("1.0", "end"), self._error_text)
        body = self._body()
        if not bug_report.sending_available():
            self._open_in_browser(title, body)
            return
        self._sending = True
        self.send_button.configure(state="disabled")
        self.status.configure(text="Sending...", text_color=COLOR_TEXT)
        threading.Thread(target=self._send_worker, args=(title, body), daemon=True).start()

    def _send_worker(self, title, body):
        try:
            url = bug_report.send(title, body, self._error_text)
        except Exception as e:
            message = str(e)
            self.after(0, lambda: self._send_failed(title, body, message))
            return
        self.after(0, lambda: self._sent(url))

    def _sent(self, url):
        self._sending = False
        self.status.configure(text=f"Thank you. Your report is at {url}", text_color=COLOR_ACCENT_TEXT)
        self.send_button.configure(state="disabled", text="Sent")
        if url:
            webbrowser.open(url)

    def _send_failed(self, title, body, error):
        self._sending = False
        self.send_button.configure(state="normal")
        self.status.configure(
            text=f"Could not send the report ({error}). Opening GitHub instead.",
            text_color=COLOR_ERROR,
        )
        self._open_in_browser(title, body)

    def _open_in_browser(self, title, body):
        """Without a relay, the report goes through GitHub's new issue page,
        which needs an account, so the full text goes to the clipboard too."""
        self._copy()
        webbrowser.open(bug_report.browser_url(title, body))
        self.status.configure(
            text=(
                "Opened GitHub's new issue page in your browser, with the report filled in. "
                "It is on your clipboard as well, in case anything is missing."
            ),
            text_color=COLOR_ACCENT_TEXT,
        )


class UpdateDialog(ctk.CTkToplevel):
    """Offers a new release, downloads it and installs it. Nothing is
    replaced until Install is pressed, and a failure leaves the running
    build alone."""

    NOTES_LINES = 12

    def __init__(self, parent, release, config=None, on_skip=None):
        super().__init__(parent)
        self.title("Update available")
        self.configure(fg_color=COLOR_SURFACE)
        self.release = release
        self.config_data = config
        self._on_skip = on_skip
        self._cancelled = False
        self._busy = False
        self._installing = False

        ctk.CTkLabel(
            self, text=f"Soundboard {release.version} is available.",
            text_color=COLOR_ACCENT_TEXT, anchor="w",
            font=ctk.CTkFont(size=15, weight="bold"),
        ).pack(anchor="w", padx=16, pady=(16, 2))
        ctk.CTkLabel(
            self, text=f"You are running {updater.APP_VERSION}.",
            text_color=COLOR_TEXT_DIM, anchor="w",
        ).pack(anchor="w", padx=16, pady=(0, 8))

        if release.notes:
            notes = tk.Text(
                self, height=self.NOTES_LINES, width=64, wrap="word",
                relief="flat", padx=10, pady=8, highlightthickness=0,
                font=font("body"),
            )
            register_tk(notes, bg=COLOR_ROW, fg=COLOR_TEXT)
            notes.insert("1.0", release.notes)
            notes.configure(state="disabled")
            notes.pack(fill="both", expand=True, padx=16, pady=(0, 8))

        self.status = ctk.CTkLabel(
            self, text=self._opening_status(), text_color=COLOR_TEXT,
            anchor="w", justify="left", wraplength=460,
        )
        self.status.pack(fill="x", padx=16, pady=(0, 6))
        self.progress = ctk.CTkProgressBar(self, progress_color=COLOR_ORANGE, fg_color=COLOR_ROW)
        self.progress.set(0)

        buttons = ctk.CTkFrame(self, fg_color=COLOR_SURFACE)
        buttons.pack(fill="x", padx=16, pady=(0, 16))
        self.close_button = ctk.CTkButton(
            buttons, text="Later", width=90, command=self._close,
            fg_color=COLOR_ROW, hover_color=COLOR_ROW_HOVER, text_color=COLOR_TEXT,
            border_width=1, border_color=COLOR_BORDER,
        )
        self.close_button.pack(side="right")
        self.skip_button = ctk.CTkButton(
            buttons, text="Skip this version", width=140, command=self._skip,
            fg_color=COLOR_ROW, hover_color=COLOR_ROW_HOVER, text_color=COLOR_TEXT,
            border_width=1, border_color=COLOR_BORDER,
        )
        self.skip_button.pack(side="right", padx=(0, 6))
        self.action_button = ctk.CTkButton(
            buttons, text=self._action_text(), width=150, command=self._start,
            fg_color=COLOR_ORANGE, hover_color=COLOR_ORANGE_HOVER, text_color=COLOR_ON_ACCENT,
        )
        self.action_button.pack(side="right", padx=(0, 6))
        ctk.CTkButton(
            buttons, text="Release page", width=110,
            command=lambda: webbrowser.open(updater.RELEASES_PAGE),
            fg_color=COLOR_ROW, hover_color=COLOR_ROW_HOVER, text_color=COLOR_TEXT,
            border_width=1, border_color=COLOR_BORDER,
        ).pack(side="left")

        self.protocol("WM_DELETE_WINDOW", self._close)
        self.transient(parent)
        center_on_parent(self, parent)

    def _action_text(self):
        return "Download and install" if updater.can_self_update() else "Download"

    def _opening_status(self):
        if not updater.is_frozen():
            return "This is a source checkout, so there is nothing here to replace."
        if updater.can_self_update():
            return "Soundboard will restart once the update is installed."
        return (
            "Downloaded updates have to be installed by hand on this system: "
            "the app is unsigned, and a replacement copied in automatically can "
            "be blocked from opening."
        )

    # -- running ---------------------------------------------------------

    def _download_dir(self):
        """Where the download goes, and whether that is ours to delete.
        A by-hand install needs the file to still be there later, so it
        lands in Downloads rather than a temp directory the OS may purge."""
        if not updater.can_self_update():
            downloads = os.path.join(os.path.expanduser("~"), "Downloads")
            if os.path.isdir(downloads):
                return downloads, False
        return tempfile.mkdtemp(prefix="soundboard-update-"), True

    def _start(self):
        if self._busy:
            return
        self._busy = True
        self._cancelled = False
        self.action_button.configure(text="Cancel", command=self._cancel)
        self.skip_button.configure(state="disabled")
        self.progress.set(0)
        self.progress.pack(fill="x", padx=16, pady=(0, 8), before=self.status)
        self.status.configure(text="Downloading...")
        directory, temporary = self._download_dir()
        threading.Thread(target=self._work, args=(directory, temporary), daemon=True).start()

    def _cancel(self):
        self._cancelled = True
        self.status.configure(text="Cancelling...")

    def _work(self, directory, temporary):
        """Download, then install. Runs off the main thread; every UI
        touch goes back through after()."""
        keep = False
        try:
            try:
                path = updater.download(
                    self.release, directory,
                    on_progress=self._report_progress,
                    cancel=lambda: self._cancelled,
                )
            except updater.UpdateError as e:
                self._finish(str(e))
                return
            if not updater.can_self_update():
                keep = True  # the user installs this copy by hand
                self._finish(
                    f"Downloaded to {path}. Install it over your current copy, then reopen Soundboard.",
                    reveal=path,
                )
                return
            # Set here rather than in the posted callback: the close paths
            # have to be shut before apply() starts, not one event later.
            self._installing = True
            self._post(self._show_installing)
            try:
                updater.apply(path)
            except updater.UpdateError as e:
                self._finish(str(e))
                return
        finally:
            if temporary and not keep:
                shutil.rmtree(directory, ignore_errors=True)
        # apply() has already started the new build, so this process has to
        # go whether or not the dialog is still on screen.
        self._post(self._quit_for_relaunch)
        if not self._exists():
            os._exit(0)

    def _show_installing(self):
        """Past this point there is nothing to cancel: the binary is being
        replaced, and stopping half way would leave no working copy."""
        self.status.configure(text="Installing...")
        self.action_button.configure(state="disabled")
        self.close_button.configure(state="disabled")

    def _report_progress(self, done, total):
        if total:
            fraction = done / total
            megabytes = f"{done / 1048576:.0f} of {total / 1048576:.0f} MB"
        else:
            fraction = None
            megabytes = f"{done / 1048576:.0f} MB"

        def show():
            if fraction is not None:
                self.progress.set(fraction)
            self.status.configure(text=f"Downloading... {megabytes}")

        self._post(show)

    def _exists(self):
        try:
            return bool(self.winfo_exists())
        except tk.TclError:
            return False

    def _post(self, call):
        """Hop back to the Tk thread, ignoring a window already closed."""
        try:
            self.after(0, call)
        except tk.TclError:
            pass

    def _finish(self, message, reveal=None):
        def done():
            self._busy = False
            self._installing = False
            self.progress.pack_forget()
            self.status.configure(text=message)
            self.action_button.configure(
                text=self._action_text(), command=self._start, state="normal",
            )
            self.skip_button.configure(state="normal")
            self.close_button.configure(state="normal")
            if reveal:
                updater.reveal(reveal)
        self._post(done)

    def _quit_for_relaunch(self):
        self.status.configure(text="Restarting...")
        self.update_idletasks()
        master = self.master
        self.destroy()
        try:
            master.winfo_toplevel().quit()
        except tk.TclError:
            pass
        os._exit(0)

    # -- closing ---------------------------------------------------------

    def _skip(self):
        if self._installing:
            return
        if self.config_data is not None:
            self.config_data["skipped_version"] = self.release.version
            if self._on_skip is not None:
                self._on_skip()
        self._close()

    def _close(self):
        if self._installing:
            # Closing now would orphan the relaunch and leave the old copy
            # running next to the new one.
            return
        if self._busy:
            self._cancelled = True
        self.destroy()
