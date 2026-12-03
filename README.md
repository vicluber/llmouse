# voice-type

Push-to-talk dictation for the whole desktop. Hold **Right Ctrl** (or the mouse
**back** button), speak, release: the text is pasted where your cursor is, in any app.
The mouse **forward** button presses Enter (click) or takes a screenshot (hold).

Speech-to-text runs locally with Whisper (`large-v3-turbo`) on the NVIDIA GPU.
No cloud, no API key, no cost. Spanish, English and many other languages work.

## How it works

1. You hold Right Ctrl or the mouse back button. The app opens the microphone.
2. A high beep plays when the microphone is ready. Start speaking.
3. You release the key/button. A low beep plays.
4. Whisper converts the audio to text (about 1 second on a GTX 1080).
5. The text is put in the KDE clipboard and the app presses Ctrl+V for you.
6. The text is also saved in `transcripts.log`.

The mouse forward button presses Enter, after any text that is still being transcribed.

Hold the forward button to take a screenshot of a region: after a moment the screen
dims, keep holding and move the mouse to draw the box, release to take the image
(Esc cancels). The image is saved in `/tmp/voice-type/` (emptied at reboot) and its
path is pasted where the cursor is. Tools like Claude Code read the image from that
path, so it is attached to your prompt.
Needs Spectacle (the KDE screenshot app) with its setting "Accept on click-and-release"
turned on.

The keyboard is only listened to, not blocked: Right Ctrl shortcuts
(like Right Ctrl+C) still work and are ignored by the app.

The mouse is taken over while the app runs: all its events go through the app
to a virtual copy, except the back/forward buttons (so they no longer go back/forward
in the browser). Linux gives the mouse back automatically when the app ends,
also after a crash or a power cut.

## Requirements

- **Manjaro KDE** (or another Arch-based Linux) with **KDE Plasma 6 on Wayland**
- **An NVIDIA card** with about 3 GB free video memory and the NVIDIA driver installed.
  This is required: Whisper (faster-whisper) only runs on NVIDIA cards (CUDA).
  AMD and Intel graphics are not supported.
- About 4–5 GB disk space (2.5 GB `.venv`, 1.6 GB model)

