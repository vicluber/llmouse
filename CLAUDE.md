# CLAUDE.md

Context for Claude Code when working in this project. See `README.md` for the
user-facing documentation (setup, configuration, autostart, stop/restart).

## What this is

voice-type: push-to-talk dictation for the whole KDE Plasma (Wayland) desktop, fully local.
Hold a key or mouse button, speak, release: Whisper turns the speech into text and it is
pasted where the cursor is. Personal "lab" project of the user (not published).

## Branches

- `main`: dictation only (Right Ctrl / mouse back = dictate, mouse forward click = Enter,
  mouse forward hold = region screenshot via Spectacle, its `/tmp/voice-type/` path is pasted).
  While held, the app sends a virtual left button down/up so the drag draws the box;
  needs Spectacle's "Accept on click-and-release" (`useReleaseToCapture`) setting.
  The press is sent only after a KWin script reports Spectacle's window (a fixed wait
  was unreliable: the press went to the window below). The script also gives the focus
  back to the typing window before the path is pasted.
  Keep it simple: no LLM, no voice commands.
- `commands`: paused experiment with voice commands through a local LLM. It did not
  work well enough for the user. A future idea is a fixed list of spoken commands
  instead of an LLM. Fixes useful for dictation were moved to `main` by hand.
- Installing: `install.sh` in this repo (user's choice). NVIDIA only, no AMD/Intel support.

## Files (one job per file)

| File | Job |
|---|---|
| `main.py` | Starts the app, single-instance lock, freeze report, key/button loop, job worker (queue) |
| `config.py` | Reads `config.toml`, `PROJECT_DIR` |
| `audio.py` | Microphone (`Recorder`, handles "no microphone") and beeps |
| `input_devices.py` | Finds keyboards/mice, grabs the mice, virtual keyboard, `press_keys()` |
| `transcriber.py` | Whisper (faster-whisper, `large-v3-turbo`, GPU), writes `transcripts.log` |
| `dictation.py` | Pastes text (Klipper via `qdbus` + Ctrl+V), space between dictations, Enter, screenshot (Spectacle) + paste its path |
| `kwin_bridge.py` | Loads/unloads `kwin_screenshot.js` in KWin (`qdbus`), DBus listener (`jeepney`) for "OverlayReady" / "FocusRestored" |
| `kwin_screenshot.js` | KWin script used during one screenshot: reports Spectacle's window, restores the focus |
| `run.sh` | Sets `LD_LIBRARY_PATH` for the NVIDIA libs in `.venv`, starts `main.py` with full path |
| `install.sh` | Setup on Manjaro KDE: checks NVIDIA, pacman packages, `.venv`, `input` group, Spectacle setting, autostart file |

Not in git: `.venv/`, `models/` (Whisper), logs (`transcripts.log`, `voice-type.log`, `freeze.log`).

## Key decisions (do not undo without asking)

- **Keyboard stays natural**: it is only listened to, never grabbed. No new keyboard
  hotkeys (Right Shift, Alt, ...). New triggers go on the mouse buttons only.
- The mouse is grabbed and forwarded to a virtual copy, except our two side buttons.
  The mice are grabbed only after Whisper is loaded, so they do not freeze at startup.
- Everything inside the project folder / `.venv`. Nothing installed on the system
  (only exception: user in the `input` group).
- Known Whisper "prompt leakage" (it sometimes types the end of `initial_prompt`):
  accepted for now, fix only if it becomes frequent.
- Pasting uses `paste_keys`, set to Ctrl+Shift+V (user's choice): the terminal pastes
  plain text itself, and browsers paste without formatting. With Ctrl+V, agy read the
  clipboard itself and failed ("install wl-clipboard to paste images on Wayland").
  Do not install wl-clipboard for this.
- Autostart: `~/.config/autostart/voice-type.desktop` runs `run.sh` and deletes itself
  if the folder no longer exists. Console output goes to `voice-type.log`.

## Testing

- **Never start the app (`./run.sh`) to test**: the user's copy usually runs (autostart),
  and a second copy stops with "already running" (or worse, fights for the mouse).
  Test single modules with small `.venv/bin/python -c "..."` snippets, and check syntax
  with `.venv/bin/python -m py_compile <files>`. The user tests the real app.
- To stop the user's running copy only if they ask: `pkill -f voice-type/main.py`.

## How the user wants to work (important)

- The user is a technician who knows PHP, not Python. Code must be **heavily commented**
  in simple English, with PHP comparisons where helpful (existing files show the style).
- **Plan first, then wait for an explicit OK.** A problem report or a wish
  ("it's slow", "this fails") is NOT approval to change code: answer with a plan and wait.
- One small step at a time, strictly the requested scope. Show what changed, then stop.
- Questions get short answers only, no changes.
- Never invent facts about the user's system (apps, hardware): check first.
- The user does all git commits and pushes. Only remind them when it is a good moment.
- Documentation (README) is for anyone: no personal paths in it.
