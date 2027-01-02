"""What the harness actually checks.

Each scenario is a generator taking a Board. It yields between steps, and
every yield gives Tk a tick to lay out whatever the last step changed.
Add one by writing the function and listing it in SCENARIOS.
"""

import json
import socket
import sys
import threading

import customtkinter as ctk

from soundboard import remote


def _labelled(widget, fallback):
    """A widget's own text if it has some, so a failure names the button
    the reader can see rather than a class and an address."""
    try:
        text = widget.cget("text")
    except Exception:
        text = None
    return f"{fallback} {text!r}" if text else fallback


def _descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from _descendants(child)


def board_opens(board):
    """The first thing anyone sees: a board with its sounds on it.

    Covers the case where the rows exist, are mapped, are the right
    height and are one pixel wide, which looks exactly like an empty
    board and is invisible to any check that only asks whether a widget
    is mapped.
    """
    board.shot("board-opens")
    board.expect_visible(board.list_frame, "sound list")
    board.expect_drawn(board.list_frame, "the sound list at startup")
    board.expect_rows_full_width()
    board.check(
        len(board.rows_on_screen) > 0,
        "the scroller built no rows at all for a board that has sounds")
    # Nothing on a board that never asked for it should be listening on
    # a socket.
    board.check(
        board.app.remote_server is None,
        "the remote control was listening on a board that never switched it on")
    yield


def nothing_is_clipped(board):
    """Every control on the board tab got at least the width it asked
    for, and every control that was added to a wrapping row is actually
    on screen.

    The second half is not redundant. expect_fits has to skip unmapped
    widgets - a hidden widget's size is not a layout fact - so a control
    that was never laid out at all passes it silently, which is exactly
    how a row that had lost four of its five controls came back clean.
    """
    # Through the package, the way the app imports it: imported as a
    # bare module it is a second, unrelated class object and every
    # isinstance below is quietly False.
    from soundboard.flow_row import FlowRow

    board.shot("clipping")
    for widget in _descendants(board.board_tab):
        if isinstance(widget, (ctk.CTkButton, ctk.CTkLabel)):
            board.expect_fits(widget, _labelled(widget, type(widget).__name__))
        if isinstance(widget, FlowRow):
            missing = [_labelled(child, type(child).__name__)
                       for child, _, _ in widget._items
                       if not child.winfo_ismapped()]
            board.check(
                not missing,
                f"a control row left {len(missing)} of {len(widget._items)} "
                f"of its controls unplaced: {', '.join(missing)}")
    yield


def settings_button(board):
    """The board's Settings button opens the settings tab.

    It used to open the panel inline above the list, which unmapped the
    board underneath it (#150). Whatever it does, the board has to be
    intact when you come back to it.
    """
    before = board.snapshot()
    board.shot("board-before-settings")
    yield

    board.click_settings()
    yield
    board.shot("settings-opened")
    board.check(board.app.tabview.get() == "Settings",
                "the Settings button did not open the settings")
    board.expect_visible(board.app.settings_panel, "settings panel")
    yield

    board.open_tab("Soundboard")
    yield
    board.shot("board-after-settings")
    board.expect_hidden(board.app.settings_panel, "settings panel")
    board.expect_visible(board.list_frame, "sound list")
    board.expect_rows_full_width()
    board.expect_drawn(board.list_frame, "the sound list, back from the settings")
    for widget in board.widgets_below_settings():
        board.expect_visible(widget, f"{type(widget).__name__} on the board")
    board.expect_restored(before, "a trip to the settings and back")
    yield


def settings_tab_round_trip(board):
    """The panel's other home. Leaving the tab and coming back has to
    leave the board exactly as it was."""
    before = board.snapshot()
    yield

    board.open_tab("Settings")
    yield
    board.shot("settings-tab")
    board.expect_visible(board.app.settings_panel, "settings panel on its own tab")
    yield

    board.open_tab("Soundboard")
    yield
    board.shot("back-on-board")
    board.expect_visible(board.list_frame, "sound list")
    board.expect_rows_full_width()
    board.expect_drawn(board.list_frame, "the sound list after a tab round trip")
    board.expect_restored(before, "a round trip through the Settings tab")
    yield


def search_and_clear(board):
    """Filtering rebuilds the slice on screen, which is the other path
    that sets the list's shape."""
    before = board.snapshot()
    yield

    board.search("air")
    yield
    board.shot("searched")
    board.expect_visible(board.list_frame, "sound list while searching")
    board.expect_rows_full_width()
    yield

    board.search("")
    yield
    board.shot("search-cleared")
    board.expect_rows_full_width()
    board.expect_restored(before, "clearing the search box")
    yield


def organising_the_board(board):
    """Favourites, sorting, categories and play counts.

    The board is addressed by profile index throughout - what a row
    plays must not depend on where the sort happens to have put it - so
    each step checks the order on screen and then that the right sound
    is still behind the right row.
    """
    app = board.app
    names = lambda: [s["name"] for _, s in app._visible]
    started = names()
    board.check(started == [s["name"] for s in app.sounds],
                f"the board did not open in its own order: {started}")
    yield

    # A favourite leads, whatever else is going on.
    app.set_favourite(app.sounds.index(
        next(s for s in app.sounds if s["name"] == "Vine Boom")), True)
    yield
    board.check(names()[0] == "Vine Boom",
                f"a favourite did not come first: {names()}")
    board.shot("organise-favourite")
    yield

    # Sorting by name keeps the favourite at the top and orders the rest.
    app._on_sort_change("Name")
    yield
    rest = names()[1:]
    board.check(rest == sorted(rest),
                f"sorting by name did not order the rest: {rest}")
    board.check(names()[0] == "Vine Boom",
                f"the favourite stopped leading under a sort: {names()}")
    yield

    # A row still plays the sound it shows, not the one at its index.
    first_index, first_sound = app._visible[0]
    board.check(app.sounds[first_index] is first_sound,
                "a sorted row points at a different sound than it shows")
    yield

    # A category narrows the board to itself.
    app._on_sort_change("My order")
    for name in ("Airhorn", "Applause"):
        app.set_category(app.sounds.index(
            next(s for s in app.sounds if s["name"] == name)), "Stingers")
    yield
    board.check(sorted(board.app.categories()) == ["Stingers"],
                f"the categories in use are wrong: {app.categories()}")
    app._on_category_filter("Stingers")
    yield
    board.check(sorted(names()) == ["Airhorn", "Applause"],
                f"the category filter showed {names()}")
    board.expect_rows_full_width()
    board.shot("organise-category")
    yield

    app._on_category_filter("All")
    yield
    board.check(len(names()) == len(app.sounds),
                f"clearing the filter left {len(names())} of {len(app.sounds)}")
    yield

    # Playing counts, and the count survives a rebuild of the list.
    target = next(s for s in app.sounds if s["name"] == "Boing")
    before = int(target.get("plays") or 0)
    app.play_sound(target)
    yield
    board.check(int(target.get("plays") or 0) == before + 1,
                f"playing did not count: {before} -> {target.get('plays')}")
    board.check(target.get("last_played"), "playing did not record a time")
    yield

    # Most played puts it first, behind the favourite.
    app._on_sort_change("Most played")
    yield
    board.check(names()[1] == "Boing",
                f"most played did not lead after the favourite: {names()}")
    board.shot("organise-sorted")
    yield


