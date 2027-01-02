<img src="assets/icon.png" width="96" align="left" alt="Soundboard icon">

# Soundboard

<br clear="left">

Open-source, cross-platform (Windows, macOS, Linux) soundboard. Continuously
mixes your microphone with triggered sound clips and sends the combined
audio to a chosen output device — typically a virtual audio cable — so
your voice and your sounds reach Discord, games, or any other voice app
together, from one virtual microphone.

## Features

- Assign any audio file (wav, flac, ogg, mp3) to a button
- Play sounds on click or via a global hotkey, even while unfocused
- Enable/disable each sound's hotkey independently with a checkbox,
  without removing it from the board
- Profiles: keep separate boards for different games or groups and switch
  between them, each with its own sounds and hotkeys
- Transport controls: pause and resume without losing your place, drag a
  row's progress bar to seek, step through the board with Previous and
  Next, or let Continuous play the profile as a list - all with hotkeys
- **Import / Export** tab: share a board as a small file of links, not
  audio - whoever opens it downloads their own copy of each clip - or as
  a bundle that carries the clips, for a board of recordings and edits
  that has no links behind it
- Automatic daily backups of your board, and a restore button, so a
  profile deleted by accident can be brought back
- Remote control: switch it on and a Stream Deck, an OBS script or
  `soundboard --play Airhorn` can fire a sound, stop, mute, change the
  volume or switch profile. Off by default, and it only ever listens on
  this computer
- Mixes your real microphone with soundboard clips in real time, so
  people hear both at once — no separate mixer app needed
- Mic processing: a noise gate to drop the room between words, a rumble
  cut that's on by default, and a live pitch shift for your own voice
- Holds your chat app's own push-to-talk key while a clip plays, so a
  board fired into a call that's set to push to talk is actually heard -
  hold it or tap it, with a lead and tail for apps that open late
- Choose which microphone (input) and which virtual cable (output) are used
- Level meters under both device pickers, plus a "Test" button that sends
  a tone to the output, so you can see your routing works without asking
  someone if they can hear you
- Voices for the live microphone (deep, high, radio, telephone, robot,
  drive, pitch) with an amount slider, a hotkey for each, and a switch to
  hear yourself, so what others hear can be changed while you talk
- "Hear soundboard" toggle plays clips on your own speakers/headphones
  too — turning it off doesn't affect what others hear through the
  virtual cable, and the device it uses can be chosen
- Random groups: give one entry several clips and each trigger plays a
  different one, never the same one twice in a row
- Re-triggering a sound that's still playing restarts it
- Loop a sound so it keeps repeating, for music beds and ambience
- Per-sound fade in and fade out, a crossfade at the loop point, and an
  optional "Stop all" that fades instead of cutting a track dead
- See what's playing on the board, and stop a single sound without
  stopping everything
- "Stop all" button and optional hotkey
- Volume sliders for the mic, the whole soundboard, and each sound, plus
  a limiter so loud moments get quieter instead of distorting
- **Match clip levels:** measures every clip against EBU R128 and plays
  the whole board at one perceived level, so a quiet clip and a loud one
  arrive the same. Measure your voice and clips land at its level
- **Duck under clips:** dips your mic while a clip plays so your voice
  isn't buried under it, from a few dB down to silencing it outright
- **Download** tab: grab audio from YouTube, TikTok, Instagram and other
  sites (via yt-dlp) as MP3, straight into your board, with progress,
  cancel, and optional start/end times
- **Freesound search** in the same tab: find a Creative Commons sound,
  preview it in your headphones and add it in one click. Its licence and
  author stay with it, including in a board you share
- **Speak** tab: type a line and send it through the soundboard in a
  voice the system already has, and keep it as a clip if it's worth a
  hotkey (offline, no paid service)
- **Sound Editor** tab: trim a clip's start/end, boost or cut bass, set
  volume or normalize, fade in/out, change pitch and speed independently
  of each other, choose whether loud edits stay clean or clip, and pile
  on effects (treble, mid, drive, robot, echo, stutter, width,
  telephone, reverse), with a waveform view, preview and undo
- Checks for new releases and installs them for you (Windows and Linux;
  on macOS it downloads and you drag it over)
