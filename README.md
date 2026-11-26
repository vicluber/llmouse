# voice-type

Push-to-talk dictation for the whole desktop. Hold **Right Ctrl** (or the mouse
**back** button), speak, release: the text is pasted where your cursor is, in any app.
The mouse **forward** button presses Enter.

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

The keyboard is only listened to, not blocked: Right Ctrl shortcuts
(like Right Ctrl+C) still work and are ignored by the app.

The mouse is taken over while the app runs: all its events go through the app
to a virtual copy, except the back/forward buttons (so they no longer go back/forward
in the browser). Linux gives the mouse back automatically when the app ends,
also after a crash or a power cut.

## Requirements

- Linux with **KDE Plasma on Wayland** (the clipboard is set through Klipper with `qdbus`)
- **NVIDIA GPU** with about 3 GB free video memory and the NVIDIA driver installed
  (CUDA libraries are installed inside `.venv`, not on the system)
- **Python 3** and [`uv`](https://github.com/astral-sh/uv)
- **PortAudio** (`libportaudio.so`, usually already installed)
- Your user in the **`input` group**, so the app can read the keyboard
- Write access to `/dev/uinput` (KDE gives it to the logged-in user), to press Ctrl+V
- About 4–5 GB disk space (2.5 GB `.venv`, 1.6 GB model)

## Start / stop

From the project folder:

```bash
./run.sh
```

Stop it with Ctrl+C in that terminal.

Restart the app after changing `config.toml`.

## Configuration (`config.toml`)

| Setting | What it does |
|---|---|
| `hotkeys` | Keys or mouse buttons to hold while speaking, any of them works (default `["KEY_RIGHTCTRL", "BTN_SIDE"]`) |
| `enter_button` | Mouse button that presses Enter (default `BTN_EXTRA`, the forward button) |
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
uv venv .venv
uv pip install --python .venv/bin/python -r requirements.txt
sudo gpasswd -a $USER input   # then log out and back in
```

The Whisper model is downloaded to `models/` the first time the app starts.

## Files

| File | What it is |
|---|---|
| `main.py` | Starts the app and connects the parts (the key/button loop) |
| `config.py` | Reads `config.toml` |
| `audio.py` | Microphone recording and beeps |
| `input_devices.py` | Keyboards, mice, virtual keyboard |
| `transcriber.py` | Whisper: audio to text, and the log |
| `dictation.py` | Pastes the text, presses Enter |
| `run.sh` | Start script (sets the path to the NVIDIA libraries in `.venv`) |
| `config.toml` | Settings |
| `requirements.txt` | Python packages |
| `transcripts.log` | All dictated texts, with date, language and time taken |
| `.venv/` | Python virtual environment |
| `models/` | Downloaded Whisper model |

## Known limits

- Bluetooth headphones need 1–2 seconds to switch to microphone mode. Wait for the high beep.
- Each dictation replaces the clipboard (the old item stays in Klipper's history).
- Very short dictations (one word) can be detected as the wrong language.
  Set `language` to `"es"` or `"en"` if this happens often.

## Remove everything

Delete the project folder (it contains `.venv/`, `models/` and everything else), then:

```bash
sudo gpasswd -d $USER input
```