def colours_and_defaults(board):
    """A sound's colour reaches the grid, and a board that has never
    been organised looks exactly as it did before any of this."""
    app = board.app
    for sound in app.sounds:
        board.check(sound.get("plays") == 0 and not sound.get("favourite")
                    and sound.get("category") is None,
                    f"{sound['name']} did not default to unorganised")
    board.check(app.config["sound_sort"] == "custom",
                "a new board did not default to its own order")
    yield

    app._on_view_change("Grid")
    yield
    board.expect_drawn(board.list_frame, "the grid")
    board.shot("organise-grid-plain")
    yield

    from soundboard.theme import TILE_COLOURS
    for name, colour in zip(["Airhorn", "Applause", "Boing"], TILE_COLOURS):
        app.set_colour(app.sounds.index(
            next(s for s in app.sounds if s["name"] == name)), colour)
    yield
    board.expect_drawn(board.list_frame, "the grid with coloured tiles")
    board.shot("organise-grid-coloured")
    # An unknown colour must not break a tile - a board from a newer
    # version can carry one.
    app.set_colour(0, "Chartreuse")
    yield
    board.expect_drawn(board.list_frame, "the grid with an unknown colour")
    yield


def _free_port():
    """A port nothing is on, picked in this subprocess so two scenarios
    running one after another cannot collide."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _ask(port, replies, name, payload, raw=None):
    """Send one command from a worker thread.

    Not from this one: the scenario runs on the Tk thread, and the
    command needs that same thread to answer it - sending from here
    would wait for a reply that cannot arrive until we stop waiting.
    """
    def work():
        try:
            if raw is not None:
                with socket.create_connection((remote.HOST, port), 5) as sock:
                    sock.sendall(raw)
                    with sock.makefile("rb") as stream:
                        line = stream.readline(remote.MAX_LINE)
                replies[name] = json.loads(line.decode())
            else:
                replies[name] = remote.send(payload, port)
        except Exception as problem:
            replies[name] = {"ok": False, "error": f"{type(problem).__name__}: {problem}"}
    threading.Thread(target=work, daemon=True).start()


def _settled(replies, name, tries=10):
    """Tick until the reply lands, rather than for a fixed time."""
    for _ in range(tries):
        if name in replies:
            return
        yield


def remote_control(board):
    """The local control channel: a second process drives the board.

    Everything here goes over a real socket from a real second thread,
    because that is the part that cannot be checked by calling the
    methods directly - the commands arrive where Tk may not be touched
    and have to be handed over to the thread that owns the window.
    """
    app = board.app
    port = app.config["remote_port"]
    replies = {}

    def call(name, payload=None, raw=None):
        _ask(port, replies, name, payload, raw)

    board.check(app.remote_server is not None,
                "the remote control did not start although it was switched on")
    if app.remote_server is None:
        return
    # The one property that cannot be allowed to regress: bound to
    # loopback, never to every interface on the machine.
    address = app.remote_server._socket.getsockname()[0]
    board.check(address == "127.0.0.1",
                f"the control channel is listening on {address}, not loopback")

    # Every command has to run on the thread that owns the window, not
    # on the socket thread it arrived on. This is asserted rather than
    # inferred: with the marshalling taken out, the whole of the rest of
    # this scenario still passes - Tk here answers a call from another
    # thread often enough that nothing visibly breaks, which is what
    # makes that class of bug so quiet.
    threads = []
    answer_command = app._run_remote

    def watched(payload):
        threads.append(threading.current_thread() is threading.main_thread())
        return answer_command(payload)

    app._run_remote = watched
    yield

    call("ping", {"command": "ping"})
    yield from _settled(replies, "ping")
    board.check(replies["ping"].get("ok") and replies["ping"].get("version"),
                f"ping did not answer: {replies['ping']}")
    board.check(threads and all(threads),
                "a command ran on the socket thread instead of the Tk thread")
    yield

    call("sounds", {"command": "sounds"})
    yield from _settled(replies, "sounds")
    listed = [entry["name"] for entry in replies["sounds"].get("sounds", [])]
    board.check(listed == [s["name"] for s in app.sounds],
                f"the board it listed is not the board: {listed}")
    yield

    # Playing by name, checked through the app's own count rather than
    # through the audio device, which a test machine may not have.
    airhorn = app.sounds[0]
    before = int(airhorn.get("plays") or 0)
    call("play", {"command": "play", "sound": "airhorn"})  # case does not matter
    yield from _settled(replies, "play")
    board.check(replies["play"].get("ok") and replies["play"].get("index") == 0,
                f"play by name failed: {replies['play']}")
    board.check(int(airhorn.get("plays") or 0) == before + 1,
                "a remote play did not go through the board's own play path")
    board.shot("remote-played")
    yield

    # Two sounds of one name is an error that says what to do, not a
    # guess at which of them was meant.
    app.sounds[1]["name"] = "Airhorn"
    app._refresh_sound_list()
    yield
    call("ambiguous", {"command": "play", "sound": "Airhorn"})
    yield from _settled(replies, "ambiguous")
    message = replies["ambiguous"].get("error", "")
    board.check(not replies["ambiguous"].get("ok") and "index" in message,
                f"an ambiguous name was not refused: {replies['ambiguous']}")
    yield

    # ... and the index still works, which is the way out the error names.
    call("by_index", {"command": "play", "index": 1})
    yield from _settled(replies, "by_index")
    board.check(replies["by_index"].get("ok") and replies["by_index"]["index"] == 1,
                f"play by index failed: {replies['by_index']}")
    board.check(int(app.sounds[1].get("plays") or 0) == 1,
                "play by index played something else")
    yield

    # An index that is not on the board, and a command that does not
    # exist: both answered, neither fatal.
    call("missing", {"command": "play", "index": 99})
    yield from _settled(replies, "missing")
    board.check(not replies["missing"].get("ok"),
                f"index 99 was accepted: {replies['missing']}")
    call("nonsense", {"command": "explode"})
    yield from _settled(replies, "nonsense")
    board.check(not replies["nonsense"].get("ok"),
                f"an unknown command was accepted: {replies['nonsense']}")
    call("garbage", raw=b"not json at all\n")
    yield from _settled(replies, "garbage")
    board.check(not replies["garbage"].get("ok"),
                f"a line that is not JSON was accepted: {replies['garbage']}")
    yield

    # A volume set from outside has to move the slider too, or the
    # window shows a setting the board is not using.
    call("volume", {"command": "volume", "value": 55})
    yield from _settled(replies, "volume")
    slider = app._volume_rows["sound_volume"][0]
    board.check(app.config["sound_volume"] == 55 and int(slider.get()) == 55,
                f"volume: config {app.config['sound_volume']}, slider {slider.get()}")
    yield

    # Switching profile from outside is the same switch the menu makes.
    app.config["profiles"].append({"name": "Second", "sounds": []})
    call("profile", {"command": "profile", "name": "Second"})
    yield from _settled(replies, "profile")
    board.check(app.config["active_profile"] == "Second",
                f"the profile did not switch: {replies['profile']}")
    board.check(app.profile_var.get() == "Second",
                "the profile menu still shows the old profile")
    board.shot("remote-profile")
    yield

    call("back", {"command": "profile", "name": "Default"})
    yield from _settled(replies, "back")
    board.check(app.config["active_profile"] == "Default",
                "the profile did not switch back")
    yield

    # Stop everything, then ask what is playing.
    call("stop_all", {"command": "stop_all"})
    yield from _settled(replies, "stop_all")
    call("status", {"command": "status"})
    yield from _settled(replies, "status")
    status = replies["status"]
    board.check(status.get("ok") and status.get("profile") == "Default"
                and status.get("volume") == 55 and status.get("playing") == [],
                f"status is wrong after a stop: {status}")
    yield

    # Moving the port moves a channel that is already running, rather
    # than saving a number that only means anything at the next start.
    moved = _free_port()
    app.remote_port_entry.delete(0, "end")
    app.remote_port_entry.insert(0, str(moved))
    app._on_remote_port()
    yield
    call("old_port", {"command": "ping"})
    yield from _settled(replies, "old_port")
    board.check(not replies["old_port"].get("ok"),
                f"the old port is still answering: {replies['old_port']}")
    port = moved
    call("new_port", {"command": "ping"})
    yield from _settled(replies, "new_port")
    board.check(replies["new_port"].get("ok"),
                f"the channel did not move to {moved}: {replies['new_port']}")
    yield

    # And the switch in Settings is what stops it listening, which is
    # the only way anyone will ever turn this off.
    app.remote_checkbox.deselect()
    app._on_toggle_remote()
    yield
    board.check(app.remote_server is None and not app.config["remote_control"],
                "switching the remote control off left it running")
    call("after_stop", {"command": "ping"})
    yield from _settled(replies, "after_stop")
    board.check(not replies["after_stop"].get("ok"),
                f"the channel answered after it was stopped: {replies['after_stop']}")
    board.check(all(threads),
                f"{threads.count(False)} of {len(threads)} commands ran off "
                f"the Tk thread")
    yield


remote_control.settings = {"remote_control": True, "remote_port": _free_port()}


# Wide enough that both control rows fit on one line, which is the
# layout that a row failing to place its children hides in: when the row
# wraps, a second <Configure> arrives and lays out whatever was missing.
nothing_is_clipped.geometry = "1000x760+40+40"

def _menu_entry(board, open_menu, label):
    """Open a sound's menu the way a right-click does and invoke one of
    its entries. tk_popup is swapped for a recorder, so no menu is ever
    posted for the harness to have to dismiss."""
    import tkinter as tk
    posted = []
    real = tk.Menu.tk_popup
    tk.Menu.tk_popup = lambda menu, *a, **k: posted.append(menu)
    try:
        open_menu()
    finally:
        tk.Menu.tk_popup = real
    if not posted:
        board.fail("the sound menu did not open")
        return False
    menu = posted[-1]
    entries = {menu.entrycget(i, "label"): i for i in range(menu.index("end") + 1)
               if menu.type(i) not in ("separator", "tearoff")}
    if label not in entries:
        board.fail(f"the sound menu has no {label!r}: {list(entries)}")
        return False
    menu.invoke(entries[label])
    return True


def preview_sound(board):
    """Preview, from a row and from a tile, plays to the monitor alone.

    The runner has no sound card, so both streams are stand-ins: all the
    engine checks when it queues a clip is whether each one exists.
    Nothing mixes, so a clip stays queued until it is stopped.
    """
    import time
    import types
    from soundboard.sound_list import PREVIEW_KEY
    app = board.app
    anchor = types.SimpleNamespace(x_root=0, y_root=0)  # where a right-click landed
    engine = app.audio_engine
    # The device watchdog reads .active once a second.
    engine.output_stream = types.SimpleNamespace(active=True)
    engine.monitor_stream = types.SimpleNamespace(active=True)
    try:
        for view in ("List", "Grid"):
            app._on_view_change(view)
            yield
            target = app.sounds[1]
            plays = int(target.get("plays") or 0)
            opened = _menu_entry(
                board, lambda: app._show_sound_menu(anchor, 1, from_tile=view == "Grid"),
                "Preview")
            yield
            if not opened:
                return
            deadline = time.monotonic() + 5
            while PREVIEW_KEY not in engine.active_keys() and time.monotonic() < deadline:
                yield
            board.check(PREVIEW_KEY in engine.active_keys(),
                        f"{view}: Preview did not reach the monitor")
            board.check(not any(s.key == PREVIEW_KEY for s in engine._active_sounds),
                        f"{view}: Preview went down the cable")
            board.check(app._sound_key(target) not in engine.active_keys(),
                        f"{view}: a preview showed the row as playing")
            board.check(int(target.get("plays") or 0) == plays,
                        f"{view}: a preview counted as a play")
            _menu_entry(board, lambda: app._show_sound_menu(anchor, 1), "Stop preview")
            yield
            board.check(PREVIEW_KEY not in engine.active_keys(),
                        f"{view}: Stop preview left it playing")
    finally:
        engine.stop_all()
        engine.output_stream = engine.monitor_stream = None


def monitor_volume(board):
    """The monitor has its own volume: the slider reaches the engine, and
    a clip is as loud on the monitor as that says, whatever the
    soundboard volume is. A board from before the setting starts it at
    the soundboard volume, which is what it played at until now.

    The streams are stand-ins, as in preview_sound; the two callbacks are
    called by hand, which is what a sound card would do with them.
    """
    import types
    import numpy as np
    app = board.app
    engine = app.audio_engine
    board.check(app.config["monitor_volume"] == 40,
                f"an older board's monitor started at {app.config['monitor_volume']}%, "
                "not at its soundboard volume of 40%")
    board.check(abs(engine.monitor_gain - 0.4) < 1e-6,
                f"the engine's monitor gain at startup is {engine.monitor_gain}")
    board.open_tab("Settings")
    yield
    board.expect_visible(app._volume_rows["monitor_volume"][0], "the monitor volume slider")
    board.shot("monitor-volume")
    yield

    app.set_volume_percent("sound_volume", 20)
    app.set_volume_percent("monitor_volume", 80)
    board.check(abs(engine.monitor_gain - 0.8) < 1e-6 and abs(engine.sound_gain - 0.2) < 1e-6,
                f"sliders reached the engine as sound {engine.sound_gain}, "
                f"monitor {engine.monitor_gain}")
    yield

    engine.output_stream = types.SimpleNamespace(active=True)
    engine.monitor_stream = types.SimpleNamespace(active=True)
    try:
        frames = 256
        clip = np.full((frames * 4, 2), 0.5, dtype=np.float32)
        engine.play_data(clip, 48000, key="monitor-volume-test")
        out = np.zeros((frames, engine.output_channels), dtype=np.float32)
        monitor = np.zeros((frames, engine.monitor_channels), dtype=np.float32)
        engine._on_output(out, frames, None, None)
        engine._on_monitor_output(monitor, frames, None, None)
        # The mic is silent on a runner with no input, so the cable
        # carries the clip alone.
        board.check(abs(float(out[-1, 0]) - 0.5 * 0.2) < 1e-3,
                    f"the cable got {float(out[-1, 0]):.3f}, not the clip at the soundboard volume")
        board.check(abs(float(monitor[-1, 0]) - 0.5 * 0.8) < 1e-3,
                    f"the monitor got {float(monitor[-1, 0]):.3f}, not the clip at the monitor volume")
    finally:
        engine.stop_all()
        engine.output_stream = engine.monitor_stream = None
    yield


monitor_volume.settings = {"sound_volume": 40}


def monitor_device_choice(board):
    """The monitor device picker: what it offers, which index it hands
    the engine, and what it says when the choice leaves nowhere to
    preview on.

    The runner has no sound card, so the device list is stood in for -
    what is under test is the choice, not PortAudio. query_devices is
    answered for the stand-in indices too, because the warnings walk
    the real device table on the way past.
    """
    import sounddevice as sd

    from soundboard.devices import SYSTEM_DEFAULT_LABEL

    app = board.app
    real_query = sd.query_devices

    def answered(device=None, **rest):
        try:
            return real_query(device, **rest)
        except Exception:
            return {"name": "Stand-in", "hostapi": 0,
                    "max_output_channels": 2, "max_input_channels": 0}

    sd.query_devices = answered
    board.open_tab("Settings")  # where the picker lives
    app.output_devices = [(None, "(none)"), (7, "Headphones"), (8, "Cable Input")]
    app.config["output_device"] = "Cable Input"
    app._system_default_device = lambda output: 7
    try:
        app._refresh_device_menus()
        yield

        offered = list(app.preview_menu.cget("values"))
        board.check(offered == [SYSTEM_DEFAULT_LABEL, "Headphones", "Cable Input"],
                    f"the monitor picker offers {offered}")
        board.expect_visible(app.preview_menu, "the monitor device picker")
        board.expect_fits(app.preview_menu, "the monitor device picker")
        board.shot("monitor-device")

        # Nothing chosen is the system default, which is what the monitor
        # was before it could be chosen at all.
        app.config["preview_device"] = None
        board.check(app._monitor_device(8) == 7,
                    "with no device chosen the monitor left the system default")
        board.check(app._monitor_device(7) is None,
                    "the monitor opened the output device a second time")
        yield

        # A chosen device is the one the engine is given...
        app.config["preview_device"] = "Headphones"
        board.check(app._monitor_device(8) == 7,
                    f"the chosen monitor device was not used: {app._monitor_device(8)}")
        # ... unless it is the output, where there is nothing to hear
        # separately and a preview would go down the cable.
        app.config["preview_device"] = "Cable Input"
        board.check(app._monitor_device(8) is None,
                    "the monitor and the output were opened on one device")
        app._update_device_warnings()
        yield
        said = app.loop_warning.cget("text")
        board.check("nowhere separate to preview" in said,
                    f"the clash was not reported: {said!r}")

        # Unplugged headphones fall back to the system default rather
        # than leaving the board with no monitor at all.
        app.config["preview_device"] = "Studio Cans"
        board.check(app._monitor_device(8) == 7,
                    "an unplugged monitor device took the monitor away")
        app._update_device_warnings()
        yield
        said = app.loop_warning.cget("text")
        board.check("aren't connected" in said,
                    f"an unplugged monitor device was not reported: {said!r}")
        board.shot("monitor-device-warning")

        # The picker writes what it was set to, and shows it afterwards.
        # Restarting the streams on a stand-in index fails and says so,
        # which is the dialog this drains rather than the thing tested.
        before = len(board.dialogs)
        # The dropdown's own callback, which is what a click runs: it
        # sets the variable and then calls the command.
        app.preview_menu._dropdown_callback("Headphones")
        yield
        board.check(app.config["preview_device"] == "Headphones",
                    f"the choice was not saved: {app.config.get('preview_device')}")
        board.check(app.preview_var.get() == "Headphones",
                    f"the picker shows {app.preview_var.get()!r}")
        # The device failure has to arrive as a dialog: the line that
        # reports it used to raise a TypeError instead.
        board.check(len(board.dialogs) > before,
                    "a monitor device that will not open was not reported")
        app.preview_menu._dropdown_callback(SYSTEM_DEFAULT_LABEL)
        yield
        board.check(app.config["preview_device"] is None,
                    "the system default was saved as a device name")
        yield
    finally:
        sd.query_devices = real_query


class _SentKeys:
    """Stands in for pynput's Controller, so a run records the keys the
    app sends instead of typing them into whatever window has focus."""

    def __init__(self):
        self.events = []

    def press(self, key):
        self.events.append(("down", str(key)))

    def release(self, key):
        self.events.append(("up", str(key)))

    @property
    def held(self):
        """Whether the last thing we saw was the key going down."""
        return bool(self.events) and self.events[-1][0] == "down"


def auto_push_to_talk(board):
    """The chat app's talk key: the settings row it is set from, and the
    poll that holds the key while something is going down the cable.

    The keys are recorded rather than sent - a scenario that really
    pressed F13 would press it into whatever window is in front - so what
    this proves is the wiring: that the board's own poll opens and closes
    the channel against what the engine is playing, and that "Stop all"
    does not wait out the tail.
    """
    app = board.app
    sent = _SentKeys()
    app.auto_ptt._controller = sent
    # The engine has no output device on a machine with no sound card, so
    # what it is playing is stood in for. What is under test is the poll
    # that reads it, not the mixer.
    playing = [False]
    app.audio_engine.cable_playing = lambda: playing[0]

    board.open_tab("Settings")
    yield
    board.shot("auto-ptt-settings")
    board.expect_visible(app.auto_ptt_checkbox, "the chat app talk key checkbox")
    board.expect_visible(app.auto_ptt_hotkey_button, "the chat app talk key button")
    board.expect_fits(app.auto_ptt_hotkey_button, "the chat app talk key button")
    board.check(app.config["auto_ptt_hotkey"] in app.auto_ptt_hotkey_button.cget("text"),
                f"the button does not name the key: "
                f"{app.auto_ptt_hotkey_button.cget('text')!r}")
    board.check(bool(app.auto_ptt_status.cget("text")),
                "the row says nothing about what it will do")
    # Five controls do not fit across the panel at this width, so the row
    # wraps them. A control that was never placed is invisible and passes
    # every check that only asks about the ones that were.
    from soundboard.flow_row import FlowRow
    row = app.auto_ptt_checkbox.master
    board.check(isinstance(row, FlowRow), "the talk key controls are not in a flow row")
    unplaced = [child for child, _, _ in row._items if not child.winfo_ismapped()]
    board.check(not unplaced,
                f"{len(unplaced)} of {len(row._items)} talk key controls were "
                f"never placed")
    # The row was added above Appearance, which is the last thing in the
    # panel: a panel that has outgrown its tab loses the bottom of itself.
    board.expect_visible(app.appearance_switch, "the Appearance row under it")
    yield

    playing[0] = True
    yield
    board.check(sent.held,
                f"the talk key was not held for a playing clip: {sent.events}")
    board.check(len(sent.events) == 1,
                f"the key was pressed more than once: {sent.events}")
    yield
    board.check(len(sent.events) == 1,
                f"the poll pressed the key again while it was held: {sent.events}")

    playing[0] = False
    yield
    board.check(not sent.held,
                f"the talk key was never released: {sent.events}")

    # Stop all closes the channel at once rather than after the tail.
    playing[0] = True
    yield
    board.check(sent.held, f"the key was not held again: {sent.events}")
    app.stop_all_sounds()
    board.check(not sent.held,
                f"'Stop all' left the talk key down: {sent.events}")
    yield

    # And switching it off lets go of anything held.
    playing[0] = True
    yield
    board.check(sent.held, f"the key was not held a third time: {sent.events}")
    app.auto_ptt_checkbox.deselect()
    app._on_toggle_auto_ptt()
    board.check(not sent.held,
                f"switching it off left the talk key down: {sent.events}")
    playing[0] = False
    yield


# The window's own minimum, where a settings panel that has grown too
# tall for its tab shows it first.
auto_push_to_talk.geometry = "640x480+60+60"
# Switched on before the window opens: the settings row is built from the
# file, and nothing in the app can turn this on from inside a scenario.
auto_push_to_talk.settings = {
    "auto_ptt": True, "auto_ptt_hotkey": "<f13>",
    # No lead, so nothing here waits on one; a short tail, so the release
    # lands inside a tick.
    "auto_ptt_lead": 0.0, "auto_ptt_tail": 0.1,
}


def live_voices(board):
    """The voice menu, the key that switches to a voice, and hearing
    yourself."""
    app = board.app
    board.open_tab("Settings")
    yield
    app.settings_scroll._parent_canvas.yview_moveto(0.35)
    yield
    board.shot("live-voices")
    for widget in (app.voice_hotkey_button, app.hear_voice_checkbox, app.mic_effect_slider):
        board.expect_visible(widget, f"{type(widget).__name__} on the voice row")
        right = widget.winfo_rootx() + widget.winfo_width()
        edge = app.settings_panel.winfo_rootx() + app.settings_panel.winfo_width()
        board.check(right <= edge, f"a voice control ends at {right}, past {edge}")
    board.check(app.config["voice_hotkeys"] == {"deep": "<ctrl>+<f9>", "none": "<ctrl>+<f8>"},
                f"the config kept bad voice keys: {app.config['voice_hotkeys']}")
    board.check(app.hotkey_listener is not None, "no hotkeys were registered")

    def press(name):
        app._toggle_voice_from_hotkey(name)

    press("deep")
    yield
    board.check(app.config["mic_effect"] == "deep", "the key did not switch to Deep")
    board.check(app.mic_effect_var.get() == "Deep", "the menu did not follow the key")
    board.check(app.audio_engine.mic_effects.name == "deep", "the engine did not follow the key")
    board.check(app.mic_effect_label.cget("text") == "-6st",
                f"Deep at 70% reads {app.mic_effect_label.cget('text')}")
    board.check("<f9>" in app.voice_hotkey_button.cget("text"),
                "the button does not show the chosen voice's key")
    press("deep")
    yield
    board.check(app.config["mic_effect"] == "none", "a second press did not go back to normal")
    board.check(app._hotkey_owner("<ctrl>+<f9>", skip=None) == "Deep voice",
                "a voice key is not seen as taken")
    from soundboard.audio_engine import MIC_EFFECTS
    board.check(app._hotkey_owner("<ctrl>+<f9>", skip=MIC_EFFECTS[1]) is None,
                "a voice's own key is refused to it")

    app.hear_voice_checkbox.select()
    app._on_toggle_hear_voice()
    yield
    board.shot("hear-yourself")
    board.expect_visible(app.hear_voice_status, "the note under Hear yourself")
    app.hear_voice_checkbox.deselect()
    app._on_toggle_hear_voice()
    yield
    board.expect_hidden(app.hear_voice_status, "the note under Hear yourself")


live_voices.geometry = "640x480+60+60"
live_voices.settings = {"voice_hotkeys": {"deep": "<ctrl>+<f9>", "none": "<ctrl>+<f8>",
                                          "high": 7, "radio": ""}}


class _FakeFreesound:
    """Freesound on a loopback port: one search answer, and one MP3 that
    is both the preview and what a result's link downloads."""

    LICENSE = "http://creativecommons.org/licenses/by/4.0/"

    def __init__(self):
        import io
        import numpy as np
        import soundfile as sf
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        buffer = io.BytesIO()
        tone = 0.2 * np.sin(np.arange(44100 * 2) / 20.0)
        sf.write(buffer, tone, 44100, format="MP3")
        mp3, seen = buffer.getvalue(), []

        class Handler(BaseHTTPRequestHandler):
            def do_HEAD(self):
                self._answer(False)

            def do_GET(self):
                self._answer(True)

            def _answer(self, body):
                seen.append((self.path, self.headers.get("Authorization")))
                status, kind, data = 200, "audio/mpeg", mp3
                if self.path.startswith("/search/"):
                    kind = "application/json"
                    if self.headers.get("Authorization") != "Token goodkey":
                        status, data = 401, b'{"detail": "Invalid token"}'
                    else:
                        data = json.dumps(fake.page("page=2" in self.path)).encode()
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                if body:
                    self.wfile.write(data)

            def log_message(self, *args):
                pass

        fake = self
        self.seen = seen
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def page(self, last):
        sounds = [{"id": n, "name": f"Door slam {n}.wav", "username": "someone",
                   "license": self.LICENSE, "duration": 2.0,
                   "url": f"{self.url}/sounds/{n}.mp3",
                   "previews": {"preview-lq-mp3": f"{self.url}/previews/{n}.mp3"}}
                  for n in (range(16, 18) if last else range(1, 16))]
        # A sound with no licence cannot be credited, so it is not offered.
        sounds.append({**sounds[0], "name": "Unlicensed", "license": None})
        return {"count": 17, "next": None if last else "more", "results": sounds}