- Optionally start with the computer and keep running in the tray /
  menu bar when the window is closed, so hotkeys still work
- Follows each platform's design language: the system font, control
  density and corner radius of macOS on a Mac and of Fluent on Windows,
  in light or dark, following the desktop's own setting unless you pick
  one under **Appearance**
- **Record** button: capture a clip straight from your microphone into
  the board, without leaving the app
- Replay buffer: the last 30 seconds of your mic are always kept, so
  "Save last 30s" (or its hotkey) keeps something after it happened
- Add sounds in bulk: pick several files at once, or point it at a
  folder and take every clip in it
- All sounds live in one `Sounds/` folder
- Settings persist automatically between runs
- Runs from source (Python) or as a standalone executable — no Python
  required on the machine you run it on
- 100% free and open-source, no paywalled dependencies or services

## Download

Grab a pre-built executable from the [Releases](../../releases) page —
no Python or setup required, just download and run. Windows, macOS, and
Linux builds are published automatically for each tagged version (see
[Building a standalone executable](#building-a-standalone-executable)).

### Opening it the first time on macOS

The macOS build is signed ad-hoc rather than notarized — notarization
costs $99/year, which this project's free-and-open-source rule rules
out — so Gatekeeper blocks it the first time. Right-click the app in
Finder and choose Open, then Open again in the dialog. If the dialog
only offers OK, the app is quarantined and has to be cleared from the
terminal:

```
xattr -dr com.apple.quarantine /Applications/soundboard.app
```

(Point it at wherever you put the app.) This applies to each new
version you download in a browser; the in-app updater fetches without
a browser, so what it downloads is not quarantined.

## Running from source

Requirements: Python 3.9+ with a current Tk. On macOS, the Python that
ships with Apple's Command Line Tools has an outdated Tk that shows a
blank window; use Homebrew instead (`brew install python@3.12 python-tk@3.12`).

0. Press the **?** at the top right, on the tab strip's row: it opens a
   step-by-step setup guide for your system, with the same instructions
   as below and screenshots of the app. It can stay open while you
   follow along.
1. Set up a virtual audio device for your OS (see below).
2. Install dependencies:

   ```
   pip install -r requirements.txt
   ```

3. Run:

   ```
   python main.py
   ```

### Virtual audio device by platform

The app mixes your microphone and your sound clips itself, so you only
need a virtual cable to carry that combined audio into Discord/games —
no separate OS-level mixer or loopback routing is required.

**Windows** — install [VB-CABLE](https://vb-audio.com/Cable/) (free) or the
open-source [VirtualAudioCable by frgnca](https://github.com/frgnca/VirtualAudioCable).

**macOS** — install [BlackHole](https://github.com/ExistentialAudio/BlackHole)
(free, open-source).

On Windows and macOS, Soundboard warns you on its own tab while no cable
is installed, with a button that opens the download page: without one the
mix stays on your computer — you hear the clips, Discord and games don't.

**Windows and macOS:** pick your real microphone as the **input** device
and the virtual cable as the **output** device in Soundboard, then select
the virtual cable as your microphone in Discord/games.

**Linux** — no driver needed, but Soundboard needs the PortAudio library
(the app tells you if it's missing):

```
sudo apt install libportaudio2      # Debian/Ubuntu
sudo dnf install portaudio          # Fedora
sudo pacman -S portaudio            # Arch
```

PulseAudio/PipeWire can create the virtual cable. The first command makes
a "Soundboard" output; the second turns what's played into it into a
"Soundboard_Mic" microphone that Discord/games can select:

```
pactl load-module module-null-sink sink_name=soundboard sink_properties=device.description=Soundboard
pactl load-module module-remap-source master=soundboard.monitor source_name=soundboard_mic source_properties=device.description=Soundboard_Mic
```

These last until you log out; add them to your PulseAudio/PipeWire
startup config to keep them.

Soundboard can't list PulseAudio/PipeWire devices by name, so the routing
is done in `pavucontrol` (install it from your package manager):

1. In Soundboard's **Settings** tab (or behind the **Settings** button on
   the Soundboard tab), set both **Microphone** and **Virtual mic output**
   to `pulse` (or `default` if there's no `pulse`).
2. Play a sound. In pavucontrol's **Playback** tab, find Soundboard's
   stream and switch it to **Soundboard**.
3. In pavucontrol's **Recording** tab, switch Soundboard's stream to your
   real microphone.
4. In Discord/games, select **Soundboard_Mic** as your microphone.

pavucontrol remembers these choices for next time. "Hear soundboard" may
not work on Linux, because its stream can end up routed to Soundboard
too; if so, leave it off.

## Where your board is kept

A built app keeps `soundboard_config.json` and your `Sounds/` folder in
the standard per-user location:

| | |
| --- | --- |
| Windows | `%APPDATA%\Soundboard` |
| macOS | `~/Documents/Soundboard` |
| Linux | `~/.local/share/Soundboard` |

So the executable can be moved, replaced by an update, or run straight
out of a download folder without your board going with it. Running from
source, everything stays in the project folder as before.

Older builds kept both beside the executable. If you have a board there,
it is copied across the first time a newer build starts — copied, not
moved, so the old folder stays exactly as it was until you delete it
yourself.

## Usage

The device pickers, volumes, mic options, startup and appearance all live
on the **Settings** tab. The same panel opens under the **Settings**
button on the Soundboard tab, so the board itself keeps the window.

- **Microphone (input):** your real microphone — this is what gets mixed
  with sound clips and sent onward.
- **Virtual mic output:** the virtual cable that Discord/games should use
  as their microphone input. Pick `(none)` to disable a side if you don't
  need it (e.g. no mic passthrough).
- **Level meters:** the thin bar under each device shows its current
  level. The mic meter moves even while muted or while push-to-talk
  isn't held, but goes grey instead of orange - so a mic that isn't
  working looks different from one that's simply muted. A meter turns
  red when the signal is close to clipping.
- **Test:** plays a short tone through the virtual mic output. The output
  meter should move; anyone listening to that cable should hear it. Use
  it to confirm routing before going live.
- **Refresh devices:** rescans your audio devices, e.g. after plugging in
  a headset or installing a virtual cable, without restarting the app.
  A selected device that isn't connected is shown in red. If the virtual
  mic output disconnects while you're using it, the app tries to
  reconnect it for 2 minutes.
  While no virtual cable is installed at all, a warning says so and
  offers the download page for your platform; it goes away once the cable
  is installed and the devices are refreshed.
- **Headphones (monitor):** which device Preview and "Hear soundboard"
  play on. Left at "(system default)" it follows whatever your system's
  default output is, which is what it has always done; pick a device to
  pin it to your headphones instead, so previewing works even while the
  system default is something else. Picking the virtual mic output here
  leaves nowhere separate to preview on, and a warning says so. A chosen
  device that isn't plugged in falls back to the system default rather
  than taking the monitor away.
- **Hear soundboard:** when checked, clips also play on the monitor
  device above (by default your speakers/headphones) so you know what's
  being triggered. Your mic isn't sent there unless **Hear yourself** is
  on. If the
  virtual mic output is itself the monitor device (e.g. no virtual cable
  installed), you'll hear the main mix regardless of this setting.
- **Voice:** changes your live microphone for everyone listening. The
  slider is how strong the effect is; for Deep, High and Pitch it's how
  far your voice is shifted, in semitones. **Set voice key** gives the
  voice showing in the menu a hotkey: press it to switch to that voice,
  press it again to go back to normal. Pick None first to set a key that
  always goes back to normal.
- **Hear yourself:** plays your processed voice on the monitor device so
  you can check how it sounds, a moment late. It works while you're muted,
  so you can try a voice before the call hears it. Wear headphones, since
  speakers would feed back. It's always off when the app starts.
- **Duck under clips:** off until you switch it on, in the Mic row of the
  settings. While any clip is playing your microphone drops by the amount
  on the slider and comes back when the clip ends, ramped so your voice
  doesn't click in and out. The slider runs from -3 dB to the far end,
  **Mute**, which silences the mic under a clip entirely. Only what goes
  down the cable is ducked - clips still reach your own headphones at
  full level through "Hear soundboard".
- **Match clip levels:** off until you switch it on. Every clip is
  measured when it joins the board - imported, recorded, downloaded,
  spoken or saved from the editor - and matching plays them all at one
  perceived level instead of at whatever each file was mastered at. Each
  sound's own volume stays a trim on top, so a board you have already
  balanced by hand keeps its balance.
  **Measure my voice** listens for five seconds and matches clips to the
  voice they are mixed with; without it they land at -16 LUFS. A clip
  edited outside Soundboard can be measured again from **More >
  Re-measure loudness**.
- "Add sound" to pick an audio file (wav, flac, ogg, mp3); it's copied
  into the `Sounds/` folder.
- The checkbox next to each sound toggles it on/off — unchecked sounds
  keep their hotkey assignment but won't respond to it until re-enabled.
- "Hotkey" to assign a global hotkey that plays it from anywhere, even
  while the app is unfocused. Press the key combination (e.g. Ctrl+Alt+1)
  and click Save; Esc stops recording so you can type it instead (e.g.
  `<ctrl>+<alt>+1`), and Clear removes it. Letter, number and symbol keys
  need a modifier so they don't fire while you type. The middle and side
  mouse buttons work too, with or without a modifier: press one while
  recording, or type `<mouse_middle>`, `<mouse_back>` or
  `<mouse_forward>`. Left and right are left alone. A hotkey is never
  swallowed: the game or app you're in still gets the key as well.
- **Board keys** in the settings belong to the board rather than to one
  sound, so they work the same in every profile. **Random sound** plays
  anything in the profile that's switched on, never the same one twice
  running. **Next/Previous profile** switch boards. **Sound 1** to
  **Sound 10** play whatever is at that place in the profile, in the order
  Previous and Next follow, so sorting or searching doesn't change them.
  For a random pick from a few particular clips, put them in one entry
  with **Add clips...** and give that entry a hotkey.
- "Play" to trigger a sound manually (works even if it's unchecked). A
  thin bar under the row (or tile) shows how far a playing sound has got,
  and a "Stop" button appears next to Play while it runs. "Stop" is also
  in the right-click/More menu, which is how you stop a sound in Grid
  view.
- **Preview** in a sound's right-click/More menu plays it on the monitor
  device only, never down the virtual cable, so you can check the next
  cue without the call hearing it. It isn't counted as a play and doesn't
  move Next/Previous; "Stop preview" appears in the same menu while one
  is running. Set which device it uses under **Headphones (monitor)** in
  the settings - with the monitor and the virtual mic output on the same
  device there is nowhere separate to play it and it would be heard.
- **Fades...** in a sound's More menu sets its fade in, its fade out and,
  for a looping sound, a crossfade at the wrap so a loop that wasn't cut
  at a zero crossing doesn't tick once a bar. All default to none, so
  sounds behave exactly as before until you set one.
- **Stopping:** in the settings, "Fade out instead of cutting" makes
  stopping a sound and "Stop all" fade rather than cut, over the length
  on the slider (80 ms by default, up to 2 seconds). Off until you switch
  it on, and the length is kept while it's off.
- "Loop" in the same menu makes a sound repeat until stopped; looping
  sounds are marked "(loop)" on the board. Turning Loop off stops the
  repeat straight away rather than waiting for the current pass to end.
- **Profile:** each profile is its own board - its own sounds, hotkeys,
  order and per-sound volumes. Your devices, mic settings, push-to-talk
  and the mic/soundboard volumes are shared, so switching profiles never
  changes your audio routing. **Manage** creates, renames, duplicates or
  deletes one; the last profile can't be deleted, and deleting one never
  deletes the sound files. Because hotkeys are per profile, the same key
  can play something different in each. Switching stops whatever the old
  profile was playing.
- Type in **Search sounds...** to filter the list. **List/Grid** switches
  between rows and big buttons (click to play; right-click for options).
- Drag a row by its `::` handle to reorder it. **More** has Rename, Move
  up/down and Remove; double-clicking a name also renames it.
- "Remove" (under More) takes a sound off the board and stops it if it's playing. For
  files in `Sounds/`, it asks whether to delete the file too.
- Adding or downloading something that's already on the board doesn't
  create a second entry.
- A sound listed in red with "(file missing)" points at a file that's
  been moved or deleted since it was added.
- Playing a sound that's already playing restarts it from the beginning.
- **Mic volume / Soundboard volume:** 0–200%. Each sound also has its own
  volume slider. A limiter keeps the combined output from distorting.
- **Monitor volume:** how loud clips are on your own speakers/headphones
  ("Hear soundboard" and Preview), in place of the soundboard volume, so
  you can hear them clearly while the call gets them quieter. It starts at
  whatever your soundboard volume was.
- New sounds start at 20%, because clips are usually mastered much louder
  than a voice and full volume is how people deafen a call the first time
  they press a button. Turn a sound up once and it stays there. Sounds
  already on your board are not touched. In grid view the slider is under
  "Volume..." in a tile's right-click menu.
- **Mute mic** silences your voice while sounds keep playing; "Set mute
  hotkey" toggles it from anywhere. **Push to talk** only sends your voice
  while the talk key is held (set it with "Set talk key"); sounds always
  play. The label under them shows whether your mic is live.
- **Stop all** silences every playing sound. "Set stop hotkey" assigns a
  global hotkey for it. The app won't let two actions share a hotkey.
- **Chat app set to push to talk:** a game or chat app that only opens the
  channel while you hold its talk key would otherwise swallow every clip.
  Under **Chat app** in the settings, tick "Hold its talk key while a clip
  plays" and set the key that app talks on - the board presses and holds
  it for as long as something is playing, and lets go when it stops,
  including on "Stop all" and when the app quits. Choose **Hold** for a
  normal talk key or **Tap** for one that toggles the channel, and use
  **Lead** and **Tail** if the app opens a moment late and clips the start
  of a sound. The key must be one the soundboard itself does not use, and
  on macOS sending keys needs Accessibility permission (Privacy &
  Security > Accessibility) - the line under the setting says when it is
  missing. Leaving it off, the alternative is still the game's
  open-mic/voice-activation mode, or holding the key yourself.
- If something goes wrong, the app shows an error and writes details to
  `soundboard_error.log` next to your settings. If the settings file is
  damaged, it's kept as `soundboard_config.json.broken` and the app starts
  with defaults.
- **Others hear their own voices back:** PC audio is getting into your
  virtual mic. Make sure your system's default playback device and
  Discord's **Output Device** are your speakers/headphones, not the
  virtual cable (`CABLE Input`, BlackHole), and that **Microphone** in
  Soundboard is your real mic, not `CABLE Output` or `Stereo Mix`. The
  app shows a red warning when it detects either problem.
- **Download tab:** paste a video/clip URL and click "Download as MP3".
  The audio is saved into `Sounds/` (the file name includes the video's
  ID) and added to the board. To keep only part of a long video, fill in
  Start and/or End (e.g. `1:30`, `1:02:03` or `90`); the time range is
  added to the file name. A progress bar shows the download, and Cancel
  stops it and removes the partial file (conversion to MP3 can't be
  cancelled). Live streams aren't supported. Only download
  content you have the right to use; downloading may be against the
  source site's terms of service. The tab shows the built-in downloader's
  version. Sites change often, so if downloads start failing, get the
  latest release (or run `pip install -U yt-dlp` when running from source).
- **Search Freesound** (Download tab): needs your own API key, which is
  free. Click "Get a key", sign in to Freesound, fill in the form and
  paste what it lists under "Client secret/Api key". The key is kept in
  `soundboard_config.json` and sent only to Freesound's search, so leave
  that file out of anything you share; board files and bundles never
  contain it. Preview plays to your monitor device, not to the call, and
  covers the first few minutes of a long recording. Add downloads
  Freesound's high quality MP3 version. Each result shows its licence:
  CC0 asks for nothing, CC BY asks you to credit the author, and CC BY-NC
  also rules out commercial use. Right-click the sound on your board and
  choose Credit... for a line ready to paste. Freesound's API itself is
  free for non-commercial use only.
- **Sound Editor tab:** pick a sound (or browse for any file), drag the
  Start/End sliders to trim it (at least 0.05 s is kept), adjust Bass
  (-36 to +36 dB), click Preview to listen (Stop ends the preview), then
  "Save as new sound" to write a new WAV into `Sounds/` and add it to the
  board. The fades can be as long as half the selection, so a long clip
  can fade for as long as you like.

  **Pitch** shifts the clip in semitones, up to two octaves either way,
  and **Speed** makes it faster or slower, from a quarter speed to four
  times. By default they are independent: a clip can be a fifth higher
  and still last exactly as long, or play at half speed in the original
  key. Tick **Tape** to tie them together the way speeding up or slowing
  down a tape does, which is what the pitch slider used to do on its own
  (+12 st is then twice as fast and half as long).

  Moving pitch and speed apart is done with a phase vocoder, which is
  very good on voices and most soundboard material but smears sharp
  drum hits at extreme settings. Tape mode doesn't use it at all, so
  it stays the cleanest option when you want both to move together.

  Under **Effects**:

  | | |
  | --- | --- |
  | **Treble** / **Mid** | the rest of the tone controls: a high shelf at 4 kHz and a peak at 1 kHz, both -36 to +36 dB |
  | **Drive** | overdrive - pushes the clip into a soft saturation, loud and dirty |
  | **Robot** | ring modulation, a metallic rasp that gets harsher the higher you take it |
  | **Echo** | repeats a quarter of a second apart, each quieter than the last; the clip gets longer so the tail can die away |
  | **Stutter** | holds each slice and plays it twice, so the clip glitches without changing length |
  | **Width** | mono at 0, untouched at 1, exaggerated stereo above that |
  | **Telephone** | keeps only 300-3000 Hz, so it sounds like a phone line |
  | **Reverse** | plays it backwards |

  They stack in a fixed order: tone, then drive and robot, then width and
  stutter, with the echo last so it repeats the finished clip. Everything
  is previewed before you save, and the source file is never touched.

  **Too loud** decides what happens when the settings push the clip past
  full volume, which a big bass or volume boost easily does:

  | | |
  | --- | --- |
  | **Keep clean** | turns the whole clip down just enough to fit, so nothing distorts (the default) |
  | **Let it clip** | shears the peaks off at full scale: loud and nasty |
  | **Soft clip** | bends the peaks over instead, the way a distortion pedal does: loud and dirty, but still musical |

  Clean is the safe one, but it also gives away the loudness: the same
  bass boost comes out roughly three times quieter than letting it clip.
  The original file is never changed, whichever you pick.

### Playing a long clip

A clip longer than a meme needs more than play and stop:

- **Pause** holds everything that is playing and keeps its place;
  pressing it again carries on from there. A held clip's progress bar
  goes grey rather than orange.
- **Seek** by dragging the progress bar on the clip's own row (or under
  its tile in grid view). Clicking a row that isn't playing does
  nothing - the bar is not a play button.
- **Previous** and **Next** step through the profile in board order,
  skipping anything switched off or whose file is missing, and wrap
  round at the ends.
- **Continuous** plays the profile as a list: when a clip ends, the next
  one starts. It stops at the end of the list rather than looping round,
  and only follows the clip the list is on - triggering something else
  by hand doesn't hijack the run.

Each of the three has its own global hotkey, set from the buttons on the
right of the same row.

### Sharing a board

The **Import / Export** tab moves a board between machines, in one of two
files.

A **board file** (`.sbboard`) is links. It lists each sound's name,
hotkey, volume and the link it was downloaded from, and whoever imports
it downloads their own copy from those links. The file is a few
kilobytes and nothing is redistributed.

A **bundle** (`.sbpack`) carries the audio as well: the list plus every
clip it plays, zipped. It is as big as the board, and it is the only way
to move clips that were recorded, edited or added from disk, because
those have no link to rebuild them from.

- **Export:** choose links only or with audio, then the active profile or
  all of them. The summary says what would travel - for links, how many
  sounds can be shared and which can't; for a bundle, how many clips and
  roughly how large the file will be.
- **Import:** pick a file and the links it contains are listed *before*
  anything is downloaded, so you can see what a file someone sent you
  would fetch. Choose whether it lands in a new profile or the one
  you're on, then Import. Each clip is downloaded in turn and can be
  cancelled; if a video has been taken down, that one is reported and
  the rest still import. A hotkey already used in the destination
  profile is dropped rather than shadowing the sound that has it. A
  bundle is recognised by what the file is rather than what it is
  called: its clips are listed the same way, then unpacked into your
  `Sounds/` folder under names of Soundboard's choosing, so nothing in
  a file someone sent you can write outside that folder.

### Backups

Soundboard copies `soundboard_config.json` into a `Backups/` folder
beside it once a day, and keeps the last seven. The **Backups** section
of the Import / Export tab lists them, takes one on demand, and restores
one.

Restoring brings back the profiles and sounds that backup held. Your
devices and other settings are left as they are, no audio file is
touched, and the board as it is now is backed up first - so restoring
the wrong day is itself undoable.

### Remote control

Other programs on the same computer can drive the board: a Stream Deck
plugin, an OBS script, a chat bot, a shell alias. It is off until you
switch it on, under **Remote control** in Settings.

It listens on `127.0.0.1` only - this computer, never the network -
whatever port it is on. There is no password, and that is why: a
soundboard anyone on the network can fire is not something a password
shipped inside the app would fix.

From a terminal, with the app running:

```bash
python main.py --play "Airhorn"     # or an index: --play 3
python main.py --stop-all
python main.py --volume 80          # the soundboard volume, in percent
python main.py --mute on            # the microphone; no value toggles
python main.py --profile "Gaming"
python main.py --next               # --previous, --pause
python main.py --status             # what is playing
python main.py --sounds             # what there is to play
python main.py --help
```

These talk to the window that is already open rather than starting a
second copy, and print the reply as JSON. The exit code is 0 when the
command worked.

A built executable takes the same flags. Windows builds are windowed
programs with no console attached, so there the reply may not appear in
your terminal even though the command ran - use the exit code, or the
socket directly.

#### Writing your own client

The channel is a TCP socket carrying one JSON object per line, and one
JSON object back per line. A line that does not start with `{`
closes the connection after the error reply. Any language that can open a socket can use
it:

```python
import json, socket

with socket.create_connection(("127.0.0.1", 8767)) as sock:
    sock.sendall(json.dumps({"command": "play", "sound": "Airhorn"}).encode() + b"\n")
    print(sock.makefile("rb").readline())
# {"ok": true, "index": 0, "name": "Airhorn"}
```

Every reply has `"ok"`. A failure carries `"error"` with a sentence you
can show to whoever is driving.

| Command | Takes | Does |
| --- | --- | --- |
| `ping` | | Answers with the app's version and the protocol number |
| `play` | `sound` or `index` | Plays it |
| `stop` | `sound` or `index` | Stops that one |
| `stop_all` | | Stops everything |
| `pause` | | Pauses, or lets a paused board go on |
| `next`, `previous` | | Steps through the board |
| `mute` | `value`: true, false, or leave it out to toggle | The microphone |
| `volume` | `value`: 0-150 | The soundboard volume, in percent |
| `profile` | `name` | Switches profile |
| `profiles` | | Lists the profiles and says which is active |
| `sounds` | | Lists the active profile's sounds with their indexes |
| `status` | | What is playing, and how far through |

A sound is addressed by `index` or by `sound` (its name, case
insensitive), and `index` wins if you send both. Indexes are positions
in the active profile counted from 0, in the profile's own order - a
search or a sort in the window does not move them, so a button you
bound once keeps firing the same clip. Names are not unique, so a name
that matches two sounds is refused with an error telling you to use the
index rather than guessing which you meant.

`protocol` in the `ping` reply is bumped if a command's meaning ever
changes. New commands and new fields do not bump it, so ignore fields
you do not know.

### Where your data is stored

`soundboard_config.json` and the `Sounds/` folder live:
- next to `main.py` when running from source
- next to the executable on Windows/Linux builds
- in `~/Documents/Soundboard` for the macOS app (macOS asks for
  permission to use Documents on first launch)

## Building a standalone executable

Install build dependencies and run PyInstaller:

```
pip install -r build-requirements.txt

COLLECT="--collect-data customtkinter --collect-all yt_dlp --collect-all imageio_ffmpeg --collect-all pystray"

# Windows
pyinstaller --onefile --windowed --icon assets/icon.ico --add-data "assets/icon.png;assets" $COLLECT --name soundboard main.py

# macOS
pyinstaller --onedir --windowed --icon assets/icon.icns --add-data "assets/icon.png:assets" $COLLECT --name soundboard main.py
plutil -insert NSMicrophoneUsageDescription -string "Soundboard uses your microphone." dist/soundboard.app/Contents/Info.plist
codesign --force --deep -s - dist/soundboard.app

# Linux
pyinstaller --onefile --windowed --add-data "assets/icon.png:assets" $COLLECT --name soundboard main.py
```

The executable is written to `dist/`. On macOS, build with `--onedir`:
a single-file `.app` doesn't open reliably and can't be allowed under
Input Monitoring. Build on each target OS to get a
native executable for it (PyInstaller does not cross-compile). The
`--collect-*` flags bundle CustomTkinter's theme files, yt-dlp's site
extractors and a portable ffmpeg. On macOS, the `plutil` line is required
for microphone access, and the app has to be re-signed after editing it.

A build of your own is ad-hoc signed too, so it needs the same
first-launch step as a downloaded one: see [Opening it the first time on
macOS](#opening-it-the-first-time-on-macos).

### Publishing a release

Pushing a version tag builds Windows, macOS, and Linux executables in CI
and publishes them as downloadable zips on the repo's [Releases](../../releases)
page (no need to check out the code or run Python):

```
git tag v0.1.0
git push origin v0.1.0
```

See `.github/workflows/build.yml`. Each release bundles the newest
yt-dlp and notes its version; `.github/workflows/check-ytdlp.yml` runs
weekly and opens an issue when a newer yt-dlp is out, as a reminder to
publish a release. Note: the repo must be public (or the
downloader needs read access) for others to reach the Releases page.

## Reporting a bug

"Report a bug" on the Soundboard tab, and the button on any error dialog,
open a window that shows the whole report before anything happens.
Nothing leaves your computer until you press Send.

A report contains what you type, an optional contact, the most recent
traceback from `soundboard_error.log`, the app version, your OS, the host
API, the names of the selected input and output devices, and how many
sounds are on your board. Folder names are replaced with `~` and no sound
file names are included.

Send needs the relay described in [relay/](relay/). Until one is deployed
it opens GitHub's prefilled "new issue" page in your browser (which needs
a GitHub account) and copies the report to your clipboard. Copy report
does the same without sending anything anywhere.

## Notes

- Audio is mixed at a fixed 48000 Hz. Each device uses its own channel
  count (mono or stereo) and audio is converted between them. If a device
  doesn't support 48000 Hz, opening it will show an error — pick a
  different device or check its properties in your OS's sound settings.
- On Windows, devices are listed once each, using WASAPI (full names,
  lower latency). If a device won't open with WASAPI, the app switches to
  MME (the older Windows audio system) and remembers that choice.
- On first run, the output defaults to a detected virtual cable
  (VB-CABLE, BlackHole) if one is installed.
- Devices are remembered by name, so plugging in new audio devices
  doesn't change your selection.
- Global hotkeys are handled via `pynput`. On Linux with Wayland, global
  hotkey capture may not work depending on your compositor (X11 works).
  On macOS, hotkeys need Input Monitoring permission (System Settings >
  Privacy & Security > Input Monitoring) for Soundboard, or for your
  terminal when running from source. The app asks once and shows a
  warning with an "Open settings" button while hotkeys are blocked;
  restart Soundboard after allowing it. Because the macOS build isn't
  notarized, each new version may need the permission granted again.
- Sounds live in profiles in `soundboard_config.json`. A config from
  before profiles is migrated on first run: everything it had becomes a
  profile called "Default", keeping its sounds, hotkeys and order.
- Sounds are stored in `soundboard_config.json` by filename, relative to
  `Sounds/`, so you can move the whole folder. Sounds added by older
  versions keep their absolute path; moving or renaming those files will
  show them as missing in the list.

## License

[MIT](LICENSE)
