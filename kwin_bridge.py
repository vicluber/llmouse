"""KWin bridge: loads the KWin script for screenshots, and listens to what it reports.

The KWin script (kwin_screenshot.js) runs inside KWin, KDE's window manager.
It tells us two things over DBus (the desktop's message system):
  "OverlayReady"   Spectacle's dimmed screen is on the screen now.
  "FocusRestored"  Spectacle closed, and the window you typed in has the focus again.
                   It also sends that window's app name, e.g. "org.kde.konsole".

DBus works a bit like a small local web server: our app registers a name
("org.voicetype.VoiceType"), and the KWin script calls methods on that name,
like a script calling a URL. Here we "answer" those calls.
"""

import subprocess  # Runs other programs (here: qdbus), like exec() in PHP.
import threading  # The listener runs in its own thread, so it never blocks the main loop.
import time  # Clocks.

# jeepney: a small DBus library, installed into .venv (see requirements.txt).
from jeepney import HeaderFields, MessageType, new_method_return
from jeepney.bus_messages import message_bus
from jeepney.io.blocking import open_dbus_connection

from config import PROJECT_DIR

# Our DBus name. It must match SERVICE in kwin_screenshot.js.
DBUS_NAME = "org.voicetype.VoiceType"

# The name KWin uses for our loaded script (to unload it later).
SCRIPT_NAME = "voice-type-screenshot"
SCRIPT_PATH = PROJECT_DIR / "kwin_screenshot.js"


class KwinBridge:
    """Loads/unloads the KWin script and receives its "OverlayReady" / "FocusRestored"."""

    def __init__(self):
        # Time when KWin reported "OverlayReady" (time.monotonic()), or None.
        # Written by the listener thread, read by the main loop.
        self.overlay_ready_at = None

        # A yes/no flag that both threads can use safely (see dictation.py for the same idea).
        # Set = KWin reported "FocusRestored". finish_screenshot() waits for it.
        self.focus_restored = threading.Event()

        # The app name of the window you were typing in (e.g. "org.kde.konsole"),
        # sent with "FocusRestored". "" = not known. dictation.py uses it to choose
        # between pasting the image path or the image itself.
        self.typing_app = ""

        # A script left over from a crash would still be loaded: remove it.
        self.unload_script()

        # Connect to the user's DBus ("session bus") and register our name.
        self.connection = open_dbus_connection(bus="SESSION")
        self.connection.send_and_get_reply(message_bus.RequestName(DBUS_NAME))

        # Start the listener in its own thread. daemon=True: it stops when the app quits.
        listener = threading.Thread(target=self._listen, daemon=True)
        listener.start()

    def load_script(self):
        """Load the KWin script for one screenshot (and forget the old signals)."""
        self.overlay_ready_at = None
        self.focus_restored.clear()
        self.typing_app = ""

        # Like typing in a terminal:
        #   qdbus org.kde.KWin /Scripting org.kde.kwin.Scripting.loadScript <file> <name>
        #   qdbus org.kde.KWin /Scripting org.kde.kwin.Scripting.start
        # loadScript only loads it, start runs it.
        # capture_output=True: do not print qdbus' answer (the script number) in our log.
        self.unload_script()
        subprocess.run(
            ["qdbus", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting.loadScript",
             str(SCRIPT_PATH), SCRIPT_NAME],
            capture_output=True,
        )
        subprocess.run(
            ["qdbus", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting.start"],
            capture_output=True,
        )

    def unload_script(self):
        """Remove the KWin script again (no error if it is not loaded)."""
        subprocess.run(
            ["qdbus", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting.unloadScript",
             SCRIPT_NAME],
            capture_output=True,
        )

    def _listen(self):
        """Runs in its own thread, forever: receive the calls from the KWin script.

        The "_" at the start of the name means "only used inside this class",
        like a private method in PHP.
        """
        while True:
            # Wait here until a DBus message arrives.
            message = self.connection.receive()

            # We only care about method calls (not replies or other messages).
            if message.header.message_type != MessageType.method_call:
                continue

            # The method name, e.g. "OverlayReady".
            # .get(key) is like $array[key] ?? null in PHP.
            method = message.header.fields.get(HeaderFields.member)
            # The argument the script sent: a window class (app name).
            # For "OverlayReady" it is Spectacle's, e.g. "org.kde.spectacle".
            # For "FocusRestored" it is the window you were typing in, e.g. "org.kde.konsole".
            window_class = message.body[0] if message.body else ""

            if method == "OverlayReady":
                # Spectacle shows one window per screen: only the first one counts.
                if self.overlay_ready_at is None:
                    self.overlay_ready_at = time.monotonic()
                    print(f"{time.strftime('%H:%M:%S')}   KWin: overlay ready ({window_class})")
            elif method == "FocusRestored":
                if not self.focus_restored.is_set():
                    # Store the app name BEFORE setting the flag: finish_screenshot()
                    # reads it as soon as the flag is set.
                    self.typing_app = window_class
                    print(f"{time.strftime('%H:%M:%S')}   KWin: focus restored ({window_class})")
                self.focus_restored.set()

            # Answer the call ("OK, received"), so KWin does not wait for an answer.
            self.connection.send(new_method_return(message))
