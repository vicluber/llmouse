"""Dictation: types the transcribed text where the cursor is, and pastes screenshot paths."""

import os  # Files and folders (here: create a folder, check if a file exists).
import subprocess  # Runs other programs (like exec() / shell_exec() in PHP).
import threading  # Here only for threading.Event (a yes/no flag, see below).
import time  # Sleeping.

from evdev import ecodes  # The names and numbers of all keys (e.g. KEY_ENTER).

from input_devices import press_keys


class Dictation:
    """Pastes dictated text (clipboard + Ctrl+V) and presses Enter."""

    def __init__(self, virtual_keyboard, paste_keys, kwin_bridge):
        self.virtual_keyboard = virtual_keyboard
        self.paste_keys = paste_keys  # The paste shortcut, e.g. Ctrl+V.
        self.kwin_bridge = kwin_bridge  # Talks to KWin during screenshots (kwin_bridge.py).

        # A yes/no flag that both threads can use safely at the same time.
        # "Yes" (set) = the last thing that happened was a pasted dictation.
        # type_text() sets it; any other key or click clears it (main.py).
        self.last_was_dictation = threading.Event()

    def type_text(self, text):
        """Paste the text where the cursor is."""
        # If the last thing was a dictation (and nothing was typed or clicked since),
        # start with a space, so two dictations in a row do not stick together.
        if self.last_was_dictation.is_set():
            text = " " + text  # "+" joins strings in Python (PHP uses ".").

        self._paste(text)
        self.last_was_dictation.set()

    def press_enter(self):
        """Press Enter."""
        press_keys(self.virtual_keyboard, [ecodes.KEY_ENTER])
        self.last_was_dictation.clear()  # New line: the next dictation needs no space.

    def start_screenshot(self):
        """Start Spectacle's region selection, without waiting for it.

        Called by the main loop while the user holds the button (see main.py).
        Returns a pair: (the running Spectacle program, the file path of the image).
        finish_screenshot() later waits for it and pastes the path.
        """
        # The folder in /tmp is emptied at reboot, so old screenshots clean themselves up.
        # exist_ok=True: no error if the folder is already there (like mkdir -p).
        folder = "/tmp/voice-type"
        os.makedirs(folder, exist_ok=True)

        # A new file name every time, with the time in it, e.g. screenshot-14-05-33.png.
        file_path = f"{folder}/screenshot-{time.strftime('%H-%M-%S')}.png"

        # Load the KWin script first: it remembers the window you are typing in,
        # and reports when Spectacle's dimmed screen appears (see kwin_screenshot.js).
        self.kwin_bridge.load_script()

        # Runs this command, like you would in a terminal:
        #   spectacle --region --background --nonotify --output /tmp/voice-type/...png
        # --region      = the user drags a box with the left button
        # --background  = no Spectacle window, only the selection
        # --nonotify    = no "screenshot taken" popup
        # --output      = save the image in this file
        # subprocess.Popen() starts the program and returns at once, without waiting
        # (like proc_open() in PHP). The main loop must keep running: it passes the
        # mouse movement on, without it you could not drag.
        process = subprocess.Popen(
            [
                "spectacle",
                "--region",
                "--background",
                "--nonotify",
                "--output",
                file_path,
            ]
        )
        return process, file_path

    def finish_screenshot(self, process, file_path):
        """Wait until Spectacle is done, then paste the file path.

        Runs in the worker thread (see main.py), so the path is pasted after
        any text that was dictated before it.
        """
        # try / finally: the KWin script is unloaded at the end in every case
        # (image taken, cancelled, or an error).
        try:
            # Wait here until Spectacle has finished (image taken, or Esc pressed).
            process.wait()

            # No file = the user cancelled. Then there is nothing to paste.
            if not os.path.exists(file_path):
                print(f"{time.strftime('%H:%M:%S')} Screenshot cancelled.")
                return

            # Wait until KWin gave the focus back to the window you were typing in
            # (at most 1 second, so we never hang here), then a short moment more,
            # so the window is really ready to receive the paste.
            if not self.kwin_bridge.focus_restored.wait(timeout=1.0):
                print(f"{time.strftime('%H:%M:%S')}   KWin did not report the focus back, pasting anyway")
            time.sleep(0.1)

            print(f"{time.strftime('%H:%M:%S')} Screenshot: {file_path}")
            # Paste the path, with a space after it, so you can keep typing or dictating.
            self._paste(file_path + " ")
            # The space is already there: the next dictation must not add another one.
            self.last_was_dictation.clear()
        finally:
            self.kwin_bridge.unload_script()

    def forget_last_dictation(self):
        """Called on any other key or click: the cursor may have moved, so no space next time."""
        self.last_was_dictation.clear()

    def _paste(self, text):
        """Put the text in the KDE clipboard, then press the paste shortcut."""
        # Runs this command, like you would in a terminal:
        #   qdbus org.kde.klipper /klipper setClipboardContents "your text"
        # qdbus sends a message to Klipper (KDE's clipboard program): "set this text".
        # Each list item is one argument, so spaces or quotes in the text are no problem.
        # check=True: if the command fails, Python raises an error (an exception).
        subprocess.run(
            ["qdbus", "org.kde.klipper", "/klipper", "setClipboardContents", text],
            check=True,
        )
        time.sleep(0.1)  # Give the clipboard a moment before pasting (like usleep(100000)).

        # Now "press" the paste shortcut (Ctrl+V) with the virtual keyboard.
        press_keys(self.virtual_keyboard, self.paste_keys)
