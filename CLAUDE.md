# Soundboard

Cross-platform Python soundboard that mixes the mic with sound clips into a
virtual audio cable.

## Layout
- `main.py` - entry point only (startup, error dialogs), at the repo root
- `soundboard/` - everything else, imported with relative imports
  - `app.py` - the `Soundboard` window, built from mixins: `devices.py`,
    `mic_hotkeys.py`, `sound_list.py`, `download_tab.py`,
    `freesound_panel.py` (the search half of the Download tab),
    `editor_tab.py`, `tts_tab.py`
  - Support modules: `audio_engine.py`, `dsp.py` (offline clip processing
    for the editor: effects, phase vocoder), `filters.py` (the recursive
    filters, numpy only), `hotkeys.py` (listener and
    platform quirks), `dialogs.py`, `downloader.py` (yt-dlp), `config.py`,
    `theme.py`, `tray.py`, `autostart.py`, `bug_report.py`,
    `virtual_list.py` (the board's scroller), `remote.py` (the local
    control channel and its command line)
- Config, `Sounds/` and `assets/` live at the repo root when running
  from source: `config.py` anchors them one level up from itself. A
  built app puts user data in the per-user folder instead
  (`%APPDATA%\Soundboard`, `~/.local/share/Soundboard`,
  `~/Documents/Soundboard` on macOS), so moving or updating the
  executable cannot take someone's board with it