Everything else is set up by `install.sh` (see [Setup](#setup)).

## Start / stop

From the project folder:

```bash
./run.sh
```

Stop it with Ctrl+C in that terminal.

Restart the app after changing `config.toml` or the code.

## Autostart, stop and restart

The app starts by itself when you log in to KDE, through the file
`~/.config/autostart/voice-type.desktop` (visible in System Settings → Autostart,
where you can turn it off or remove it).

- It runs `run.sh` of the project folder, in the branch that is checked out at that moment.
- There is no terminal: the console output goes to `voice-type.log` (overwritten at every login).
- If the project folder no longer exists (deleted or moved), the autostart file
  **deletes itself** at the next login, so no broken entry is left behind.
  After moving the folder, run `./install.sh` again to create it with the new path.
- Only one copy can run at a time: a second one stops with "voice-type is already running".

**Stop it** (without a terminal, for example after autostart):

```bash
pkill -f voice-type/main.py
```

Linux then gives the mouse back and removes the virtual devices.

**After editing the app** (code or `config.toml`):

```bash
pkill -f voice-type/main.py   # 1. stop the running copy
./run.sh                      # 2. start it in a terminal to see the console, test, Ctrl+C when done
setsid ./run.sh > voice-type.log 2>&1 &   # 3. start it again in the background, like autostart
```

Step 3 is optional: the next login starts it anyway.

**If the app hangs** (for example the mouse freezes), run:

```bash
pkill -USR1 -f voice-type/main.py
```

The app keeps running and writes where it is stuck into `freeze.log`.

## Configuration (`config.toml`)

| Setting | What it does |
|---|---|
| `hotkeys` | Keys or mouse buttons to hold while speaking, any of them works (default `["KEY_RIGHTCTRL", "BTN_SIDE"]`) |
| `enter_button` | Mouse button that presses Enter on click and takes a screenshot on hold (default `BTN_EXTRA`, the forward button) |
| `screenshot_hold_seconds` | Hold the Enter button at least this long for a screenshot (default `0.5`) |
| `screenshot_overlay_seconds` | Small extra wait after KWin reports Spectacle's dimmed screen, before the box starts (default `0.1`) |
| `min_hold_seconds` | Shorter presses are ignored (default `0.3`) |
| `sounds` | Beeps on start and stop (`true` / `false`) |
| `language` | `"es"`, `"en"`, or `"auto"` to detect it every time |
| `initial_prompt` | Example text in your own style and words. Whisper copies its style and spelling (for example "Claude", "TYPO3"). Write an example, not an instruction. |
| `model` | Whisper model (default `large-v3-turbo`) |
| `compute_type` | `int8_float32` is fast on older GPUs like the GTX 1080 |
| `beam_size` | `1` = fastest, `5` = a bit more accurate |
| `paste_keys` | Keys pressed to paste. Terminals like Konsole need `["KEY_LEFTCTRL", "KEY_LEFTSHIFT", "KEY_V"]` |

## Setup

From the project folder:

```bash
./install.sh
```

It asks for your password when something must be installed. It:

1. Stops if no working NVIDIA driver is found (`nvidia-smi`).
2. Installs missing packages with `pacman`: `spectacle` (screenshots), `qt5-tools`
   (`qdbus`, to talk to Klipper and KWin), `uv` (Python environment), `portaudio` (microphone).
3. Creates `.venv` and installs the Python libraries from `requirements.txt`
   (including the NVIDIA libraries, inside `.venv`, not on the system).
4. Adds your user to the `input` group, so the app can read the keyboard and mouse.
5. Turns on Spectacle's setting "Accept on click-and-release".
6. Creates the autostart file (see below).

Then log out and log in again (needed for the `input` group). The app starts by itself.
You can run `install.sh` again at any time: steps that are already done are skipped.

The Whisper model is downloaded to `models/` the first time the app starts.

## Files

| File | What it is |
|---|---|
| `main.py` | Starts the app and connects the parts (the key/button loop) |
| `config.py` | Reads `config.toml` |
| `audio.py` | Microphone recording and beeps |
| `input_devices.py` | Keyboards, mice, virtual keyboard |
| `transcriber.py` | Whisper: audio to text, and the log |
| `kwin_bridge.py` | Loads the KWin script during a screenshot and receives its messages (DBus) |
| `kwin_screenshot.js` | KWin script: reports when Spectacle is shown, gives the focus back afterwards |
| `dictation.py` | Pastes the text, presses Enter, takes screenshots and pastes their path |
| `run.sh` | Start script (sets the path to the NVIDIA libraries in `.venv`) |
| `install.sh` | Setup: packages, `.venv`, `input` group, Spectacle setting, autostart |
| `config.toml` | Settings |
| `requirements.txt` | Python packages |
| `transcripts.log` | All dictated texts, with date, language and time taken |
| `voice-type.log` | Console output when the app is started by autostart |
| `freeze.log` | Where the app was stuck, written on `pkill -USR1 -f voice-type/main.py` |
| `.venv/` | Python virtual environment |
| `models/` | Downloaded Whisper model |

## Known limits

- Bluetooth headphones need 1–2 seconds to switch to microphone mode. Wait for the high beep.
- No microphone (headphones not connected): a very low beep, nothing is typed.
  It works again as soon as the microphone is there, no restart needed.
- Each dictation replaces the clipboard (the old item stays in Klipper's history).
- Very short dictations (one word) can be detected as the wrong language.
  Set `language` to `"es"` or `"en"` if this happens often.

## Remove everything

Delete the project folder (it contains `.venv/`, `models/` and everything else), then:

```bash
sudo gpasswd -d $USER input
```
