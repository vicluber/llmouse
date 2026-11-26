"""Keyboards and mice: find them, take over the mice, and the virtual keyboard."""

import evdev  # Reads keyboards and mice directly from Linux, and creates virtual ones.
from evdev import ecodes  # The names and numbers of all keys (e.g. KEY_RIGHTCTRL = 97).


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


def create_virtual_keyboard():
    """Create a virtual keyboard, used to press shortcuts like Ctrl+V and Enter."""
    # It uses /dev/uinput, a Linux feature to create fake input devices.
    return evdev.UInput(name="voice-type")


def take_over_mice(devices):
    """Take over the mice, so our side buttons do not also go "back"/"forward".

    For every mouse: create a virtual copy, then grab() the real one.
    grab() = only this app receives its events now. main.py sends everything
    (moving, clicks, wheel) on to the virtual copy, except our buttons.
    Linux gives the mouse back by itself when the app ends, in any way.

    Returns a dictionary (associative array): device path -> virtual copy.
    """
    virtual_mice = {}  # {} is an empty dictionary.
    for device in devices:
        keys = device.capabilities().get(ecodes.EV_KEY, [])
        if ecodes.BTN_LEFT in keys:  # Only mice have a left button.
            virtual_mice[device.path] = evdev.UInput.from_device(
                device, name=f"voice-type mouse ({device.name})"
            )
            device.grab()
            print(f"Using mouse: {device.name}")
    return virtual_mice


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
