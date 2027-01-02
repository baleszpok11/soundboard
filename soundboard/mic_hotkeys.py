"""Mic mute / push-to-talk controls and everything that assigns and
registers global hotkeys."""

import subprocess

import customtkinter as ctk

from .audio_engine import (
    DUCK_MIN_DB,
    DUCK_MUTE_DB,
    GATE_MAX_DB,
    GATE_MIN_DB,
    MIC_EFFECTS,
    PITCH_EFFECTS,
    REPLAY_S,
    duck_depth,
    pitch_semitones,
)
from .config import save_config
from .dialogs import HotkeyDialog, ask_yes_no, dialog_open, error, warn
from .flow_row import FlowRow
from .hotkeys import (
    MACOS_INPUT_MONITORING_URL,
    HotkeyListener,
    hotkey_keys,
    hotkey_permission_granted,
    is_valid_hotkey,
    pin_macos_keyboard_layout,
    request_hotkey_permission,
    uses_mouse,
)
from .ptt import HOLD, MAX_LEAD_S, MAX_TAIL_S, TAP, key_sending_granted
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
    COLOR_TEXT,
    COLOR_TEXT_DIM,
    font,
    wrap_to_width,
)

SOUND_POSITIONS = 10  # how many places on the board can have a key
# Keys for the board rather than for one sound, so they are the same in
# every profile. Config "board_hotkeys" maps the action to its key.
BOARD_ACTIONS = {
    "random": "Random sound",
    "next_profile": "Next profile",
    "prev_profile": "Previous profile",
    **{f"sound_{n}": f"Sound {n}" for n in range(1, SOUND_POSITIONS + 1)},
}
# Back from a label to the action itself: _hotkey_owner compares owners by
# identity.
_ACTION_FOR_LABEL = {label: action for action, label in BOARD_ACTIONS.items()}


