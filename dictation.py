"""Dictation: types the transcribed text where the cursor is."""

import subprocess  # Runs other programs (like exec() / shell_exec() in PHP).
import threading  # Here only for threading.Event (a yes/no flag, see below).
import time  # Sleeping.

from evdev import ecodes  # The names and numbers of all keys (e.g. KEY_ENTER).

from input_devices import press_keys


class Dictation:
    """Pastes dictated text (clipboard + Ctrl+V) and presses Enter."""

    def __init__(self, virtual_keyboard, paste_keys):
        self.virtual_keyboard = virtual_keyboard
        self.paste_keys = paste_keys  # The paste shortcut, e.g. Ctrl+V.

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
