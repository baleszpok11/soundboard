"""Global hotkey plumbing: key and mouse button naming, the listeners, and
the macOS permission and keyboard layout quirks."""

import contextlib
import re
import sys

from pynput import keyboard as pynkeyboard
from pynput import mouse as pynmouse

MACOS_INPUT_MONITORING_URL = "x-apple.systempreferences:com.apple.preference.security?Privacy_ListenEvent"

# Tk keysym prefixes of modifier keys, mapped to pynput names.
MODIFIER_KEYSYMS = {
    "Control": "ctrl",
    "Shift": "shift",
    "Alt": "alt",
    "Option": "alt",
    "Command": "cmd",
    "Super": "cmd",
    "Win": "cmd",
    # Meta is the Command key in Tk on macOS, and usually Alt elsewhere.
    "Meta": "cmd" if sys.platform == "darwin" else "alt",
}
MODIFIER_ORDER = ("ctrl", "alt", "shift", "cmd")
# Tk keysyms of non-character keys, mapped to pynput Key names.
NAMED_KEYSYMS = {
    "Return": "enter", "KP_Enter": "enter", "space": "space", "Tab": "tab",
    "BackSpace": "backspace", "Delete": "delete", "Insert": "insert",
    "Home": "home", "End": "end", "Prior": "page_up", "Next": "page_down",
    "Up": "up", "Down": "down", "Left": "left", "Right": "right",
    "Pause": "pause", "Print": "print_screen", "Scroll_Lock": "scroll_lock",
    "Caps_Lock": "caps_lock", "Num_Lock": "num_lock", "Menu": "menu",
}

HOTKEY_MODIFIERS = frozenset(
    {pynkeyboard.Key.ctrl, pynkeyboard.Key.alt, pynkeyboard.Key.shift, pynkeyboard.Key.cmd}
)

# pynput's button names (x1/x2 on Windows, button8/button9 on X11) mapped
# to the hotkey part. The left and right buttons are left out on purpose:
# a hotkey on either would fire on ordinary clicking.
MOUSE_PARTS = {
    "middle": "<mouse_middle>",
    "x1": "<mouse_back>", "button8": "<mouse_back>",
    "x2": "<mouse_forward>", "button9": "<mouse_forward>",
}
MOUSE_HOTKEY_PARTS = frozenset(MOUSE_PARTS.values())
# macOS numbers the buttons, and pynput calls every one past the right
# button "middle" there.
MACOS_MOUSE_PARTS = {2: "<mouse_middle>", 3: "<mouse_back>", 4: "<mouse_forward>"}


def hotkey_permission_granted():
    """False when macOS will silently block global hotkeys because the app
    has neither Input Monitoring nor Accessibility permission."""
    if sys.platform != "darwin":
        return True
    try:
        import HIServices
        import Quartz
        return bool(HIServices.AXIsProcessTrusted() or Quartz.CGPreflightListenEventAccess())
    except Exception:
        return True


def request_hotkey_permission():
    """Ask macOS to show its Input Monitoring prompt (only shown once)."""
    try:
        import Quartz
        Quartz.CGRequestListenEventAccess()
    except Exception:
        pass


_macos_layout_context = None


def pin_macos_keyboard_layout():
    """pynput reads the keyboard layout when its listener thread starts,
    but current macOS only allows that on the main thread and kills the
    process otherwise. Read it here (call from the main thread) and give
    pynput the cached value."""
    if sys.platform != "darwin":
        return
    from pynput._util import darwin as darwin_util
    from pynput.keyboard import _darwin as darwin_keyboard

    global _macos_layout_context
    with darwin_util.keycode_context() as context:
        _macos_layout_context = context

    @contextlib.contextmanager
    def cached_context():
        yield context

    darwin_keyboard.keycode_context = cached_context


def macos_base_char(vk):
    """The character a key types without modifiers, from the layout pinned
    by pin_macos_keyboard_layout (safe to call from any thread)."""
    if _macos_layout_context is None:
        return None
    from pynput._util import darwin as darwin_util
    try:
        char = darwin_util.keycode_to_string(_macos_layout_context, vk)
    except Exception:
        return None
    return char if len(char) == 1 and char.isprintable() else None


def modifier_for_keysym(keysym):
    return MODIFIER_KEYSYMS.get(keysym.split("_")[0])


def hotkey_part_for_key(keysym, keycode):
    """The pynput hotkey part for a non-modifier key event, using the key's
    unmodified character (Shift+1 gives "1", Option+1 on macOS gives "1").
    Returns None for keys that can't be used."""
    if keysym in NAMED_KEYSYMS:
        return f"<{NAMED_KEYSYMS[keysym]}>"
    if re.fullmatch(r"F([1-9]|1[0-9]|20)", keysym):
        return f"<{keysym.lower()}>"
    if keysym.startswith("KP_"):
        return None  # numpad keys don't map to a stable character
    char = None
    try:
        if sys.platform == "darwin":
            # Tk on macOS puts the virtual key code in the top byte.
            from pynput._util import darwin as darwin_util
            with darwin_util.keycode_context() as context:
                char = darwin_util.keycode_to_string(context, keycode >> 24)
        elif sys.platform == "win32":
            import ctypes
            # MAPVK_VK_TO_CHAR; the high bit marks dead keys.
            code = ctypes.windll.user32.MapVirtualKeyW(keycode, 2) & 0x7FFFFFFF
            char = chr(code) if code else None
    except Exception:
        char = None
    if not char and len(keysym) == 1:
        char = keysym
    if not char or len(char) != 1 or not char.isprintable() or char.isspace():
        return None
    return char.lower()


