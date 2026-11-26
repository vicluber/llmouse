"""voice-type: hold a key, speak, release it, and the text is pasted where the cursor is.

The big picture (what happens, in order):
  1. main() starts: reads config.toml, finds the keyboards and mice, loads Whisper on the GPU.
  2. main() waits for keyboard and mouse events in an endless loop.
  3. Hotkey pressed (Right Ctrl or mouse "back")  -> Recorder starts recording the microphone.
  4. Hotkey released -> Recorder stops, the audio goes into a queue (a waiting line).
  5. A second thread (transcription_worker) takes audio from the queue,
     turns it into text with Whisper, saves it to the log, and pastes it.
  6. Enter button pressed (mouse "forward") -> an Enter goes into the same queue,
     so it is pressed after the text that was dictated before it.

Why a second thread: transcribing takes ~1 second. If main() did it, it could not
listen to the keyboard during that time. With two threads, both happen at the same time.

This text between triple quotes is a "docstring": Python's version of a /** ... */ block in PHP.
"""

# "import" is like "use" + autoload in PHP: it loads a module so we can use it.
# These first modules come with Python itself (the standard library):
import queue  # A thread-safe waiting line: one thread puts items in, another takes them out.
import selectors  # Waits on several devices at once and tells us which one has new data.
import subprocess  # Runs other programs (like exec() / shell_exec() in PHP).
import sys  # Access to the Python program itself; we use it to exit with an error message.
import threading  # Runs functions in parallel ("threads"). PHP normally has nothing like it.
import time  # Clocks, sleeping, and formatting dates.
import tomllib  # Reads .toml files (our config.toml), like parse_ini_file() in PHP.
from pathlib import Path  # File paths as objects: Path("a") / "b" gives "a/b".

# These modules were installed into .venv by us (see requirements.txt):
import evdev  # Reads the keyboard directly from Linux, and creates a virtual keyboard.
import numpy as np  # Fast math on big lists of numbers (audio is a big list of numbers).
import sounddevice as sd  # Records from the microphone and plays sounds.
from evdev import ecodes  # The names and numbers of all keys (e.g. KEY_RIGHTCTRL = 97).
from faster_whisper import WhisperModel  # Runs the Whisper speech-to-text model.
# "import X as Y" gives a short name: we write "np" instead of "numpy".
# "from X import Y" takes only one thing out of a module, so we can write "Y" instead of "X.Y".

# --- Constants ----------------------------------------------------------------
# Python has no "const" keyword. By convention, UPPERCASE names are never changed.

# __file__ is the path of this file (like __FILE__ in PHP).
# .resolve() makes it absolute, .parent is its folder (like dirname(__FILE__) / __DIR__).
PROJECT_DIR = Path(__file__).resolve().parent
LOG_FILE = PROJECT_DIR / "transcripts.log"  # Every dictated text is added here.

# Digital audio is a list of numbers ("samples"): the position of the sound wave,
# measured many times per second. 16000 per second (16 kHz) is what Whisper expects.
SAMPLE_RATE = 16000

BEEP_SAMPLE_RATE = 48000  # Normal rate for speakers and headphones.
START_BEEP_HZ = 880  # High beep (880 vibrations per second): the microphone is ready.
STOP_BEEP_HZ = 440  # Low beep: recording stopped.


# --- Beep sound -----------------------------------------------------------------
# "def" defines a function, like "function" in PHP. Python uses indentation
# (4 spaces) instead of { } to show what belongs inside the function.
def play_beep(frequency):
    """Play a short beep (0.1 s). The sound is generated here, no sound file is needed."""
    duration = 0.1  # seconds

    # t = the time of every sample: [0, 0.00002, 0.00004, ... 0.1] (4800 numbers).
    # np.linspace(start, end, how_many) creates evenly spaced numbers.
    t = np.linspace(0, duration, int(BEEP_SAMPLE_RATE * duration), endpoint=False)

    # A pure tone is a sine wave. numpy calculates it for all 4800 numbers at once
    # (no loop needed). 0.2 is the volume (1.0 would be the maximum).
    tone = 0.2 * np.sin(2 * np.pi * frequency * t)

    # Fade in and out over 10 ms, so the beep does not "click".
    # fade goes 0 -> 1 in the first 10 ms, stays 1, then goes 1 -> 0 in the last 10 ms.
    fade = np.minimum(1, np.minimum(t, duration - t) / 0.01)

    # Multiply tone by fade, convert to the number type the sound card wants, and play.
    # sd.play() does not wait: the function returns while the beep is still playing.
    sd.play((tone * fade).astype(np.float32), BEEP_SAMPLE_RATE)