def freesound_search(board):
    """Paste a key, search, preview, add, and keep the credit: on the
    row, through an edit, and through both export formats."""
    import os
    import tempfile
    import time
    import types
    from soundboard import board_file, bundle, config, editor_tab, freesound
    from soundboard.freesound_panel import FREESOUND_PREVIEW_KEY
    app, engine = board.app, board.app.audio_engine
    fake = _FakeFreesound()
    freesound.SEARCH_URL = fake.url + "/search/"

    def until(ready, label, seconds=20):
        deadline = time.monotonic() + seconds
        while not ready() and time.monotonic() < deadline:
            yield
        board.check(ready(), f"timed out waiting for {label}")

    status = lambda: app.freesound_status.cget("text")
    board.open_tab("Download")
    yield
    board.shot("freesound-no-key")
    board.expect_visible(app.freesound_key_entry, "the key entry on a board with no key")
    board.expect_hidden(app.freesound_entry, "the search box with no key")

    app.freesound_key_entry.insert(0, "badkey")
    app._save_freesound_key()
    yield
    board.expect_visible(app.freesound_entry, "the search box once there is a key")
    board.expect_hidden(app.freesound_key_entry, "the key entry once there is a key")
    app.freesound_entry.insert(0, "door slam")
    app._start_freesound_search()
    yield from until(lambda: "API key" in status(), "a refused key to be reported")

    app._show_freesound_key()
    app.freesound_key_entry.insert(0, " goodkey ")
    app._save_freesound_key()
    app._start_freesound_search()
    yield from until(lambda: app._freesound_rows, "search results")
    yield
    board.shot("freesound-results")
    board.check(len(app._freesound_rows) == 15,
                f"{len(app._freesound_rows)} results shown, expected the 15 with a licence")
    for widget in _descendants(app.freesound_results):
        if isinstance(widget, (ctk.CTkButton, ctk.CTkLabel)):
            board.expect_fits(widget, _labelled(widget, type(widget).__name__))
    shown = " ".join(_labelled(w, "") for w in _descendants(app._freesound_rows[0]["frame"])
                     if isinstance(w, ctk.CTkLabel))
    board.check("CC BY 4.0, by someone" in shown, f"a result does not show its licence: {shown}")
    app._turn_freesound_page(1)
    yield from until(lambda: len(app._freesound_rows) == 2, "the second page")
    board.check(app.freesound_next_button.cget("state") == "disabled",
                "the last page offers another one")
    app._turn_freesound_page(-1)
    yield from until(lambda: len(app._freesound_rows) == 15, "the first page again")

    row = app._freesound_rows[0]
    engine.output_stream = types.SimpleNamespace(active=True)
    engine.monitor_stream = types.SimpleNamespace(active=True)
    try:
        row["preview"].invoke()
        yield from until(lambda: FREESOUND_PREVIEW_KEY in engine.active_keys(), "the preview to play")
        board.check(not any(s.key == FREESOUND_PREVIEW_KEY for s in engine._active_sounds),
                    "a search preview went down the cable")
        row["preview"].invoke()
        yield
        board.check(FREESOUND_PREVIEW_KEY not in engine.active_keys(), "Stop left the preview playing")
        board.check(row["preview"].cget("text") == "Preview", "the button still says Stop")
    finally:
        engine.stop_all()
        engine.output_stream = engine.monitor_stream = None
    board.check(all(auth is None for path, auth in fake.seen if not path.startswith("/search/")),
                "the API key was sent with something other than a search")

    before = len(app.sounds)
    app.download_url_entry.insert(0, "https://example.com/typed")
    row["add"].invoke()
    board.check(not app._begin_download("https://example.com"), "two downloads ran at once")
    yield from until(lambda: len(app.sounds) > before, "the result to join the board", 40)
    board.check(row["add"].cget("text") == "Added", f"the row says {row['add'].cget('text')!r}")
    board.check(app.download_url_entry.get() == "https://example.com/typed",
                "adding a result cleared the link being typed")
    sound = app.sounds[-1]
    wanted = {"url": f"{fake.url}/sounds/1.mp3", "title": "Door slam 1",
              "author": "someone", "license": fake.LICENSE}
    board.check(sound["name"] == "Door slam 1", f"it joined the board as {sound['name']!r}")
    board.check(sound.get("source") == wanted, f"the credit kept is {sound.get('source')}")
    board.open_tab("Soundboard")
    app.search_entry.insert(0, "Door")
    app._on_search()
    yield
    board.shot("freesound-on-the-board")
    meta = app._row_pool[0]["meta"].cget("text")
    board.check("CC BY 4.0" in meta, f"the row does not show the licence: {meta}")
    anchor = types.SimpleNamespace(x_root=0, y_root=0)
    _menu_entry(board, lambda: app._show_sound_menu(anchor, len(app.sounds) - 1), "Credit...")
    credit = board.dialogs[-1][2] if board.dialogs else ""
    board.check(f'"Door slam 1" by someone ({wanted["url"]}), CC BY 4.0' in credit,
                f"Credit... said {credit!r}")
    with open(config.CONFIG_PATH) as handle:
        saved = json.load(handle)
    board.check(saved["profiles"][0]["sounds"][-1].get("source") == wanted,
                "the credit did not reach the config file")

    # An edit owes the same credit, but must not be shared as the link.
    app._load_editor_file(config.resolve_sound_path(sound["path"]), "Door slam 1")
    real = editor_tab.ctk.CTkInputDialog
    editor_tab.ctk.CTkInputDialog = lambda **k: types.SimpleNamespace(get_input=lambda: "slam edit")
    try:
        app._on_editor_save()
    finally:
        editor_tab.ctk.CTkInputDialog = real
    yield
    edit = app.sounds[-1]
    board.check(edit["name"] == "slam edit" and edit["source"]["license"] == fake.LICENSE
                and "url" not in edit["source"], f"an edit's credit is {edit.get('source')}")
    board.check((freesound.full_credit(edit["source"]) or "").endswith(", edited"),
                "an edit's credit does not say it was changed")

    data, skipped, _ = board_file.build([app.profile])
    shared = board_file.parse(board_file.dumps(data))[0]["sounds"]
    board.check([s["source"] for s in shared] == [wanted], f"a board file carried {shared}")
    board.check(("Default", "slam edit") in skipped, "a board file offered an edit as its original")
    pack = os.path.join(tempfile.mkdtemp(), "board.sbpack")
    bundle.write(pack, [app.profile], config.resolve_sound_path)
    packed = [s.get("source") for s in bundle.read(pack)[0]["sounds"]]
    board.check(packed[-2:] == [wanted, edit["source"]], f"a bundle carried {packed[-2:]}")
    fake.server.shutdown()


