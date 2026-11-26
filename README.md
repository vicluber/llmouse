# voice-type

Push-to-talk dictation for the whole desktop. Hold **Right Ctrl**, speak, release:
the text is pasted where your cursor is, in any app.

Speech-to-text runs locally with Whisper (`large-v3-turbo`) on the NVIDIA GPU.
No cloud, no API key, no cost. Spanish, English and many other languages work.

## How it works

1. You hold Right Ctrl. The app opens the microphone.
2. A high beep plays when the microphone is ready. Start speaking.
3. You release Right Ctrl. A low beep plays.
4. Whisper converts the audio to text (about 1 second on a GTX 1080).
5. The text is put in the KDE clipboard and the app presses Ctrl+V for you.
6. The text is also saved in `transcripts.log`.

The app only listens to the key, it does not block it: Right Ctrl shortcuts
(like Right Ctrl+C) still work and are ignored by the app.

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
| `hotkey` | Key to hold while speaking (default `KEY_RIGHTCTRL`) |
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
| `voice_type.py` | The app |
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