## Stack notes
- Look: theme.py holds one palette and one metric table per platform
  (macOS, Windows, a neutral Linux fallback) and every colour token is a
  (light, dark) pair, which CustomTkinter resolves against the appearance
  mode by itself. apply_theme() pushes the metrics into
  ctk.ThemeManager.theme before the first widget is built, so radius,
  control height and the system font reach widgets that never ask for
  them - which is why call sites should pass a colour only when it
  differs from the theme's, and why a widget built before apply_theme()
  keeps the old defaults. Raw tkinter widgets cannot take a pair: they go
  through register_tk() (options) or on_appearance_change() (anything
  drawn, like the editor's waveform). SOUNDBOARD_PLATFORM=macos|windows
  |linux forces another platform's look, which is how both are checked
  from one machine and how tools/make_tutorial_shots.py takes each
  platform's screenshots. Appearance is config "appearance":
  system/light/dark
- Windows: device lists filtered to one host API (WASAPI with
  auto_convert, falling back to MME; choice saved as config "host_api")
- Linux: sounddevice doesn't bundle PortAudio (libportaudio2); a missing
  library is caught at import and shown as a startup error. PulseAudio
  sinks aren't listed by name, so routing is done in pavucontrol
- Devices: "Refresh devices" reinitializes PortAudio (sd._terminate /
  sd._initialize) to rescan. Streams with no callbacks for 2 s count as
  lost; a lost output is auto-reconnected every 5 s for 2 min
- macOS hotkeys: pin_macos_keyboard_layout() reads the keyboard layout on
  the main thread before starting pynput (pynput reads it on its listener
  thread, which current macOS kills the process for). Missing Input
  Monitoring/Accessibility permission is detected and shown as a warning
- Hotkey text: parse_hotkey() is the one reader. A mouse button is a part
  of our own (MOUSE_PARTS), not pynput's, whose names differ per platform
  and which reports every extra button on macOS as "middle".
  HotkeyListener starts the mouse listener only while a hotkey uses a
  button, since on Windows it is a hook every mouse movement goes through.
  Switching profile calls rebind() instead of restarting the listener: the
  key that switched is still down, and a new listener would take its
  auto-repeat for a press and miss the modifiers held with it. The listener
  never suppresses, so every hotkey passes through to the focused app
- Board keys: config "board_hotkeys" maps a BOARD_ACTIONS name to its key.
  A profile switch from a key is ignored while dialog_open(), because Tk
  runs callbacks under a message box and the answer would then apply to
  another profile
- Filters: filters.py runs every recursive filter (mic high-pass, the
  telephone band, the editor's EQ, K-weighting) in numpy. It replaced
  scipy.signal, which was about 98 MB installed and half the import time
  for four functions, so do not bring scipy back for one more. A cascade
  is solved BLOCK samples at a time as matrix products with only the
  state looped over, which is exact: it matches scipy to float32
  rounding, and a live block costs less than it did. Filter objects hold
  the design only, so the caller keeps the state between blocks
- Editor DSP lives in dsp.py, not audio_engine.py: it works on a whole
  clip and can take a second, while the engine has to fill a block
  before the sound card asks again. Pitch and speed are separate there
  (phase vocoder + inverse resample); the editor's Tape toggle bypasses
  both and uses one plain resample, which sounds better than a round
  trip through the vocoder
- Editor effects are declared as data in EFFECT_SLIDERS / EFFECT_TOGGLES
  and built in a loop, so a new one needs a row in the table and a call
  in _apply_effects; reset, undo and enable/disable all walk the tables.
  The editor's controls sit in a CTkScrollableFrame with the buttons
  packed side="bottom" first - pack them after and the scrolling frame
  takes the whole cavity and leaves them nothing
- Help: the ? button (top right, placed on the tabview's own row - the
  window title bar is non-client area and Tk cannot put a button there)
  opens tutorial.py, one non-modal window per app. Its pages are data,
  and cover the same ground as the README's virtual-device section;
  change both together. Its screenshots are regenerated by
  tools/make_tutorial_shots.py (needs a display: xvfb-run works), which
  crops to widget geometry rather than fixed pixels, so re-run it after
  a UI change instead of shipping help for an app that no longer exists.
  Every shot is per platform (one subprocess each, SOUNDBOARD_PLATFORM
  forced), because the chrome differs now: a page going from macOS
  dropdowns to a Windows-chrome meter reads as a screenshot of some
  other app. Since a crop follows widget geometry, a label whose text
  runs wider than the label is cut off in the shot - the same clipping
  the live app shows, which is why full-width labels go through
  theme.wrap_to_width() instead of a fixed wraplength
- Updates: updater.py asks the GitHub releases API on startup, on a
  worker thread, and a failed check is silent - the button in the header
  row simply never appears. Only frozen builds replace themselves.
  Linux renames the new binary over the old path (the running process
  keeps its inode); Windows moves the running .exe aside first, since it
  can be renamed but not written or deleted, and the leftover .old is
  cleared on the next start. The restart goes through
  child_environment(), which drops PyInstaller's _PYI_* markers: they
  name the temporary folder this build was unpacked into, and a new
  build that inherits them runs the old one's files until the old
  process exits and deletes them. macOS only downloads and reveals,
  because the .app is ad-hoc signed and a swapped-in copy can be
  quarantined out of launching. APP_VERSION and the release tag must
  agree or the comparison is meaningless, so CI fails a tag build when
  they do not
- Windows windows: win_window.py patches two CustomTkinter behaviours
  before the first window exists - it replaces every window's icon 200 ms
  after creation unless iconbitmap() was called (iconphoto, what Linux
  and macOS use, doesn't count, which is why assets/icon.ico ships as
  data too), and its DPI rescale fails to block the resize events it
  causes itself, so a window moved between monitors of different DPI is
  resized from a size that belonged to the other screen. A fit to the
  current monitor's work area runs after the move as a backstop
- Speech: speech.py wraps pyttsx3, which drives SAPI5, NSSpeech or
  eSpeak - offline, nothing paid. Every call builds its own engine with
  pyttsx3.Engine() rather than pyttsx3.init(), which caches one engine
  per driver: share it between the Tk thread that lists voices and the
  worker thread that speaks and its run loop stalls, so the line is
  never spoken. A machine with no engine (a bare Linux without eSpeak)
  is normal - the tab says so instead of failing at the button. Like
  pynput, the driver is a runtime import, so each build names its own
- Auto push-to-talk: ptt.py is the sending half of the hotkeys - the chat
  app's own talk key, held while the board plays, for a call set to push
  to talk. It is counted against what the engine is playing rather than
  against clips (AudioEngine.cable_playing(), polled by sound_list's
  _poll_playing), so overlapping clips press it once and release it once,
  and a monitor-only preview does not open anyone's channel. begin() is
  called before the audio is queued and returns the lead the clip should
  wait, because the key has to be down first; it also holds the key over
  a grace window, since a clip is still being decoded on the engine's
  worker thread when begin() returns and the poll would otherwise close
  the channel before the sound arrives. Everything that plays down the
  cable goes through _start_with_ptt (play_sound, the Speak tab, the test
  tone), and stop_all_sounds() is what the Stop all button, its hotkey
  and the remote call so a panic stop does not leave the key down for the
  tail. Sending keys needs Accessibility on macOS, which is not the Input
  Monitoring the listener asks for - key_sending_granted() checks the
  other one, because a failed CGEventPost raises nothing and the setting
  would otherwise just look broken. Our own synthetic keys cannot fire
  our own hotkeys: pynput reports them as injected and both HotkeyListener
  and GlobalHotKeys drop those
- Fades: _ActiveSound owns its envelope - fade in by frames played, fade
  out by position from the end, and a stop fade that can start anywhere;
  the three multiply. A looping clip fades in once and never fades out,
  because it has no end: its wrap is covered by _seam, the tail blended
  into the head and played in place of the head on every pass but the
  first (only the overlap is stored, not a second copy). stop_key and
  stop_all mark a clip stopping and let the mixer drop it when the
  envelope lands, so active_keys()/playback_progress() skip a stopping
  clip - its row must stop showing as playing at once, not when the fade
  ends. A fade of 0 still drops immediately, which is both what a profile
  switch wants and what config "stop_fade_on" being off gives everyone:
  the engine's stop_fade_s is 0 until the setting is switched on, so a
  board that predates this cuts exactly as it always did
- Transport: pause is a flag on _ActiveSound - the clip stays in the mix
  and read() returns silence without advancing, so resuming costs
  nothing and a paused clip is not "playing" for the ducker. seek()
  moves position and ramps back up over SEEK_RAMP_FRAMES, because
  landing in the middle of a waveform is a click. A clip that ends by
  itself is reported through AudioEngine.on_finished, collected during
  the mix and fired by _report_ends() once the lock is released, and
  only from the output stream unless there is none - both lists hold the
  same clip. sound_list drives all of it: the row's own progress bar is
  the seek control (a click is ignored unless that row is playing),
  _transport_key is what Next and Previous step from, and continuous
  play walks the profile without wrapping, so a run ends at the end
- Mic cleanup: _MicCleanup runs before the effect chain in _on_output -
  clean first, then colour, or the gate chews the effect's own tail. The
  high-pass is second order at 80 Hz (rumble 17 dB down at 30, a low
  voice's fundamental barely touched) and is the one thing here that is
  on by default. The gate detects on the block's peak, not its RMS, because the front of a
  word has to open it, holds after the last peak and then moves the gain
  at a fixed rate, so GATE_RELEASE_S is how long closing takes and it
  reaches silence rather than creeping at it
- Live pitch: _PitchShifter is two taps into a ring of recent input,
  read at the shifted rate and crossfaded where they wrap - not dsp.py's
  phase vocoder, which works on a whole clip and cannot fill a block in
  time. The two gains sum to one rather than holding equal power: both
  taps read the same voice a moment apart, so an equal-power pair sums
  3 dB hot. The ring starts silent, and what goes into it is faded over
  the first window, so no tap ever crosses an edge. It is the one effect
  whose slider is not a wet mix - pitch_semitones() maps it to semitones
  either side of no shift, and the label says st instead of %
- Live voices: Deep, High and Radio are entries in MIC_EFFECTS built from
  the same shifter and band-pass as Pitch and Telephone. config
  "voice_hotkeys" maps a voice name to its key. "Hear yourself" copies
  the processed mic through _VoiceTap to the monitor callback; it is
  taken before mute, so a voice can be tried unheard, and is never saved,
  because a mic on the speakers at launch is feedback
- Ducking: _Ducker in audio_engine.py drops the mic while anything is in
  _active_sounds, applied in _on_output only - the monitor callback
  carries clips alone, so what reaches the cable ducks and what you hear
  locally does not. Attack and release differ on purpose (fast enough to
  beat the clip, slow enough not to pump), and the gain is ramped across
  each block from the previous block's value, so the seams are continuous
  and there is nothing to click. config "duck_amount" is in dB; the top
  of the range is a real mute rather than the 1% a literal -40 dB leaves
- Loudness: dsp.measure_loudness() is EBU R128 (K-weighting, 400 ms
  blocks, both gates), built from the spec's parameters rather than its
  48 kHz coefficient table so a clip measures the same at any rate. A
  mono clip is measured expanded to stereo, because that is how
  _match_channels plays it. Every clip is measured on a worker thread
  when it joins the board and the result is stored per clip under the
  entry's optional "loudness"; playback only multiplies by match_gain(),
  under the per-sound volume, and only while config "match_levels" is
  on. The gain limits are asymmetric on purpose: boosting stops at 12 dB
  because past that a quiet clip is amplified hiss, cutting runs to 30
  because a cut only makes something quieter. config "reference_lufs" is
  the measured microphone; with none, clips land at LOUDNESS_TARGET_LUFS
- The board's list: sound_list.py builds only the rows that fit on
  screen. CTkScrollableFrame lays out every child it holds and Tk's cost
  for that grows far faster than their number - 50 sounds took three
  minutes to open, 200 never finished - and suppressing either of the
  frame's <Configure> bindings or building while unmapped all measured
  the same, so the only cure was to lay out fewer widgets. virtual_list.py
  holds the rows as canvas window items (pack and place both feed the
  geometry manager, coords() does not) and calls back with the slice that
  belongs on screen; sound_list rebinds its pooled slots to that slice.
  Because of that, a slot's callbacks read slot["idx"]/["sound"] when they
  fire rather than capturing an index - scrolling retargets them. The row
  pitch is measured from a real row after an idle pass, since a CTkFrame
  asks for its default 200px until Tk has run geometry propagation. Only
  the rows on screen are in _playing_widgets, and mac_scroll.bind_canvas()
  gives the canvas the trackpad gesture CTkScrollableFrame gets patched
  for; _scroll_pixels reads the scroll region rather than bbox("all"),
  which on a virtualised list is only a screenful. The wheel is bound
  with bind_all and filtered by _inside(), not bound to the canvas: a Tk
  binding fires only for the widget the event reaches and does not walk
  up the tree, so a canvas-only binding answers the gaps between rows on
  X11 and macOS and nothing at all on Windows, where <MouseWheel> goes
  to the focused widget. It binds once and never unbinds, because
  unbind_all would take CustomTkinter's own bindings with it, and it
  goes through the raw canvas since CTk refuses bind_all on its widgets.
  Windows counts the wheel in multiples of 120
- Errors: Tk callback errors and startup failures show a dialog and append
  to soundboard_error.log; config writes are atomic
- Local playback: play_data(local_only=True) queues a clip to the monitor
  alone, which is what the editor's Preview and a sound's own Preview
  use - without it everyone in the call hears every pass over the same
  four seconds. With no monitor stream it falls back to the output,
  which is the one case where local playback is audible on the cable;
  devices._monitor_device() is what decides there is no monitor, and it
  says so in the device warnings rather than leaving it to be
  discovered. A local clip ignores monitor_muted: that setting keeps the
  board out of your headphones, and pressing Preview is asking to hear
  this one. The Test tone and the Speak tab are meant to reach the
  cable and still do
- The monitor's device is config "preview_device", None meaning the
  system default output, which is what the monitor was before it could
  be chosen at all. Either way it is dropped when it comes out as the
  output device itself, since one stream cannot be both. It is a new key
  rather than the "monitor_device" that config.py still pops: a value
  left in a config from before that is a device somebody stopped using
  versions ago, and adopting it silently would move the monitor without
  anyone asking
- Sharing: board_file.py reads/writes .sbboard files (links, not audio);
  only sounds with a "source" can travel. downloader.fetch_clip() is the
  one download path, used by both the Download tab and import.
  bundle.py is the other format, .sbpack: a zip of the list plus the
  audio, which is the only way to move a clip that was recorded or
  edited and has no link behind it. The two stay separate on purpose -
  a .sbboard never contains audio. A bundle is a file from someone
  else, so nothing in it reaches the filesystem by its own name: a
  member is read by the name the manifest gives and written under its
  basename into Sounds/, and read() refuses a clip or a total past the
  caps in bundle.py
- Freesound: freesound.py talks to the API, freesound_panel.py is its UI.
  Each person pastes their own key (config "freesound_key"); never ship
  one. Only the search sends it, as an unredirected header. A result is
  downloaded from its page URL through fetch_clip(), so a shared board
  needs no key to import. Licence, author and title live inside the
  sound's "source" beside the "url", because every format and every older
  version already copies "source" whole. A clip saved from the editor
  keeps them with "page" instead of "url" and "edited" set: it still owes
  the credit, but the link would rebuild the original, not the edit
- Backups: backups.py copies the config into Backups/ beside it, once a
  day at startup (backup_daily) and on demand, keeping KEEP of them.
  Restoring lives in share_tab because it is the one thing here that can
  empty a board: it confirms first, backs the current board up, and then
  replaces only profiles/active_profile, leaving devices and the rest of
  the settings alone - the settings widgets were built from the old
  values and would write them back. read_backup() goes through
  config.prepare_config(), which is load_config()'s own reader split out
  so a restored file gets the same defaults and migrations as a loaded
  one
- Bug reports: the dialog offers "Report bug"; reports go to the relay in
  relay/ (REPORT_URL in bug_report.py), falling back to a prefilled issue
  URL. Never put a GitHub token in the app - it can be extracted
- JSON file for config (no database); devices stored by name, sounds by
  filename relative to Sounds/. Built apps used to keep both beside the
  executable, which put boards in people's Downloads folder and lost
  them when the exe moved; migrate_data_dir() copies such a board into
  the per-user folder on first run. It copies rather than moves, skips
  entirely when the new location already has a config, and writes the
  config last, so an interrupted copy retries instead of leaving a
  half-migrated board
- Profiles: config["profiles"] is a list of {name, sounds}, addressed by
  name through config["active_profile"]; use active_profile()/
  profile_sounds() or the Soundboard.profile/.sounds properties rather
  than reaching into the list. Only the active profile's hotkeys are
  registered. A pre-profile config migrates into one named Default
- PyInstaller (standalone executables; onefile on Windows/Linux, onedir
  .app on macOS), built via GitHub Actions CI; needs
  --collect-data customtkinter --collect-all yt_dlp --collect-all
  imageio_ffmpeg, plus NSMicrophoneUsageDescription on macOS. pynput picks
  its backend with a runtime import, so each build names its own
  (--hidden-import pynput.keyboard._xorg/_win32/_darwin and the matching
  pynput.mouse one); --collect-all pynput is not enough, it copies the
  backend as a data file that never gets analysed, so Xlib is left out
- macOS dev: use Homebrew python@3.12 + python-tk@3.12 (Apple's CLT
  Python ships Tk 8.5, which renders blank windows)
- Organising a board: the per-sound fields "favourite", "category",
  "colour", "plays", "last_played" and "added" are all optional and all
  defaulted in config._load_sound, and none of them affect what a sound
  plays - an older Soundboard opening a newer board ignores every one
  and still plays it, the rule "paths" already follows. Categories are
  derived from the sounds (SoundListMixin.categories()) rather than
  stored, so a category exists exactly while something is in it and
  there is no second list to keep in step. Filtering and sorting both
  live in _visible_sounds, which returns (profile index, sound) pairs -
  the index is the sound's place in the profile, never its place on
  screen, so sorting cannot change what a row plays. Dragging only
  reorders while the board is showing everything in its own order
  (_can_reorder). "colour" is a TILE_COLOURS name, not a hex: raw hex
  picked once is unreadable in one of the two appearance modes, and an
  unknown name falls back to the plain tile. Play counts are written
  through _save_config_soon, the same debounce the sliders use
- Remote control: remote.py is a loopback-only TCP socket carrying one
  JSON object per line, off until config "remote_control" switches it
  on. HOST is a constant and is never read from the config - a socket
  bound to anything else turns a soundboard into a noise generator
  anyone on the network can fire, and there is no password that would
  make that safe, the same reasoning as the rule against shipping a
  token. Commands arrive on a socket thread and everything they touch
  is Tk or engine state, so RemoteMixin._remote_command hands each one
  to the Tk thread with after() and waits on it, bounded; the e2e
  scenario asserts that the handler really ran on the main thread,
  because Tk here answers a cross-thread call often enough that the
  whole scenario still passes with the marshalling taken out. A sound
  is addressed by "index" or by "sound", index wins when both are
  given, and a name that matches two entries is refused rather than
  guessed at - and an index is a position in the profile, not on
  screen, so a search or a sort cannot move what a Stream Deck button
  fires. The switch and the port are built in devices.py rather than in
  remote.py, so that `soundboard --play X` does not import
  CustomTkinter to send one line down a socket. The protocol is
  documented in the README, which is what other people write their
  client against: change both together
- End-to-end tests: tools/e2e/run.py builds a real window against a
  temporary config and Sounds/ and asserts on what it lays out. Needs a
  display (xvfb-run on Linux); exit code is the number of failed
  scenarios, which is how e2e.yml gates every push and pull request. The
  runner has no sound card, so the harness answers message boxes rather
  than letting one stop the run: a box spins its own event loop until
  somebody clicks it, and playing a clip with no output device opens
  one. What it said is kept (board.dialogs) and printed under a
  failure. A scenario is a generator that yields between steps, and
  the steps run as after() callbacks inside a real mainloop() - drive Tk
  by pumping update() by hand instead and rows go unrendered and
  positions come back that the running app never has, which invents
  failures and hides real ones. Assertions are geometry (winfo_ismapped,
  winfo_reqwidth, the scroller's canvas item widths), not pixel diffs:
  geometry is stable across machines and says what is wrong. Screenshots
  are saved on a failure as evidence for a human, never as the check.
  Each scenario runs in its own subprocess, since Tk does not reliably
  survive a second root window in one interpreter. A scenario can pin
  the window size it needs (`scenario.geometry`): layout bugs are often
  width-dependent and right themselves at another size. It can also pin
  config keys (`scenario.settings`), which is the only way to test
  something the app reads at startup - by the time the scenario runs it
  has already started. Import app
  classes through the package (`from soundboard.flow_row import
  FlowRow`) - imported bare they are a second, unrelated class object
  and every isinstance check is quietly False

## Constraints
- Everything free and open-source. No paywalled dependencies or services.
- Keep code changes minimal and focused on the requested feature.
- No emojis in code or comments.
- Keep explanations brief.
- Only work on Linux-specific bugs or packaging when explicitly asked.
  Report them and move on otherwise.

## Workflow
- One branch per issue off an up-to-date master: `issue-<number>-<short-slug>`
  (non-issue work: `fix-<slug>` / `feature-<slug>`).
- Open a PR into master with `Fixes #<number>` in the body, so merging
  closes the issue. Don't close issues by hand or push to master directly.
- Squash-merge (`gh pr merge --squash`); the repo deletes the source branch
  on merge.
- Releases: bump `APP_VERSION` in config.py, then tag master (`vX.Y.Z`)
  after merging; CI builds and publishes.

## Merging without asking
Merge your own PR without waiting, but only when every one of these holds:
- It does what an issue asked for, or fixes a bug inside that scope.
- Its behaviour was checked by running it, not by imports and pyflakes
  alone: exercise the real code path, and prove a fix fails without it.
- CI is green where CI runs at all (build.yml only runs on tags and
  manual dispatch, so most PRs have no checks - absence of red is not
  evidence).
- A mistake can be undone by a later PR, without anyone losing data.

Stop and ask when any of these is true, however small the diff looks:
- It changes the config schema, or how existing config is read. Getting
  this wrong empties someone's board with no error.
- It touches packaging, the build workflow, or what a release publishes.
  Those only misbehave at release time, long after merging.
- It changes a default, removes behaviour, or alters what the app does to
  files outside `Sounds/`.
- It touches the relay, or anything near a token.
- It couldn't be verified here. Tray, autostart and real audio devices
  need Windows or macOS; say so rather than merging on a guess.
- You had to choose between designs and weren't sure. Merging is not how
  to settle that.

Tagging and publishing releases stays the user's call, always.

After a merge, say what went in and which of the rules above let it
through.