# Narrow, where a result's name and its buttons compete for the row.
freesound_search.geometry = "640x480+60+60"


def _x_input():
    """Key and button events the way a real device makes them, or None
    away from X11. pynput's own Controller will not do: the listener drops
    what it marks as injected."""
    if not sys.platform.startswith("linux"):
        return None
    from Xlib import X, XK, display
    from Xlib.ext import xtest
    connection = display.Display()

    def send(what, down=True):
        if isinstance(what, int):
            kind, detail = (X.ButtonPress if down else X.ButtonRelease), what
        else:
            kind = X.KeyPress if down else X.KeyRelease
            detail = connection.keysym_to_keycode(XK.string_to_keysym(what))
        xtest.fake_input(connection, kind, detail)
        connection.sync()
    return send


def board_hotkeys(board):
    """Mouse buttons as hotkeys, and the keys for the board itself: random,
    sound by number, next and previous profile."""
    from soundboard import dialogs
    from soundboard.hotkeys import is_valid_hotkey, uses_mouse

    app = board.app
    board.check(app.config["board_hotkeys"].keys() == {"random", "next_profile", "sound_2", "sound_9"},
                f"the config kept bad board keys: {app.config['board_hotkeys']}")
    for text in ("<mouse_back>", "<ctrl>+<alt>+<mouse_middle>", "<ctrl>+1", "<f9>"):
        board.check(is_valid_hotkey(text), f"{text} is refused")
    for text in ("", "a+<mouse_back>", "<mouse_left>", "+<mouse_back>", "<mouse_back>+a"):
        board.check(not is_valid_hotkey(text), f"{text!r} is accepted")
    board.check(app._hotkey_owner("<ctrl>+<mouse_forward>", skip=None) == "Sound 2",
                "a board key is not seen as taken")

    board.open_tab("Settings")
    yield
    app.settings_scroll._parent_canvas.yview_moveto(0.75)
    yield
    board.shot("board-keys")
    edge = app.settings_panel.winfo_rootx() + app.settings_panel.winfo_width()
    for widget in (*app.board_hotkey_buttons.values(), app.position_hotkey_button):
        board.expect_visible(widget, f"'{widget.cget('text')}'")
        board.expect_fits(widget, f"'{widget.cget('text')}'")
        right = widget.winfo_rootx() + widget.winfo_width()
        board.check(right <= edge, f"a board key button ends at {right}, past {edge}")

    played = []
    app.play_sound = lambda sound: played.append(sound["name"])
    app.play_position(2)
    board.check(played == ["Two"], f"sound 2 played {played}")
    app.play_position(3)
    app.play_position(9)
    board.check(played == ["Two"], "a switched off or missing position played something")
    app._transport_key = app._sound_key(app.sounds[0])
    played.clear()
    for _ in range(10):
        app.play_random()
    board.check(set(played) == {"Two"}, f"random repeated or played a disabled sound: {set(played)}")

    send = _x_input()
    if send is None:
        return
    listener = app.hotkey_listener
    played.clear()
    send(8), send(8, False)
    yield
    board.check(played == ["One"], f"the back button played {played}")
    send(9), send(9, False)
    yield
    board.check(played == ["One"], "Ctrl+forward fired without Ctrl")
    send("Control_L"), send(9), send(9, False), send(8), send(8, False)
    yield
    board.check(played == ["One", "Two"], f"with Ctrl held the buttons played {played}")

    # Ctrl stays down across two switches, and the key repeats while held.
    send("F7")
    yield
    send("F7"), send("F7")
    yield
    board.check(app.config["active_profile"] == "Second",
                f"a held key switched to {app.config['active_profile']}")
    send("F7", False), send("F7"), send("F7", False)
    yield
    board.check(app.config["active_profile"] == "Default",
                "the second press with Ctrl still held did nothing")
    board.check(app.hotkey_listener is listener, "switching restarted the listener")

    dialogs._open_boxes = 1
    send("F7"), send("F7", False)
    yield
    dialogs._open_boxes = 0
    board.check(app.config["active_profile"] == "Default",
                "the profile changed under an open message box")
    send("Control_L", False)

    # The recorder takes a button too, but not for the key we send.
    dialog = dialogs.HotkeyDialog(app.root, "Set hotkey", None)
    yield
    yield
    board.shot("recording")
    send(9), send(9, False)
    yield
    board.check(dialog.entry.get() == "<mouse_forward>",
                f"the recorder wrote {dialog.entry.get()!r}")
    board.check(dialog._mouse is None, "the recorder is still listening")
    dialog.destroy()
    dialog = dialogs.HotkeyDialog(app.root, "Talk key", None, mouse=False)
    yield
    board.check(dialog._mouse is None, "the talk key recorder listens to the mouse")
    dialog.destroy()
    board.check(uses_mouse("<ctrl>+<mouse_back>") and not uses_mouse("<ctrl>+1"),
                "uses_mouse is wrong")