# --- Config ---------------------------------------------------------------------
def load_config():
    """Read config.toml and return it as a dictionary (like an associative array in PHP)."""
    # "with open(...) as f:" opens the file and closes it automatically at the end
    # of the block, even if there is an error. "rb" = read binary (tomllib wants that).
    with open(PROJECT_DIR / "config.toml", "rb") as config_file:
        return tomllib.load(config_file)


# --- Keyboards and mice -----------------------------------------------------------
def find_input_devices(codes):
    """Return every keyboard or mouse that has at least one of these keys/buttons."""
    # On Linux every input device (keyboard, mouse, ...) is a file in /dev/input/,
    # like /dev/input/event18. Reading that file gives you its key presses.
    # Only users in the "input" group are allowed to read these files.
    devices = []  # An empty list (like [] in PHP).
    for path in evdev.list_devices():  # Like foreach (devices as path) in PHP.
        device = evdev.InputDevice(path)

        # capabilities() says what the device can send. EV_KEY = the list of its keys
        # (mouse buttons count as keys too).
        # .get(key, default) is like $array[key] ?? default in PHP.
        keys = device.capabilities().get(ecodes.EV_KEY, [])

        # any(...) is true if at least one code is in the device's keys.
        # "in" checks if a value is in a list, like in_array() in PHP.
        if any(code in keys for code in codes):
            devices.append(device)  # Like $devices[] = $device in PHP.
    return devices


# --- Microphone -----------------------------------------------------------------
# A class, like in PHP. Differences:
#   - The constructor is called __init__ (PHP: __construct).
#   - "self" is Python's $this. Every method gets it as its first parameter.
#   - self.chunks is like $this->chunks. No need to declare properties first.
#   - Create an object without "new": recorder = Recorder()
class Recorder:
    """Records from the default microphone between start() and stop()."""

    # "on_microphone_ready=None" is a parameter with a default value, like in PHP.
    # It receives a function (a "callback"). None is Python's null.
    def __init__(self, on_microphone_ready=None):
        self.chunks = []  # The recorded audio arrives in small pieces ("chunks").
        self.stream = None  # The open microphone connection, while recording.
        # Called once, when the first sound arrives from the microphone.
        # With Bluetooth headphones this can take 1-2 seconds after start().
        self.on_microphone_ready = on_microphone_ready

    # sounddevice calls this method by itself, many times per second, each time
    # with a new piece of audio (indata). We never call it ourselves.
    # The "_" at the start means "internal, only for this class" (like private in PHP,
    # but only a convention: Python does not block it).
    def _on_audio(self, indata, frames, time_info, status):
        # "not self.chunks" is true when the list is empty = this is the first piece.
        if not self.chunks and self.on_microphone_ready is not None:
            # Run it in a separate thread: this audio function must stay fast.
            # daemon=True: this thread does not keep the program alive when we quit.
            threading.Thread(target=self.on_microphone_ready, daemon=True).start()
        # .copy() because sounddevice reuses the same memory for the next piece.
        self.chunks.append(indata.copy())

    def start(self):
        """Open the microphone. From now on, _on_audio() receives the audio."""
        self.chunks = []  # Forget the previous recording.
        # Python lets you name the arguments (samplerate=..., channels=...),
        # like named arguments in PHP 8. channels=1 = mono.
        # callback=self._on_audio: we pass the method itself (without calling it),
        # so sounddevice can call it later.
        self.stream = sd.InputStream(
            samplerate=SAMPLE_RATE, channels=1, dtype="float32", callback=self._on_audio
        )
        self.stream.start()

    def stop(self):
        """Close the microphone and return all the recorded audio as one list of numbers."""
        self.stream.stop()
        self.stream.close()  # Closing it lets the headphones go back to normal mode.
        self.stream = None
        if not self.chunks:
            return np.zeros(0, dtype=np.float32)  # Nothing recorded: empty audio.
        # np.concatenate joins all pieces into one long list.
        # [:, 0] takes the first (only) channel: numpy keeps audio as rows x channels.
        return np.concatenate(self.chunks)[:, 0]