def parse_hotkey(hotkey):
    """The set of keys a hotkey text resolves to: pynput keys, plus one of
    MOUSE_HOTKEY_PARTS when it ends in a mouse button, which takes
    modifiers but no other key. Raises ValueError if unparsable."""
    *rest, last = hotkey.split("+")
    button = last.lower()
    if button not in MOUSE_HOTKEY_PARTS:
        return frozenset(pynkeyboard.HotKey.parse(hotkey))
    keys = frozenset(pynkeyboard.HotKey.parse("+".join(rest))) if rest else frozenset()
    if not keys <= HOTKEY_MODIFIERS:
        raise ValueError(hotkey)
    return keys | {button}


def hotkey_keys(hotkey):
    """parse_hotkey(), or None if unparsable."""
    try:
        return parse_hotkey(hotkey)
    except ValueError:
        return None


def is_valid_hotkey(hotkey):
    return hotkey_keys(hotkey) is not None


def uses_mouse(hotkey):
    return bool((hotkey_keys(hotkey) or frozenset()) & MOUSE_HOTKEY_PARTS)


class MouseButtonListener(pynmouse.Listener):
    """Calls on_button(part, pressed) for the mouse buttons a hotkey can
    use, on the listener thread."""

    def __init__(self, on_button):
        self._on_button = on_button
        self._macos_number = None
        super().__init__(on_click=self._clicked)

    def _handle_message(self, *args):
        if sys.platform == "darwin":
            import Quartz
            self._macos_number = Quartz.CGEventGetIntegerValueField(
                args[2], Quartz.kCGMouseEventButtonNumber)
        return super()._handle_message(*args)

    def _clicked(self, x, y, button, pressed, injected):
        if sys.platform == "darwin":
            part = MACOS_MOUSE_PARTS.get(self._macos_number)
        else:
            part = MOUSE_PARTS.get(button.name)
        if part and not injected:
            self._on_button(part, pressed)


class HotkeyListener(pynkeyboard.GlobalHotKeys):
    """GlobalHotKeys that only fires a hotkey when exactly its modifiers are
    held (pynput alone also fires <alt>+1 for Ctrl+Alt+1), and reports while
    a key combination is held (push-to-talk). Mouse buttons come from a
    second listener, started only while a hotkey uses one: on Windows it
    is a hook that every mouse movement passes through. Callbacks run on
    the listener threads."""

    def __init__(self, hotkeys, hold_hotkey=None, on_hold=None):
        self._pressed = set()
        self._mouse = None
        super().__init__({})
        self._hold_keys = parse_hotkey(hold_hotkey) if hold_hotkey else frozenset()
        self._on_hold = on_hold
        self._holding = False
        self._bind(hotkeys)

    def _bind(self, hotkeys):
        bound, keys_used = [], set(self._hold_keys)
        for text, action in hotkeys.items():
            keys = parse_hotkey(text)
            keys_used |= keys
            hotkey = pynkeyboard.HotKey(
                keys, self._when_modifiers(keys & HOTKEY_MODIFIERS, action))
            hotkey._state = set(keys & set(self._pressed))
            bound.append(hotkey)
        self._hotkeys = bound
        self._wants_mouse = bool(keys_used & MOUSE_HOTKEY_PARTS)

    def rebind(self, hotkeys):
        """Swap the hotkeys without restarting. A new listener would know
        nothing of the keys already down: with Ctrl+Alt still held the next
        press would do nothing, and a held key's auto-repeat would count as
        a fresh press and fire again."""
        self._bind(hotkeys)
        self._sync_mouse()

    def start(self):
        super().start()
        self._sync_mouse()

    def stop(self):
        self._wants_mouse = False
        self._sync_mouse()
        super().stop()

    def _sync_mouse(self):
        if self._wants_mouse and self._mouse is None:
            self._mouse = MouseButtonListener(self._on_mouse_button)
            self._mouse.start()
        elif not self._wants_mouse and self._mouse is not None:
            self._mouse.stop()
            self._mouse = None
            self._pressed -= MOUSE_HOTKEY_PARTS  # nobody will see them released

    def _on_mouse_button(self, part, pressed):
        if pressed:
            self._pressed.add(part)
        else:
            self._pressed.discard(part)
        for hotkey in self._hotkeys:
            if pressed:
                hotkey.press(part)
            else:
                hotkey.release(part)
        if self._hold_keys:
            self._update_hold()

    def _when_modifiers(self, modifiers, action):
        def run():
            if self._pressed & HOTKEY_MODIFIERS == modifiers:
                action()
        return run

    def canonical(self, key):
        # pynput on macOS reports the typed character (Option+1 is "¡",
        # Shift+1 is "!"), so hotkeys like <alt>+1 would never match. Use
        # the key's unmodified character instead, as Windows does.
        if sys.platform == "darwin" and isinstance(key, pynkeyboard.KeyCode) and key.vk is not None:
            char = macos_base_char(key.vk)
            if char:
                return pynkeyboard.KeyCode.from_char(char.lower())
        return super().canonical(key)

    def _on_press(self, key, injected):
        if not injected:
            self._pressed.add(self.canonical(key))
        super()._on_press(key, injected)
        if self._hold_keys and not injected:
            self._update_hold()

    def _on_release(self, key, injected):
        if not injected:
            self._pressed.discard(self.canonical(key))
        super()._on_release(key, injected)
        if self._hold_keys and not injected:
            self._update_hold()

    def _update_hold(self):
        holding = self._hold_keys <= self._pressed
        if holding != self._holding:
            self._holding = holding
            self._on_hold(holding)