board_hotkeys.geometry = "640x480+60+60"
board_hotkeys.settings = {
    "board_hotkeys": {"random": "<f6>", "next_profile": "<ctrl>+<f7>",
                      "sound_2": "<ctrl>+<mouse_forward>", "sound_9": "<f5>",
                      "prev_profile": 7, "sound_1": ""},
    "profiles": [
        {"name": "Default", "sounds": [
            {"name": "One", "path": "airhorn.wav", "hotkey": "<mouse_back>"},
            {"name": "Two", "path": "boing.wav"},
            {"name": "Off", "path": "laugh.wav", "enabled": False}]},
        {"name": "Second", "sounds": []},
        ],
}


def filters_hold_their_shape(board):
    """The filters against a plain sample-by-sample loop, fed in uneven
    blocks as the live mic is, and the two designs at known points."""
    import numpy as np
    from soundboard.filters import Filter, bandpass, highpass

    sections = [(0.9, -1.7, 0.85, 1.0, -1.8, 0.83), (1.2, 0.3, -0.2, 1.0, 0.4, 0.1)]
    data = np.random.default_rng(1).standard_normal((1500, 2))
    wanted = data.copy()
    for b0, b1, b2, _, a1, a2 in sections:
        one = two = np.zeros(2)
        for i, x in enumerate(wanted.copy()):
            wanted[i] = y = b0 * x + one
            one, two = b1 * x - a1 * y + two, b2 * x - a2 * y
    design, state, got = Filter(sections), None, []
    for block in np.split(data, [1, 128, 200, 1224]):
        out, state = design.run(block, state)
        got.append(out)
    error = np.abs(np.concatenate(got) - wanted).max()
    board.check(error < 1e-9, f"the filter is {error} away from the plain loop")

    rate = 48000
    impulse = np.zeros((rate, 1))
    impulse[0] = 1.0
    for name, design, points in (
            ("high-pass", highpass(80, rate), {80: -3.01, 1000: 0.0, 20: -24.1}),
            ("band-pass", bandpass(300, 3000, rate), {300: -3.01, 3000: -3.01, 950: 0.0})):
        levels = 20 * np.log10(np.abs(np.fft.rfft(design.run(impulse)[0][:, 0])))
        for hz, db in points.items():
            board.check(abs(levels[hz] - db) < 0.1,
                        f"the {name} is at {levels[hz]:.2f} dB at {hz} Hz, not {db}")
    yield