# --- Paste and Enter ------------------------------------------------------------
def press_keys(virtual_keyboard, keys):
    """Press keys together and release them, like a person pressing a shortcut."""
    # The virtual keyboard looks exactly like a real keyboard for the window.
    # 1 = key down. We press all keys in order: for Ctrl+V first Ctrl, then V.
    for key in keys:
        virtual_keyboard.write(ecodes.EV_KEY, key, 1)  # press
    virtual_keyboard.syn()  # "Send now": Linux delivers the events written so far.

    # 0 = key up. Release them in the opposite order: first V, then Ctrl.
    for key in reversed(keys):
        virtual_keyboard.write(ecodes.EV_KEY, key, 0)  # release
    virtual_keyboard.syn()


def paste_text(text, virtual_keyboard, paste_keys):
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
    press_keys(virtual_keyboard, paste_keys)


def transcription_worker(
    job_queue,
    model,
    language,
    beam_size,
    initial_prompt,
    virtual_keyboard,
    paste_keys,
    last_was_dictation,
):
    """Runs in the background: transcribes recordings, pastes the text, presses Enter.

    This function runs in its own thread (started in main()) and never ends.
    Jobs are done in order, so an Enter always comes after the text dictated before it.
    """
    while True:
        # Take the next job out of the queue. If the queue is empty,
        # .get() simply waits here until main() puts a new job in.
        # Every job is a pair (a tuple): ("transcribe", audio) or ("enter", None).
        # "a, b = pair" unpacks it, like [$a, $b] = $pair in PHP.
        job_type, audio = job_queue.get()

        if job_type == "enter":
            press_keys(virtual_keyboard, [ecodes.KEY_ENTER])
            last_was_dictation.clear()  # New line: the next dictation needs no space.
            continue

        # time.monotonic() is a clock in seconds that is good for measuring durations
        # (it does not jump when the system time changes). Like microtime(true) in PHP.
        started = time.monotonic()

        # Here Whisper does its work on the GPU.
        # language=None means: detect the language.
        # initial_prompt: example text, Whisper copies its style and words.
        # vad_filter=True: first cuts away silence (VAD = voice activity detection),
        #   so Whisper does not "invent" text from silence.
        # It returns two values at once ("tuple"), like [$a, $b] = f() in PHP.
        segments, info = model.transcribe(
            audio,
            language=language,
            beam_size=beam_size,
            initial_prompt=initial_prompt,
            vad_filter=True,
        )

        # Whisper gives the text in parts (segments). Join them with spaces.
        # " ".join(list) is implode(" ", $list) in PHP. .strip() is trim().
        # "segment.text.strip() for segment in segments" is a short loop that
        # builds the list (a "generator expression", like array_map in PHP).
        text = " ".join(segment.text.strip() for segment in segments).strip()
        seconds = time.monotonic() - started

        if not text:
            # f"..." is a string with variables inside { }, like "...{$var}" in PHP.
            # {seconds:.1f} = the number with 1 decimal, like sprintf("%.1f").
            print(f"  (no speech found, {seconds:.1f}s)")
            continue  # Skip the rest and wait for the next recording.

        line = f"[{info.language}, {seconds:.1f}s] {text}"
        print(f"  {line}")

        # "a" = append: add at the end of the file (it is created if missing).
        # time.strftime() formats the current date, like date('d.m.Y H:i:s') in PHP.
        with open(LOG_FILE, "a", encoding="utf-8") as log_file:
            log_file.write(f"{time.strftime('%d.%m.%Y %H:%M:%S')} {line}\n")

        # If the last thing was a dictation (and nothing was typed or clicked since),
        # start with a space, so two dictations in a row do not stick together.
        if last_was_dictation.is_set():
            text = " " + text  # "+" joins strings in Python (PHP uses ".").

        paste_text(text, virtual_keyboard, paste_keys)
        last_was_dictation.set()


