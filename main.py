"""voice-type: hold a key, speak, release it, and the text is pasted where the cursor is.

This file starts the app and connects the parts. Each part is in its own file:
  config.py         reads config.toml
  audio.py          microphone (Recorder) and beeps
  input_devices.py  keyboards, mice, virtual keyboard
  transcriber.py    Whisper: audio -> text (and the log)
  dictation.py      pastes the text, presses Enter

The big picture (what happens, in order):
  1. main() starts: reads config.toml, finds the keyboards and mice, loads Whisper on the GPU.
  2. main() waits for keyboard and mouse events in an endless loop.
  3. Hotkey pressed (Right Ctrl or mouse "back")  -> Recorder starts recording the microphone.
  4. Hotkey released -> Recorder stops, the audio goes into a queue (a waiting line).
  5. A second thread (job_worker) takes audio from the queue,
     turns it into text with the Transcriber, and the Dictation pastes it.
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
import sys  # Access to the Python program itself; we use it to exit with an error message.
import threading  # Runs functions in parallel ("threads"). PHP normally has nothing like it.
import time  # Clocks.

# Installed into .venv by us (see requirements.txt):
from evdev import ecodes  # The names and numbers of all keys (e.g. KEY_RIGHTCTRL = 97).

# The other files of this app. "from audio import Recorder" loads the Recorder
# class from audio.py, like "use App\Audio\Recorder;" in PHP.
from audio import START_BEEP_HZ, STOP_BEEP_HZ, Recorder, play_beep
from config import load_config
from dictation import Dictation
from input_devices import create_virtual_keyboard, find_input_devices, take_over_mice
from transcriber import Transcriber


def job_worker(job_queue, transcriber, dictation):
    """Runs in the background: does the jobs from the queue, one after the other.

    This function runs in its own thread (started in main()) and never ends.
    Jobs are done in order, so an Enter always comes after the text dictated before it.
    """
    while True:
        # Take the next job out of the queue. If the queue is empty,
        # .get() simply waits here until main() puts a new job in.
        # Every job is a pair (a tuple): ("dictate", audio) or ("enter", None).
        # "a, b = pair" unpacks it, like [$a, $b] = $pair in PHP.
        job_type, audio = job_queue.get()

        if job_type == "enter":
            dictation.press_enter()
            continue

        if job_type == "dictate":
            text = transcriber.transcribe(audio)
            if text:  # An empty text ("") counts as false.
                dictation.type_text(text)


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

    # 2. Find the keyboards and mice that have our keys/buttons.
    # If none: stop the program with this message.
    # "+" joins two lists: [a, b] + [c] = [a, b, c] (like array_merge() in PHP).
    devices = find_input_devices(hotkeys + [enter_button])
    if not devices:
        sys.exit(
            "No keyboard or mouse found. Is your user in the 'input' group? "
            "(Log out and back in after adding it.)"
        )

    # 3. Load Whisper (see transcriber.py). Create an object without "new".
    transcriber = Transcriber(config)

    # 4. The virtual keyboard and the mice (see input_devices.py).
    virtual_keyboard = create_virtual_keyboard()
    virtual_mice = take_over_mice(devices)

    dictation = Dictation(virtual_keyboard, paste_keys)

    # 5. Start the worker thread.
    # The queue connects the two threads: main() puts jobs in,
    # job_worker() takes them out (first in, first out).
    job_queue = queue.Queue()

    # target = the function the thread runs. args = its parameters, in order.
    # (a, b, c) with round brackets is a "tuple": a list that cannot be changed.
    worker = threading.Thread(
        target=job_worker,
        args=(job_queue, transcriber, dictation),
        daemon=True,  # Stop this thread automatically when the program quits.
    )
    worker.start()  # From now on, job_worker() runs in parallel.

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

                    # Mice are taken over by the app (see take_over_mice): send every
                    # event on to the virtual mouse, except our buttons.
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
                        dictation.forget_last_dictation()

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
                        job_queue.put(("dictate", audio))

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


# This is true only when the file is started directly (python main.py),
# not when another file imports it. It is the usual "start here" of a Python program.
if __name__ == "__main__":
    main()