def settings_reach_the_bottom(board):
    """Every row of the settings panel can be scrolled into view (#170).

    The panel is taller than its tab at the default size and far taller
    at the window's minimum; packed straight into the tab, the rows past
    the bottom edge could not be reached at all.
    """
    app = board.app
    board.open_tab("Settings")
    yield
    rows = app.settings_panel.grid_slaves()
    last_row = max(int(w.grid_info()["row"]) for w in rows)
    last = [w for w in rows if int(w.grid_info()["row"]) == last_row]
    canvas = app.settings_scroll._parent_canvas
    canvas.yview_moveto(1.0)
    yield
    board.shot("settings-scrolled-to-bottom")
    view_bottom = canvas.winfo_rooty() + canvas.winfo_height()
    for widget in last:
        board.expect_visible(widget, f"{type(widget).__name__} on the last settings row")
        bottom = widget.winfo_rooty() + widget.winfo_height()
        board.check(
            bottom <= view_bottom,
            f"the last settings row ends at {bottom}, below the visible "
            f"bottom at {view_bottom}, even scrolled all the way down")
    yield


# The window's minimum, from main.py.
settings_reach_the_bottom.geometry = "640x480+60+60"


def removing_keeps_shared_files(board):
    """Removing a sound with "delete file" leaves a file that another
    profile still plays."""
    import os
    from soundboard import config, sound_list
    app = board.app
    yield
    app.config["profiles"].append(
        {"name": "Copy", "sounds": [dict(app.sounds[0])]})
    shared = os.path.join(config.SOUNDS_DIR, app.sounds[0]["path"])
    alone = os.path.join(config.SOUNDS_DIR, app.sounds[1]["path"])
    real = sound_list.ask_yes_no_cancel
    sound_list.ask_yes_no_cancel = lambda *a: True
    try:
        app.remove_sound(0)
        app.remove_sound(0)
    finally:
        sound_list.ask_yes_no_cancel = real
    yield
    board.check(os.path.exists(shared),
                "deleted a file another profile still plays")
    board.check(not os.path.exists(alone),
                "kept a file that nothing plays any more")