# --- Main program -----------------------------------------------------------------
def main():
    # 1. Read the settings.
    config = load_config()

    # Turn key names from the config into key numbers: "KEY_RIGHTCTRL" -> 97.
    # [f(x) for x in list] is a "list comprehension": a short loop that builds
    # a new list, like array_map() in PHP.
    hotkeys = [ecodes.ecodes[name] for name in config["hotkeys"]]
    enter_button = ecodes.ecodes[config["enter_button"]]
    paste_keys = [ecodes.ecodes[name] for name in config["paste_keys"]]

    min_hold_seconds = config["min_hold_seconds"]

    # "A if condition else B" is Python's ternary, like (condition ? A : B) in PHP.
    # Whisper wants None (not "auto") when it should detect the language.
    language = None if config["language"] == "auto" else config["language"]

    # 2. Find the keyboards and mice that have our keys/buttons.
    # If none: stop the program with this message.
    # "+" joins two lists: [a, b] + [c] = [a, b, c] (like array_merge() in PHP).
    devices = find_input_devices(hotkeys + [enter_button])
    if not devices:
        sys.exit(
            "No keyboard or mouse found. Is your user in the 'input' group? "
            "(Log out and back in after adding it.)"
        )

    # 3. Load Whisper into the GPU memory. This takes a few seconds, but only once.
    # device="cuda" = use the NVIDIA GPU. download_root = where the model files are.
    print(f"Loading Whisper model '{config['model']}'...")
    model = WhisperModel(
        config["model"],
        device="cuda",
        compute_type=config["compute_type"],
        download_root=str(PROJECT_DIR / "models"),
    )

    # Warm up the GPU with 1 second of silence, so the first real recording is not slow.
    # np.zeros(16000) = 16000 zeros = 1 second of silence.
    # transcribe() is "lazy": it only really works when we read the segments.
    # list(...) reads them all. "_" is a name for a value we do not need.
    warmup_segments, _ = model.transcribe(np.zeros(SAMPLE_RATE, dtype=np.float32), language="en")
    list(warmup_segments)

    # 4. A virtual keyboard, used only to press the paste shortcut.
    # It uses /dev/uinput, a Linux feature to create fake input devices.
    virtual_keyboard = evdev.UInput(name="voice-type")

    # 4b. Take over the mice, so our side buttons do not also go "back"/"forward".
    # For every mouse: create a virtual copy, then grab() the real one.
    # grab() = only this app receives its events now. The app sends everything
    # (moving, clicks, wheel) on to the virtual copy, except our buttons.
    # Linux gives the mouse back by itself when the app ends, in any way.
    # {} is an empty dictionary (associative array): device path -> virtual copy.
    virtual_mice = {}
    for device in devices:
        keys = device.capabilities().get(ecodes.EV_KEY, [])
        if ecodes.BTN_LEFT in keys:  # Only mice have a left button.
            virtual_mice[device.path] = evdev.UInput.from_device(
                device, name=f"voice-type mouse ({device.name})"
            )
            device.grab()
            print(f"Using mouse: {device.name}")

    # 5. Start the worker thread.
    # The queue connects the two threads: main() puts jobs in,
    # transcription_worker() takes them out (first in, first out).
    job_queue = queue.Queue()

    # A yes/no flag that both threads can use safely at the same time.
    # "Yes" (set) = the last thing that happened was a pasted dictation.
    # The worker sets it after pasting; the main loop clears it on any key or click.
    last_was_dictation = threading.Event()

    # target = the function the thread runs. args = its parameters, in order.
    # (a, b, c) with round brackets is a "tuple": a list that cannot be changed.
    worker = threading.Thread(
        target=transcription_worker,
        args=(
            job_queue,
            model,
            language,
            config["beam_size"],
            config["initial_prompt"],
            virtual_keyboard,
            paste_keys,
            last_was_dictation,
        ),
        daemon=True,  # Stop this thread automatically when the program quits.
    )
    worker.start()  # From now on, transcription_worker() runs in parallel.

    # 6. Prepare to listen to all keyboards and mice at the same time.
    # The selector watches every device and tells us which one has new events.
    selector = selectors.DefaultSelector()
    for device in devices:
        selector.register(device, selectors.EVENT_READ)

    # 7. Create the recorder.
    # "lambda: ..." is a small function without a name, like fn() => ... in PHP.
    # Here: a function that plays the high beep, given to the recorder as a callback.
    if config["sounds"]:
        recorder = Recorder(on_microphone_ready=lambda: play_beep(START_BEEP_HZ))
    else:
        recorder = Recorder()

    # State for the loop below.
    pressed_hotkey = None  # Which hotkey is held right now, or None when none is held.
    pressed_at = None  # Time when that hotkey was pressed.
    other_key_pressed = False  # True if a shortcut like Ctrl+C was used.

    # 8. The main loop: wait for key and mouse events, forever.
    print(f"Ready. Hold {' or '.join(config['hotkeys'])} and speak. Press Ctrl+C here to quit.")
    try:
        while True:
            # select() waits (without using CPU) until a device has new events.
            # It returns the devices that have something to read.
            for selected, _ in selector.select():
                device = selected.fileobj

                # .read() gives all new events of that device.
                for event in device.read():
                    # Is this event one of our keys/buttons?
                    is_our_key = event.type == ecodes.EV_KEY and (
                        event.code in hotkeys or event.code == enter_button
                    )

                    # Mice are taken over by the app (see 4b): send every event
                    # on to the virtual mouse, except our buttons.
                    # Keyboards are NOT taken over: their keys (also Right Ctrl)
                    # reach your apps as normal, we only listen.
                    if device.path in virtual_mice and not is_our_key:
                        virtual_mice[device.path].write_event(event)

                    # Devices also send other event types (mouse movement, wheel,
                    # timing info). For the logic below we only care about keys.
                    if event.type != ecodes.EV_KEY:
                        continue

                    # event.code  = which key (a number, e.g. 97 for Right Ctrl)
                    # event.value = 1 pressed, 0 released, 2 held (auto-repeat)

                    # Any other key or click: text was typed or the cursor may have
                    # moved, so the next dictation should not start with a space.
                    if event.value == 1 and not is_our_key:
                        last_was_dictation.clear()

                    # Case A: a hotkey was pressed (and none is held) -> start recording.
                    if event.code in hotkeys and event.value == 1 and pressed_hotkey is None:
                        pressed_hotkey = event.code
                        pressed_at = time.monotonic()
                        other_key_pressed = False
                        recorder.start()
                        print("Recording...")

                    # Case B: the held hotkey was released -> stop recording.
                    # "elif" is "elseif" in PHP.
                    elif event.code == pressed_hotkey and event.value == 0:
                        held_seconds = time.monotonic() - pressed_at
                        pressed_hotkey = None
                        audio = recorder.stop()

                        # Was it a shortcut (like Right Ctrl+C) or a very short press?
                        # Then throw the audio away.
                        if other_key_pressed or held_seconds < min_hold_seconds:
                            print("  (ignored: shortcut or short press)")
                            continue
                        if config["sounds"]:
                            play_beep(STOP_BEEP_HZ)

                        # Give the audio to the worker thread. This returns
                        # immediately, so we keep listening to the devices.
                        job_queue.put(("transcribe", audio))

                    # Case C: the Enter button was pressed -> queue an Enter.
                    # It goes through the queue, so it waits for the text before it.
                    elif event.code == enter_button and event.value == 1:
                        job_queue.put(("enter", None))

                    # Case D: any other key was pressed while a hotkey is held
                    # -> it is a shortcut, not dictation.
                    # "is not None" is "!== null" in PHP.
                    elif event.value == 1 and pressed_hotkey is not None:
                        other_key_pressed = True

    # try / except / finally works like try / catch / finally in PHP.
    # Ctrl+C in the terminal raises KeyboardInterrupt: we catch it to quit nicely.
    except KeyboardInterrupt:
        print("\nBye.")
    finally:
        # Always runs at the end: remove the virtual devices from the system.
        # (The real mice are given back by Linux when the program ends.)
        virtual_keyboard.close()
        # .values() gives the values of a dictionary, like array_values() in PHP.
        for virtual_mouse in virtual_mice.values():
            virtual_mouse.close()


# This is true only when the file is started directly (python voice_type.py),
# not when another file imports it. It is the usual "start here" of a Python program.
if __name__ == "__main__":
    main()
