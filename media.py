"""Media: starts the music/video again after a dictation.

Why is this needed? Bluetooth headphones have two modes:
  - good quality stereo sound, but the microphone is off ("a2dp")
  - microphone on, but phone-call sound quality ("headset")
When the app opens the microphone, the headphones switch to "headset" mode.
For the browser this looks like the audio device changed, so YouTube pauses.
After the recording the headphones switch back, but the video stays paused.

What we do:
  1. Before the microphone opens: remember which players are playing right now.
  2. After the recording: wait until the headphones are back in good-quality mode,
     then press "Play" on those players (only if they are paused now).
     A video you paused yourself before dictating stays paused.

How we talk to the players: MPRIS, a standard on Linux desktops. Every media
player (also Chrome, through KDE's browser integration) registers a DBus name like
"org.mpris.MediaPlayer2.<something>" and answers questions like "PlaybackStatus".
The media controls in KDE's system tray use the same thing.
We use jeepney for DBus (like kwin_bridge.py does).
"""

import json  # Reads the JSON that pactl prints (like json_decode() in PHP).
import subprocess  # Runs other programs (here: pactl), like exec() in PHP.
import threading  # The wait after a recording runs in its own thread.
import time  # Clocks and sleeping.

from jeepney import DBusAddress, Properties, new_method_call
from jeepney.bus_messages import message_bus
from jeepney.io.blocking import open_dbus_connection

# Every media player's DBus name starts with this.
MPRIS_PREFIX = "org.mpris.MediaPlayer2."

# Players we never touch: KDE Connect shows the players of your phone here.
# Pausing or playing on the phone is not our business.
IGNORED_PLAYERS = ["kdeconnect"]

# After the recording: how long to wait at most for the headphones to switch back.
HEADPHONES_TIMEOUT_SECONDS = 5.0

# A short extra wait after the switch back, so the browser is ready for "Play".
EXTRA_WAIT_SECONDS = 0.5


def playing_players():
    """Return the DBus names of all players that are playing right now (a list)."""
    playing = []
    # "with": the connection is closed at the end of the block (also on errors).
    with open_dbus_connection(bus="SESSION") as connection:
        # Ask DBus for all registered names (like listing all running services).
        reply = connection.send_and_get_reply(message_bus.ListNames())
        all_names = reply.body[0]

        for name in all_names:
            if not name.startswith(MPRIS_PREFIX):
                continue
            # any(...) = true if one of the ignored words is in the name.
            if any(ignored in name for ignored in IGNORED_PLAYERS):
                continue
            if _playback_status(connection, name) == "Playing":
                playing.append(name)  # Like $playing[] = $name; in PHP.
    return playing


def play_if_paused(names):
    """Press "Play" on each of these players, but only if it is paused now."""
    with open_dbus_connection(bus="SESSION") as connection:
        for name in names:
            # The player may be closed meanwhile (tab closed): then the status is "".
            if _playback_status(connection, name) != "Paused":
                continue
            address = _player_address(name)
            try:
                connection.send_and_get_reply(new_method_call(address, "Play"), timeout=1.0)
                print(f"{time.strftime('%H:%M:%S')}   Media: play again ({name})")
            except Exception as error:
                # One broken player must not stop the others.
                print(f"{time.strftime('%H:%M:%S')}   Media: could not play {name}: {error}")


def headphones_in_headset_mode():
    """True if a Bluetooth device is in "headset" mode now (microphone on, low quality)."""
    # Like typing in a terminal:  pactl -f json list cards
    # It prints all sound cards as JSON. For Bluetooth headphones,
    # "active_profile" is e.g. "a2dp-sink" (good quality) or "headset-head-unit".
    result = subprocess.run(
        ["pactl", "-f", "json", "list", "cards"], capture_output=True, text=True
    )
    try:
        cards = json.loads(result.stdout)
    except ValueError:
        return False  # pactl failed: do not wait for nothing.

    for card in cards:
        # .get(key, default) is like $card[key] ?? default in PHP.
        if card.get("name", "").startswith("bluez") and card.get("active_profile", "").startswith("headset"):
            return True
    return False


class MediaResumer:
    """Remembers the playing players before a recording and plays them again after it.

    main.py calls before_recording() just before the microphone opens,
    and after_recording() just after it is closed.
    """

    def __init__(self):
        # The players we paused (indirectly) and still have to play again.
        self.remembered = []
        # Counts the recordings. If a new recording starts while we still wait
        # to press Play, the older wait sees a new number and gives up
        # (otherwise Play would start the music in the middle of the new recording).
        self.recording_number = 0
        # A lock, because two threads use the two values above
        # (main loop and the waiting thread). Only one at a time may change them.
        self.lock = threading.Lock()

    def before_recording(self):
        """Remember which players are playing now (called before the microphone opens)."""
        try:
            playing = playing_players()
        except Exception as error:
            # DBus problem: no music resume this time, but dictation must still work.
            print(f"{time.strftime('%H:%M:%S')}   Media: could not ask the players: {error}")
            playing = []

        # "with self.lock:" = only this thread may run this block right now.
        with self.lock:
            self.recording_number += 1
            # Keep the players still waiting from the last recording, and add the new ones.
            for name in playing:
                if name not in self.remembered:  # Like !in_array() in PHP.
                    self.remembered.append(name)

    def after_recording(self):
        """Start the wait for the headphones in the background (called after the microphone closed)."""
        with self.lock:
            number = self.recording_number
            if not self.remembered:
                return  # Nothing was playing: nothing to do.

        # A thread, so the main loop does not wait (the mouse keeps working).
        # daemon=True: it stops when the app quits.
        thread = threading.Thread(target=self._play_later, args=(number,), daemon=True)
        thread.start()

    def _play_later(self, number):
        """Runs in its own thread: wait for good-quality mode, then press Play."""
        # Check every 0.2 seconds, at most HEADPHONES_TIMEOUT_SECONDS.
        give_up_at = time.monotonic() + HEADPHONES_TIMEOUT_SECONDS
        while headphones_in_headset_mode() and time.monotonic() < give_up_at:
            time.sleep(0.2)
        time.sleep(EXTRA_WAIT_SECONDS)

        with self.lock:
            if self.recording_number != number:
                return  # A new recording started meanwhile: it takes over the players.
            names = self.remembered
            self.remembered = []

        try:
            play_if_paused(names)
        except Exception as error:
            print(f"{time.strftime('%H:%M:%S')}   Media: could not play again: {error}")


def _player_address(name):
    """The DBus "address" of a player's controls (name + object path + interface)."""
    return DBusAddress("/org/mpris/MediaPlayer2", bus_name=name, interface="org.mpris.MediaPlayer2.Player")


def _playback_status(connection, name):
    """Ask one player: "Playing", "Paused" or "Stopped". Returns "" if it does not answer."""
    try:
        # Read the property "PlaybackStatus" (like reading $player->playbackStatus).
        message = Properties(_player_address(name)).get("PlaybackStatus")
        reply = connection.send_and_get_reply(message, timeout=0.5)
        # The answer is a "variant": a pair (type, value), e.g. ("s", "Playing").
        return reply.body[0][1]
    except Exception:
        return ""