def redraw_keeps_scroll(board):
    """A rename or favourite leaves the list where it was scrolled to;
    a search starts at the top, and a shorter list is never scrolled past
    its end."""
    app = board.app
    canvas = app.list_frame.canvas
    yield
    app.sounds[:] = [dict(app.sounds[0], name="S%03d" % i) for i in range(60)]
    app._refresh_sound_list()
    yield
    canvas.yview_moveto(0.6)
    yield
    before = canvas.yview()[0]
    app.set_favourite(len(app.sounds) - 10, True)
    yield
    board.check(abs(canvas.yview()[0] - before) < 0.02,
                f"favouriting moved the list from {before:.2f} to {canvas.yview()[0]:.2f}")
    canvas.yview_moveto(1.0)
    yield
    del app.sounds[5:]
    app._refresh_sound_list()
    yield
    board.check(canvas.yview()[0] == 0.0, "a short list stayed scrolled past its end")
    board.check(board.rows_on_screen, "the short list came up empty")  # has items
    board.search("S0")
    yield
    board.check(canvas.yview()[0] == 0.0, "a search did not start at the top")


def small_fixes(board):
    """Play requests jump the preload queue, Stop all cancels a clip
    waiting on the talk key, a web page cannot drive the remote control,
    bad values in a shared file are dropped, and reports count sounds."""
    import socket
    from soundboard import board_file, bug_report, remote
    from soundboard.audio_engine import AudioEngine
    app = board.app

    engine = AudioEngine.__new__(AudioEngine)
    import itertools
    import queue
    engine._requests = queue.PriorityQueue()
    engine._request_order = itertools.count()
    engine.preload(["a", "b"])
    engine.play("c")
    order = [engine._requests.get()[2][0] for _ in range(3)]
    board.check(order == ["c", "a", "b"], f"requests ran as {order}")

    played = []
    app.auto_ptt.begin = lambda: 100
    app._start_with_ptt(lambda: played.append(1))
    app.stop_all_sounds()
    yield
    board.check(not played, "Stop all did not cancel the waiting clip")
    app._start_with_ptt(lambda: played.append(1))
    yield
    board.check(played == [1], "the clip never started")

    got = []
    server = remote.RemoteServer(lambda p: (got.append(p), {"ok": True})[1], port=_free_port())
    server.start()
    try:
        with socket.create_connection(("127.0.0.1", server.port), 5) as sock:
            sock.sendall(b'POST / HTTP/1.1\r\nHost: x\r\n\r\n{"command":"stop_all"}\n')
            yield
    finally:
        server.stop()
    board.check(not got, f"an HTTP request reached the board: {got}")

    cleaned = board_file.clean_values(
        {"name": 5, "volume": "loud", "loop": True, "fade_in": 1.5})
    board.check(cleaned == {"loop": True, "fade_in": 1.5}, f"kept {cleaned}")
    report = bug_report.environment(app.config)
    board.check(f"Sounds on board: {len(app.sounds)}" in report, report)


SCENARIOS = {
    "redraw_keeps_scroll": redraw_keeps_scroll,
    "small_fixes": small_fixes,
    "removing_keeps_shared_files": removing_keeps_shared_files,
    "board_opens": board_opens,
    "nothing_is_clipped": nothing_is_clipped,
    "settings_button": settings_button,
    "settings_tab_round_trip": settings_tab_round_trip,
    "search_and_clear": search_and_clear,
    "organising_the_board": organising_the_board,
    "colours_and_defaults": colours_and_defaults,
    "remote_control": remote_control,
    "preview_sound": preview_sound,
    "monitor_device_choice": monitor_device_choice,
    "monitor_volume": monitor_volume,
    "auto_push_to_talk": auto_push_to_talk,
    "live_voices": live_voices,
    "freesound_search": freesound_search,
    "board_hotkeys": board_hotkeys,
    "filters_hold_their_shape": filters_hold_their_shape,
    "settings_reach_the_bottom": settings_reach_the_bottom,
}