class MicHotkeyMixin:
    """Mic state and hotkey registration. Expects `config`, `audio_engine`,
    `root` and `hotkey_listener` from Soundboard."""

    # -- mic controls ---------------------------------------------------

    def _build_mic_controls(self, frame, row):
        ctk.CTkLabel(frame, text="Mic:", text_color=COLOR_TEXT).grid(row=row, column=0, sticky="w", padx=8, pady=6)
        box = ctk.CTkFrame(frame, fg_color="transparent")
        box.grid(row=row, column=1, columnspan=2, sticky="ew", padx=8, pady=6)
        checkbox = dict(
            fg_color=COLOR_ORANGE, hover_color=COLOR_ORANGE_HOVER,
            checkmark_color=COLOR_ON_ACCENT, text_color=COLOR_TEXT,
        )
        button = dict(
            fg_color=COLOR_ROW, hover_color=COLOR_ROW_HOVER, text_color=COLOR_TEXT,
            border_width=1, border_color=COLOR_BORDER,
        )
        self.mute_checkbox = ctk.CTkCheckBox(box, text="Mute mic", command=self._on_toggle_mute, **checkbox)
        self.mute_checkbox.grid(row=0, column=0, sticky="w")
        self.mute_hotkey_button = ctk.CTkButton(box, text="", command=self.set_mute_hotkey, **button)
        self.mute_hotkey_button.grid(row=0, column=1, sticky="w", padx=8)
        self.ptt_checkbox = ctk.CTkCheckBox(box, text="Push to talk", command=self._on_toggle_ptt, **checkbox)
        self.ptt_checkbox.grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.ptt_hotkey_button = ctk.CTkButton(box, text="", command=self.set_ptt_hotkey, **button)
        self.ptt_hotkey_button.grid(row=1, column=1, sticky="w", padx=8, pady=(6, 0))
        self.replay_checkbox = ctk.CTkCheckBox(
            box, text=f"Keep the last {REPLAY_S} seconds", command=self._on_toggle_replay, **checkbox)
        self.replay_checkbox.grid(row=2, column=0, sticky="w", pady=(6, 0))
        self.replay_hotkey_button = ctk.CTkButton(
            box, text="", command=self.set_replay_hotkey, **button)
        self.replay_hotkey_button.grid(row=2, column=1, sticky="w", padx=8, pady=(6, 0))
        if self.config.get("replay_buffer", True):
            self.replay_checkbox.select()
        # Wraps, because the key and the switch do not fit beside the
        # slider at the window's minimum width.
        box.grid_columnconfigure(1, weight=1)
        effects = FlowRow(box, fg_color="transparent")
        effects.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        voice = ctk.CTkFrame(effects, fg_color="transparent")
        ctk.CTkLabel(voice, text="Voice:", text_color=COLOR_TEXT).pack(side="left")
        self.mic_effect_var = ctk.StringVar(value=self._mic_effect_label(self.config["mic_effect"]))
        ctk.CTkOptionMenu(
            voice, variable=self.mic_effect_var, width=120,
            values=[name.capitalize() for name in MIC_EFFECTS],
            command=self._on_mic_effect_change,
            fg_color=COLOR_ROW, text_color=COLOR_TEXT,
        ).pack(side="left", padx=(6, 0))
        self.mic_effect_slider = ctk.CTkSlider(
            voice, from_=0, to=100, number_of_steps=100, width=120,
            command=self._on_mic_effect_amount,
        )
        self.mic_effect_slider.set(self.config["mic_effect_amount"])
        self.mic_effect_slider.pack(side="left", padx=(8, 0))
        self.mic_effect_label = ctk.CTkLabel(
            voice, text=f"{self.config['mic_effect_amount']}%", width=42,
            font=font("small"), text_color=COLOR_TEXT_DIM,
        )
        self.mic_effect_label.pack(side="left")
        effects.add(voice)
        self.voice_hotkey_button = effects.add(ctk.CTkButton(
            effects, text="", command=self.set_voice_hotkey, **button))
        # Not saved: it is for checking a voice, and a mic that comes up
        # on the speakers at launch is feedback.
        self.hear_voice_checkbox = effects.add(ctk.CTkCheckBox(
            effects, text="Hear yourself", command=self._on_toggle_hear_voice, **checkbox))
        self.hear_voice_status = wrap_to_width(ctk.CTkLabel(
            box, text="", text_color=COLOR_TEXT_DIM, font=font("small"),
            justify="left", anchor="w"))
        self.hear_voice_status.grid(row=4, column=0, columnspan=2, sticky="ew")
        self.hear_voice_status.grid_remove()
        self._update_mic_effect_label()
        duck = ctk.CTkFrame(box, fg_color="transparent")
        duck.grid(row=5, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self.duck_checkbox = ctk.CTkCheckBox(
            duck, text="Duck under clips", command=self._on_toggle_duck, **checkbox)
        if self.config.get("duck_mic"):
            self.duck_checkbox.select()
        self.duck_checkbox.pack(side="left")
        self.duck_slider = ctk.CTkSlider(
            duck, from_=DUCK_MIN_DB, to=DUCK_MUTE_DB, width=120,
            number_of_steps=DUCK_MUTE_DB - DUCK_MIN_DB,
            command=self._on_duck_amount,
        )
        self.duck_slider.set(self.config.get("duck_amount", 12))
        self.duck_slider.pack(side="left", padx=(8, 0))
        self.duck_label = ctk.CTkLabel(
            duck, text="", width=52, font=font("small"), text_color=COLOR_TEXT_DIM)
        self.duck_label.pack(side="left")
        clean = ctk.CTkFrame(box, fg_color="transparent")
        clean.grid(row=6, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self.gate_checkbox = ctk.CTkCheckBox(
            clean, text="Noise gate", command=self._on_toggle_gate, **checkbox)
        if self.config.get("noise_gate"):
            self.gate_checkbox.select()
        self.gate_checkbox.pack(side="left")
        self.gate_slider = ctk.CTkSlider(
            clean, from_=GATE_MIN_DB, to=GATE_MAX_DB, width=120,
            number_of_steps=GATE_MAX_DB - GATE_MIN_DB,
            command=self._on_gate_threshold,
        )
        self.gate_slider.set(self.config.get("gate_threshold", -45))
        self.gate_slider.pack(side="left", padx=(8, 0))
        self.gate_label = ctk.CTkLabel(
            clean, text="", width=52, font=font("small"), text_color=COLOR_TEXT_DIM)
        self.gate_label.pack(side="left")
        self.highpass_checkbox = ctk.CTkCheckBox(
            clean, text="Cut rumble", command=self._on_toggle_highpass, **checkbox)
        if self.config.get("mic_highpass", True):
            self.highpass_checkbox.select()
        self.highpass_checkbox.pack(side="left", padx=(12, 0))

        self.mic_status = ctk.CTkLabel(box, text="", text_color=COLOR_TEXT_DIM, anchor="w")
        self.mic_status.grid(row=7, column=0, columnspan=2, sticky="w", pady=(4, 0))
        if self.config["mic_muted"]:
            self.mute_checkbox.select()
        if self.config["push_to_talk"]:
            self.ptt_checkbox.select()
        self._ptt_held = False
        self._update_mic_hotkey_buttons()
        self._update_mic_state()
        self._apply_mic_effect()
        self._apply_mic_cleanup()
        self._apply_replay_setting()
        self._apply_duck()

    @staticmethod
    def _mic_effect_label(name):
        return name.capitalize() if name in MIC_EFFECTS else "None"

    def _on_mic_effect_change(self, label):
        self.config["mic_effect"] = label.lower()
        save_config(self.config)
        self._update_mic_effect_label()
        self._apply_mic_effect()

    def set_voice_hotkey(self):
        """A key for the voice showing in the menu, None included."""
        name = self.config["mic_effect"]
        if name not in MIC_EFFECTS:
            name = "none"
        # The constant itself: _hotkey_owner compares owners by identity.
        owner = MIC_EFFECTS[MIC_EFFECTS.index(name)]
        keys = self.config["voice_hotkeys"]
        hotkey = self._ask_hotkey(
            f"{self._voice_title(name)} hotkey", keys.get(name), owner=owner)
        if hotkey is None:
            return
        if hotkey:
            keys[name] = hotkey
        else:
            keys.pop(name, None)
        save_config(self.config)
        self._update_mic_effect_label()
        self._apply_hotkeys()

    @staticmethod
    def _voice_title(name):
        return "Normal voice" if name == "none" else f"{name.capitalize()} voice"

    def _toggle_voice_from_hotkey(self, name):
        # Runs on the listener thread. Pressing the key of the voice
        # already on goes back to normal.
        def toggle():
            label = self._mic_effect_label(
                "none" if self.config["mic_effect"] == name else name)
            self.mic_effect_var.set(label)
            self._on_mic_effect_change(label)
        self.root.after(0, toggle)

    def _on_toggle_hear_voice(self):
        self.audio_engine.set_hear_voice(bool(self.hear_voice_checkbox.get()))
        self._update_hear_voice_status()

    def _update_hear_voice_status(self):
        if not self.audio_engine.hear_voice:
            self.hear_voice_status.grid_remove()
            return
        engine = self.audio_engine
        if None in (engine.input_stream, engine.output_stream, engine.monitor_stream):
            text, color = ("This needs a microphone, a virtual mic output and a separate "
                           "headphones device, all connected."), COLOR_ERROR
        else:
            text, color = ("Your voice plays on the headphones device a moment late, even "
                           "while muted. Wear headphones, or it will feed back."), COLOR_TEXT_DIM
        self.hear_voice_status.configure(text=text, text_color=color)
        self.hear_voice_status.grid()

    def _on_mic_effect_amount(self, value):
        self.config["mic_effect_amount"] = int(round(value))
        self._update_mic_effect_label()
        self._apply_mic_effect()
        self._save_config_soon()

    def _update_mic_effect_label(self):
        """The slider means something different for the pitch voices:
        semitones, rather than how much of the effect. The key button
        follows the chosen voice too."""
        amount = self.config["mic_effect_amount"]
        name = self.config.get("mic_effect")
        hotkey = self.config["voice_hotkeys"].get(name)
        self.voice_hotkey_button.configure(
            text=f"Voice key: {hotkey}" if hotkey else "Set voice key")
        if name in PITCH_EFFECTS:
            semitones = pitch_semitones(amount / 100, name)
            self.mic_effect_label.configure(text=f"{semitones:+.0f}st")
        else:
            self.mic_effect_label.configure(text=f"{amount}%")

    def _apply_mic_effect(self):
        """What the effect does reaches the output device, which is what
        other people hear. "Hear yourself" copies it to the monitor."""
        self.audio_engine.set_mic_effect(
            self.config["mic_effect"], self.config["mic_effect_amount"] / 100,
        )

    def _on_toggle_gate(self):
        self.config["noise_gate"] = bool(self.gate_checkbox.get())
        save_config(self.config)
        self._apply_mic_cleanup()

    def _on_gate_threshold(self, value):
        self.config["gate_threshold"] = int(round(value))
        self._apply_mic_cleanup()
        self._save_config_soon()

    def _on_toggle_highpass(self):
        self.config["mic_highpass"] = bool(self.highpass_checkbox.get())
        save_config(self.config)
        self._apply_mic_cleanup()

    def _apply_mic_cleanup(self):
        """The gate and the high-pass, which sit in front of the effect
        and reach the output device the same way it does."""
        threshold = self.config.get("gate_threshold", -45)
        self.gate_label.configure(text=f"{threshold} dB")
        self.audio_engine.set_mic_cleanup(
            self.config.get("noise_gate", False), threshold,
            self.config.get("mic_highpass", True),
        )

    def _on_toggle_duck(self):
        self.config["duck_mic"] = bool(self.duck_checkbox.get())
        save_config(self.config)
        self._apply_duck()

    def _on_duck_amount(self, value):
        self.config["duck_amount"] = int(round(value))
        self._apply_duck()
        self._save_config_soon()

    def _apply_duck(self):
        """Depth of 0 switches the ducker off entirely, so the callback
        leaves the mic block alone when this is unchecked."""
        amount = self.config.get("duck_amount", 12)
        self.duck_label.configure(
            text="Mute" if amount >= DUCK_MUTE_DB else f"-{amount} dB")
        self.audio_engine.set_duck(
            duck_depth(amount) if self.config.get("duck_mic") else 0.0)

    # -- keys for the board --------------------------------------------

    def _build_board_hotkeys(self, frame, row):
        ctk.CTkLabel(frame, text="Board keys:", text_color=COLOR_TEXT_DIM,
                     font=font("small_bold")).grid(
            row=row, column=0, sticky="w", padx=8, pady=6)
        controls = FlowRow(frame, fg_color="transparent")
        controls.grid(row=row, column=1, columnspan=2, sticky="ew", padx=8, pady=6)
        flat = dict(fg_color=COLOR_ROW, hover_color=COLOR_ROW_HOVER, text_color=COLOR_TEXT,
                    border_width=1, border_color=COLOR_BORDER)
        self.board_hotkey_buttons = {}
        for action in ("random", "next_profile", "prev_profile"):
            self.board_hotkey_buttons[action] = controls.add(ctk.CTkButton(
                controls, text="", command=lambda a=action: self.set_board_hotkey(a), **flat))
        # One item, so the menu and its button stay on the same line.
        position = ctk.CTkFrame(controls, fg_color="transparent")
        self.position_var = ctk.StringVar(value=BOARD_ACTIONS["sound_1"])
        ctk.CTkOptionMenu(
            position, variable=self.position_var, width=110,
            values=[BOARD_ACTIONS[f"sound_{n}"] for n in range(1, SOUND_POSITIONS + 1)],
            command=lambda _label: self._update_board_hotkey_buttons(),
            fg_color=COLOR_ROW, text_color=COLOR_TEXT,
        ).pack(side="left")
        self.position_hotkey_button = ctk.CTkButton(
            position, text="",
            command=lambda: self.set_board_hotkey(_ACTION_FOR_LABEL[self.position_var.get()]),
            **flat)
        self.position_hotkey_button.pack(side="left", padx=(6, 0))
        controls.add(position)
        self._update_board_hotkey_buttons()

    def _update_board_hotkey_buttons(self):
        keys = self.config["board_hotkeys"]
        for action, button in self.board_hotkey_buttons.items():
            label, hotkey = BOARD_ACTIONS[action], keys.get(action)
            button.configure(text=f"{label}: {hotkey}" if hotkey else f"{label} key")
        hotkey = keys.get(_ACTION_FOR_LABEL[self.position_var.get()])
        self.position_hotkey_button.configure(text=f"Key: {hotkey}" if hotkey else "Set key")

    def set_board_hotkey(self, action):
        keys = self.config["board_hotkeys"]
        hotkey = self._ask_hotkey(
            f"{BOARD_ACTIONS[action]} hotkey", keys.get(action), owner=action)
        if hotkey is None:
            return
        if hotkey:
            keys[action] = hotkey
        else:
            keys.pop(action, None)
        save_config(self.config)
        self._update_board_hotkey_buttons()
        self._apply_hotkeys()

    def _run_board_action(self, action):
        if action == "random":
            self.play_random()
        elif action.startswith("sound_"):
            self.play_position(int(action.removeprefix("sound_")))
        elif not dialog_open(self.root):
            # "Delete this profile?" must not be answered about another.
            self.step_profile(1 if action == "next_profile" else -1)

    # -- the chat app's own talk key ------------------------------------

    def _build_auto_ptt_controls(self, frame, row):
        """Holding another application's push-to-talk key while the board
        plays. Off by default, and it has no default key: the key belongs
        to Discord or the game, not to us, and there is nothing sensible
        to guess."""
        ctk.CTkLabel(frame, text="Chat app:", text_color=COLOR_TEXT_DIM,
                     font=font("small_bold")).grid(
            row=row, column=0, sticky="w", padx=8, pady=6)
        box = ctk.CTkFrame(frame, fg_color="transparent")
        box.grid(row=row, column=1, columnspan=2, sticky="ew", padx=8, pady=6)
        # A flow row rather than a packed one: five controls do not fit
        # across the panel at the app's 640px minimum, and pack answers
        # that by collapsing the last of them to a pixel each.
        controls = FlowRow(box, fg_color="transparent")
        controls.pack(fill="x")
        self.auto_ptt_checkbox = controls.add(ctk.CTkCheckBox(
            controls, text="Hold its talk key while a clip plays",
            command=self._on_toggle_auto_ptt,
            fg_color=COLOR_ORANGE, hover_color=COLOR_ORANGE_HOVER,
            checkmark_color=COLOR_ON_ACCENT, text_color=COLOR_TEXT,
        ))
        if self.config.get("auto_ptt"):
            self.auto_ptt_checkbox.select()
        self.auto_ptt_hotkey_button = controls.add(ctk.CTkButton(
            controls, text="", command=self.set_auto_ptt_hotkey,
            fg_color=COLOR_ROW, hover_color=COLOR_ROW_HOVER, text_color=COLOR_TEXT,
            border_width=1, border_color=COLOR_BORDER,
        ), gap=12)
        self.auto_ptt_mode_var = ctk.StringVar(
            value=TAP.capitalize() if self.config.get("auto_ptt_mode") == TAP
            else HOLD.capitalize())
        controls.add(ctk.CTkOptionMenu(
            controls, variable=self.auto_ptt_mode_var, width=90,
            values=[HOLD.capitalize(), TAP.capitalize()],
            command=self._on_auto_ptt_mode,
            fg_color=COLOR_ROW, text_color=COLOR_TEXT,
        ), gap=12)
        self.auto_ptt_lead_slider, self.auto_ptt_lead_label = self._auto_ptt_timing(
            controls, "Lead", MAX_LEAD_S, self.config.get("auto_ptt_lead", 0.1),
            self._on_auto_ptt_lead)
        self.auto_ptt_tail_slider, self.auto_ptt_tail_label = self._auto_ptt_timing(
            controls, "Tail", MAX_TAIL_S, self.config.get("auto_ptt_tail", 0.2),
            self._on_auto_ptt_tail)
        # Wrapped to whatever width the row has rather than to a guess:
        # the macOS permission line is long, and a fixed wraplength is
        # cut off in a narrow window.
        self.auto_ptt_status = wrap_to_width(ctk.CTkLabel(
            box, text="", text_color=COLOR_TEXT_DIM, font=font("small"),
            justify="left", anchor="w"))
        self.auto_ptt_status.pack(fill="x", pady=(4, 0))
        self._apply_auto_ptt()

    def _auto_ptt_timing(self, controls, text, maximum, value, command):
        """One labelled millisecond slider, added to the flow row as a
        single item: a slider on one line and the number it reads on the
        next would say nothing. The lead and the tail are this twice."""
        holder = ctk.CTkFrame(controls, fg_color="transparent")
        ctk.CTkLabel(holder, text=text, text_color=COLOR_TEXT_DIM,
                     font=font("small")).pack(side="left")
        slider = ctk.CTkSlider(
            holder, from_=0, to=maximum, width=90,
            number_of_steps=int(maximum * 20), command=command)
        slider.set(value)
        slider.pack(side="left", padx=(6, 0))
        label = ctk.CTkLabel(holder, text="", width=52, font=font("small"),
                             text_color=COLOR_TEXT_DIM)
        label.pack(side="left")
        controls.add(holder, gap=12)
        return slider, label

    def set_auto_ptt_hotkey(self):
        hotkey = self._ask_hotkey(
            "Chat app's talk key", self.config.get("auto_ptt_hotkey"), owner="auto_ptt",
            mouse=False)
        if hotkey is None:
            return
        self.config["auto_ptt_hotkey"] = hotkey or None
        save_config(self.config)
        self._apply_auto_ptt()

    def _on_toggle_auto_ptt(self):
        self.config["auto_ptt"] = bool(self.auto_ptt_checkbox.get())
        save_config(self.config)
        self._apply_auto_ptt()

    def _on_auto_ptt_mode(self, label):
        self.config["auto_ptt_mode"] = label.lower()
        save_config(self.config)
        self._apply_auto_ptt()

    def _on_auto_ptt_lead(self, value):
        self.config["auto_ptt_lead"] = round(float(value), 2)
        self._apply_auto_ptt()
        self._save_config_soon()

    def _on_auto_ptt_tail(self, value):
        self.config["auto_ptt_tail"] = round(float(value), 2)
        self._apply_auto_ptt()
        self._save_config_soon()

    def _apply_auto_ptt(self):
        """Push the settings at the sender and say what it will do. A key
        already held under the old settings is let go by configure()."""
        hotkey = self.config.get("auto_ptt_hotkey")
        self.auto_ptt_hotkey_button.configure(
            text=f"Its talk key: {hotkey}" if hotkey else "Set its talk key")
        lead = self.config.get("auto_ptt_lead", 0.1)
        tail = self.config.get("auto_ptt_tail", 0.2)
        self.auto_ptt_lead_label.configure(text=f"{int(round(lead * 1000))} ms")
        self.auto_ptt_tail_label.configure(text=f"{int(round(tail * 1000))} ms")
        self.auto_ptt.configure(
            self.config.get("auto_ptt", False), hotkey,
            self.config.get("auto_ptt_mode", HOLD), lead, tail)
        self.auto_ptt_status.configure(text=self._auto_ptt_status_text(),
                                       text_color=self._auto_ptt_status_colour())

    def _auto_ptt_status_text(self):
        if not self.config.get("auto_ptt"):
            return ("For a game or chat app set to push to talk: the board holds "
                    "its key down so a clip is actually heard.")
        if not self.auto_ptt.active:
            return "Set the key your chat app talks on to use this."
        if not key_sending_granted():
            return ("macOS is blocking the key. Allow Soundboard (or your terminal, "
                    "when running from source) under Privacy & Security > "
                    "Accessibility, then restart Soundboard.")
        if self.auto_ptt.error:
            return self.auto_ptt.error
        mode = self.config.get("auto_ptt_mode", HOLD)
        held = ("tapped before and after each clip" if mode == TAP
                else "held down while a clip plays")
        return f"'{self.config['auto_ptt_hotkey']}' is {held}."

    def _auto_ptt_status_colour(self):
        if not self.config.get("auto_ptt"):
            return COLOR_TEXT_DIM
        if not self.auto_ptt.active or not key_sending_granted() or self.auto_ptt.error:
            return COLOR_ERROR
        return COLOR_TEXT_DIM

    def _on_auto_ptt_error(self, message):
        # Called from wherever a clip was started; the label is Tk's.
        self.root.after(0, lambda: self.auto_ptt_status.configure(
            text=message, text_color=COLOR_ERROR))

    def _start_with_ptt(self, start):
        """Open the chat app's channel, then play. The key goes down now
        and the clip waits out the lead, because an app whose channel
        opens a moment late swallows the front of it otherwise."""
        lead_ms = self.auto_ptt.begin()
        if not lead_ms:
            start()
            return
        stops = self._stop_count

        def start_unless_stopped():
            if stops == self._stop_count:  # no Stop all during the lead
                start()
        self.root.after(lead_ms, start_unless_stopped)

    def stop_all_sounds(self):
        """Everything's way out: the button, the hotkey and the remote.
        The key we are holding for the chat app goes with it, rather than
        staying down for the length of the tail after a panic stop."""
        self._stop_count += 1
        self.audio_engine.stop_all()
        self.auto_ptt.release()

    def _update_mic_hotkey_buttons(self):
        mute = self.config.get("mute_hotkey")
        ptt = self.config.get("ptt_hotkey")
        replay = self.config.get("replay_hotkey")
        self.mute_hotkey_button.configure(text=f"Mute hotkey: {mute}" if mute else "Set mute hotkey")
        self.ptt_hotkey_button.configure(text=f"Talk key: {ptt}" if ptt else "Set talk key")
        self.replay_hotkey_button.configure(
            text=f"Save key: {replay}" if replay else "Set save key")

    def _on_toggle_replay(self):
        self.config["replay_buffer"] = bool(self.replay_checkbox.get())
        save_config(self.config)
        self._apply_replay_setting()

    def _apply_replay_setting(self):
        """Switching it off frees the buffer at the next mic block; a
        clip cannot be saved from what was never kept."""
        self.audio_engine.replay_enabled = bool(self.config.get("replay_buffer", True))

    def set_replay_hotkey(self):
        hotkey = self._ask_hotkey(
            f"Save last {REPLAY_S}s hotkey", self.config.get("replay_hotkey"), owner="replay")
        if hotkey is None:
            return
        self.config["replay_hotkey"] = hotkey or None
        save_config(self.config)
        self._update_mic_hotkey_buttons()
        self._apply_hotkeys()

    def _save_replay_from_hotkey(self):
        # Runs on the listener thread; writing a file and touching the
        # board belong on the main thread.
        self.root.after(0, self.save_replay)

    def _update_mic_state(self):
        """Open the mic unless it's muted, or push-to-talk is on and its key
        isn't held."""
        live = False
        ptt = self.config["push_to_talk"]
        if self.config["mic_muted"]:
            status, color = "Muted", COLOR_ERROR
        elif ptt and not self.config.get("ptt_hotkey"):
            status, color = "Set a talk key to use push to talk", COLOR_ERROR
        elif ptt and not self._ptt_held:
            status, color = "Hold the talk key to speak", COLOR_TEXT_DIM
        else:
            live = True
            status, color = "Live", COLOR_ACCENT_TEXT
        self.audio_engine.mic_enabled = live
        self.mic_status.configure(text=status, text_color=color)

    def _on_toggle_mute(self):
        self.config["mic_muted"] = bool(self.mute_checkbox.get())
        save_config(self.config)
        self._update_mic_state()

    def _toggle_mute_from_hotkey(self):
        # Runs on the listener thread; Tk must be touched from the main thread.
        def toggle():
            if self.mute_checkbox.get():
                self.mute_checkbox.deselect()
            else:
                self.mute_checkbox.select()
            self._on_toggle_mute()
        self.root.after(0, toggle)

    def _on_toggle_ptt(self):
        self.config["push_to_talk"] = bool(self.ptt_checkbox.get())
        save_config(self.config)
        self._apply_hotkeys()
        self._update_mic_state()

    def _on_ptt_hold(self, held):
        # Runs on the listener thread: switch the mic right away, then
        # update the label on the main thread.
        self._ptt_held = held
        if self.config["push_to_talk"] and not self.config["mic_muted"]:
            self.audio_engine.mic_enabled = held
        self.root.after(0, self._update_mic_state)

    # -- assigning hotkeys ----------------------------------------------

    def set_mute_hotkey(self):
        hotkey = self._ask_hotkey("Mute mic hotkey", self.config.get("mute_hotkey"), owner="mute")
        if hotkey is None:
            return
        self.config["mute_hotkey"] = hotkey or None
        save_config(self.config)
        self._update_mic_hotkey_buttons()
        self._apply_hotkeys()

    def set_ptt_hotkey(self):
        hotkey = self._ask_hotkey("Push to talk key", self.config.get("ptt_hotkey"), owner="ptt")
        if hotkey is None:
            return
        self.config["ptt_hotkey"] = hotkey or None
        save_config(self.config)
        self._update_mic_hotkey_buttons()
        self._apply_hotkeys()
        self._update_mic_state()

    def set_hotkey(self, index):
        sound = self.sounds[index]
        hotkey = self._ask_hotkey("Set hotkey", sound.get("hotkey"), owner=sound)
        if hotkey is None:
            return
        sound["hotkey"] = hotkey or None
        save_config(self.config)
        self._refresh_sound_list()
        self._apply_hotkeys()

    def set_stop_hotkey(self):
        hotkey = self._ask_hotkey("Stop all hotkey", self.config.get("stop_hotkey"), owner="stop")
        if hotkey is None:
            return
        self.config["stop_hotkey"] = hotkey or None
        save_config(self.config)
        self._update_stop_hotkey_button()
        self._apply_hotkeys()

    def _update_stop_hotkey_button(self):
        hotkey = self.config.get("stop_hotkey")
        self.stop_hotkey_button.configure(text=f"Stop hotkey: {hotkey}" if hotkey else "Set stop hotkey")

    def _ask_hotkey(self, title, current, owner, mouse=True):
        """Returns the new hotkey, "" to clear it, or None if cancelled or
        invalid. `owner` is the sound dict or "stop" being edited. `mouse`
        is False for the key we send: ptt.py can only press keys."""
        # Pause global hotkeys so pressing an existing combo doesn't play it.
        if self.hotkey_listener is not None:
            self.hotkey_listener.stop()
            self.hotkey_listener = None
        try:
            hotkey = HotkeyDialog(self.root, title, current, mouse=mouse).get()
        finally:
            self._apply_hotkeys()
        if hotkey is None:
            return None
        if not hotkey:
            return ""
        if not is_valid_hotkey(hotkey):
            error(self.root,
                "Invalid hotkey",
                f"'{hotkey}' is not a valid hotkey. Use a format like <ctrl>+<alt>+1.",
            )
            return None
        if not mouse and uses_mouse(hotkey):
            error(self.root, "Invalid hotkey", "This one has to be a key, not a mouse button.")
            return None
        other = self._hotkey_owner(hotkey, skip=owner)
        if other is not None:
            error(self.root, "Hotkey in use", f"'{hotkey}' is already used by {other}.")
            return None
        elsewhere = self._hotkey_owner_elsewhere(hotkey)
        if elsewhere is not None:
            profile, label = elsewhere
            # Profiles are meant to be independent and only the active
            # one's hotkeys are registered, so this is worth knowing
            # rather than worth refusing.
            if not ask_yes_no(
                self.root,
                "Used in another profile",
                f"'{hotkey}' is already {label} in the profile '{profile}'.\n\n"
                "That only matters when you switch to it. Use this key here anyway?",
            ):
                return None
        return hotkey

    def _hotkey_owner_elsewhere(self, hotkey):
        """The first sound in an inactive profile that already uses this
        key, as (profile name, label). Only the active profile's hotkeys
        are registered, so a clash there is invisible until the profiles
        are switched."""
        keys = hotkey_keys(hotkey)
        for profile in self.config.get("profiles", []):
            if profile is self.profile:
                continue
            for sound in profile.get("sounds", []):
                other = sound.get("hotkey")
                if other and hotkey_keys(other) == keys:
                    return profile.get("name", "?"), f"used by '{sound.get('name', '?')}'"
        return None

    def _hotkey_owner(self, hotkey, skip):
        keys = hotkey_keys(hotkey)
        candidates = [
            ("stop", "Stop all", self.config.get("stop_hotkey")),
            ("mute", "Mute mic", self.config.get("mute_hotkey")),
            ("ptt", "Push to talk", self.config.get("ptt_hotkey")),
            ("replay", f"Save last {REPLAY_S}s", self.config.get("replay_hotkey")),
            ("pause", "Pause", self.config.get("pause_hotkey")),
            ("next", "Play next", self.config.get("next_hotkey")),
            ("prev", "Play previous", self.config.get("prev_hotkey")),
            # Not a key we listen for - it is the one we send - but a key
            # that is both fires a sound every time the channel is opened
            # by hand, which nobody means to set up.
            ("auto_ptt", "the chat app's talk key", self.config.get("auto_ptt_hotkey")),
        ]
        candidates += [(name, self._voice_title(name), self.config["voice_hotkeys"].get(name))
                       for name in MIC_EFFECTS]
        candidates += [(action, label, self.config["board_hotkeys"].get(action))
                       for action, label in BOARD_ACTIONS.items()]
        candidates += [(s, f"'{s['name']}'", s.get("hotkey")) for s in self.sounds]
        for obj, label, other in candidates:
            if obj is not skip and other and hotkey_keys(other) == keys:
                return label
        return None

    # -- registering hotkeys --------------------------------------------

    def _apply_hotkeys(self, restart=True):
        """Register everything that has a key. restart=False keeps a
        running listener and only swaps its hotkeys, for a switch of
        profile, which can come from a key that is still held down."""
        mapping = {}
        for sound in self.sounds:
            if not sound.get("enabled", True):
                continue
            hotkey = sound.get("hotkey")
            if hotkey and is_valid_hotkey(hotkey):
                mapping[hotkey] = (lambda s=sound: self.play_sound(s))
        replay_hotkey = self.config.get("replay_hotkey")
        if replay_hotkey and is_valid_hotkey(replay_hotkey):
            mapping[replay_hotkey] = self._save_replay_from_hotkey
        stop_hotkey = self.config.get("stop_hotkey")
        if stop_hotkey and is_valid_hotkey(stop_hotkey):
            mapping[stop_hotkey] = self.stop_all_sounds
        pause_hotkey = self.config.get("pause_hotkey")
        if pause_hotkey and is_valid_hotkey(pause_hotkey):
            mapping[pause_hotkey] = self.toggle_pause
        next_hotkey = self.config.get("next_hotkey")
        if next_hotkey and is_valid_hotkey(next_hotkey):
            mapping[next_hotkey] = self.play_next
        prev_hotkey = self.config.get("prev_hotkey")
        if prev_hotkey and is_valid_hotkey(prev_hotkey):
            mapping[prev_hotkey] = self.play_previous
        for name in MIC_EFFECTS:
            voice_hotkey = self.config["voice_hotkeys"].get(name)
            if voice_hotkey and is_valid_hotkey(voice_hotkey):
                mapping[voice_hotkey] = (lambda n=name: self._toggle_voice_from_hotkey(n))
        for action in BOARD_ACTIONS:
            board_hotkey = self.config["board_hotkeys"].get(action)
            if board_hotkey and is_valid_hotkey(board_hotkey):
                # The listener thread only hands it over.
                mapping[board_hotkey] = (
                    lambda a=action: self.root.after(0, self._run_board_action, a))
        mute_hotkey = self.config.get("mute_hotkey")
        if mute_hotkey and is_valid_hotkey(mute_hotkey):
            mapping[mute_hotkey] = self._toggle_mute_from_hotkey
        ptt_hotkey = self.config.get("ptt_hotkey")
        if not (self.config.get("push_to_talk") and ptt_hotkey and is_valid_hotkey(ptt_hotkey)):
            ptt_hotkey = None
        if not restart and self.hotkey_listener is not None:
            self.hotkey_listener.rebind(mapping)
            return
        if self.hotkey_listener is not None:
            self.hotkey_listener.stop()
            self.hotkey_listener = None
        self._ptt_held = False

        if mapping or ptt_hotkey:
            try:
                pin_macos_keyboard_layout()
                self.hotkey_listener = HotkeyListener(mapping, ptt_hotkey, self._on_ptt_hold)
                self.hotkey_listener.start()
            except Exception as e:
                warn(self.root, "Hotkey error", f"Could not register hotkeys: {e}")
        if hasattr(self, "mic_status"):
            self._update_mic_state()
        if hasattr(self, "permission_warning"):
            self._update_hotkey_permission()

    # -- macOS permission -----------------------------------------------

    def _build_permission_warning(self, parent):
        self.permission_warning = ctk.CTkFrame(parent, fg_color=COLOR_BG)
        ctk.CTkLabel(
            self.permission_warning,
            text=(
                "macOS is blocking your hotkeys. Allow Soundboard (or your terminal, when running "
                "from source) under Privacy & Security > Input Monitoring, then restart Soundboard."
            ),
            text_color=COLOR_ERROR, justify="left", anchor="w", wraplength=650,
        ).pack(side="left", padx=(8, 8))
        ctk.CTkButton(
            self.permission_warning, text="Open settings", width=110,
            command=lambda: subprocess.run(["open", MACOS_INPUT_MONITORING_URL]),
            fg_color=COLOR_ROW, hover_color=COLOR_ROW_HOVER, text_color=COLOR_TEXT,
            border_width=1, border_color=COLOR_BORDER,
        ).pack(side="left")
        self._hotkeys_allowed = True
        self._permission_requested = False

    def _update_hotkey_permission(self):
        """Show the macOS permission warning while hotkeys are set but
        blocked, and re-register them once permission is granted."""
        if self.hotkey_listener is None:
            allowed = True  # no hotkeys, nothing to warn about
        else:
            allowed = hotkey_permission_granted()
        if allowed == self._hotkeys_allowed:
            return
        self._hotkeys_allowed = allowed
        if allowed:
            self.permission_warning.pack_forget()
            self._apply_hotkeys()
            return
        self.permission_warning.pack(fill="x", pady=(4, 0))
        if not self._permission_requested:
            self._permission_requested = True
            request_hotkey_permission()
