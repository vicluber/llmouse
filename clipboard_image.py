"""Clipboard image: puts a PNG file into the clipboard as a real image.

Then Ctrl+V in a webpage (chat, mail, ...) attaches the image itself.

Started as its own small program, for example:
    .venv/bin/python clipboard_image.py /tmp/voice-type/screenshot-14-05-33.png

Why a separate program that keeps running?
On Wayland the clipboard does not store a copy of the data. It only remembers
WHICH program offers it. When you paste, the app asks that program for the data.
So this program must keep running until something else is copied. Then KWin
tells us "cancelled", and we exit by ourselves.
(Spectacle's own --copy-image failed for this reason: Spectacle exits at once.)

Why not a normal Qt/GTK program? A program without a focused window is not allowed
to set the clipboard on Wayland. KWin has a special protocol for clipboard tools
("ext data control", made for clipboard managers like Klipper), which does not need
a window. We talk to it with pywayland (installed into .venv).

When the image is in the clipboard, we print "ready" (one line), so the app that
started us knows it can press Ctrl+V now.
"""

import os  # Files and low-level writing (os.write).
import subprocess  # Runs the code generator once (see below).
import sys  # Command line arguments (sys.argv, like $argv in PHP), the module search path.
from pathlib import Path  # File paths as objects (Path(__file__).parent = this file's folder).

# The protocol descriptions, as XML files:
# - the clipboard tool protocol. It is not on the system, so a copy is kept in the
#   project folder (from the official "wayland-protocols" repository, freedesktop.org).
# - Wayland's core protocol (on the system), needed too, because the first one uses its "wl_seat".
PROTOCOL_XML = str(Path(__file__).parent / "ext-data-control-v1.xml")
CORE_XML = "/usr/share/wayland/wayland.xml"

# pywayland turns the XML into Python code (a "generator", like a code generator in PHP
# tools). We generate it into /tmp once (emptied at reboot, then it is generated again).
# The generated files must be inside a Python "package" (a folder with an __init__.py,
# a bit like a PHP namespace folder), because they import each other.
GENERATED_DIR = "/tmp/voice-type/generated"
PACKAGE_DIR = f"{GENERATED_DIR}/wayland_protocols"


def load_protocol():
    """Generate the Python code for the protocols (only if missing), then import it.

    Returns two classes: the clipboard tool manager, and the seat (keyboard + mouse).
    """
    if not os.path.exists(f"{PACKAGE_DIR}/ext_data_control_v1.py"):
        # Like typing in a terminal:
        #   .venv/bin/python -m pywayland.scanner -i <core xml> <clipboard xml> -o <package folder>
        # sys.executable = the Python that runs this file (the one in .venv).
        subprocess.run(
            [sys.executable, "-m", "pywayland.scanner",
             "-i", CORE_XML, PROTOCOL_XML, "-o", PACKAGE_DIR],
            check=True,
            capture_output=True,  # Do not print the generator's messages in our log.
        )
        # An empty __init__.py makes the folder a package.
        open(f"{PACKAGE_DIR}/__init__.py", "w").close()

    # Tell Python to also look for modules in that folder (like adding a folder to
    # include_path in PHP), then import the generated classes.
    sys.path.insert(0, GENERATED_DIR)
    from wayland_protocols.wayland import WlSeat
    from wayland_protocols.ext_data_control_v1 import ExtDataControlManagerV1

    return ExtDataControlManagerV1, WlSeat


def main():
    # The image file to offer, from the command line: sys.argv[1] is the first argument.
    image_path = sys.argv[1]

    # Read the whole file into memory once ("rb" = read bytes, like file_get_contents()).
    with open(image_path, "rb") as image_file:
        image_data = image_file.read()

    ExtDataControlManagerV1, WlSeat = load_protocol()

    # This import comes from pywayland. It is here (not at the top) only so the
    # file can be read from top to bottom in the order things happen.
    from pywayland.client import Display

    # Connect to the Wayland server (KWin). Like opening a database connection.
    display = Display()
    display.connect()

    # The "registry" lists what KWin offers ("globals"), for example the seat
    # (= keyboard + mouse of the user) and the clipboard tool protocol.
    # We need both. A dict (like a PHP array with keys) collects them.
    found = {}

    def on_global(registry, name, interface, version):
        """Called once for every thing KWin offers. We keep the two we need."""
        if interface == "ext_data_control_manager_v1":
            found["manager"] = registry.bind(name, ExtDataControlManagerV1, 1)
        elif interface == "wl_seat":
            found["seat"] = registry.bind(name, WlSeat, 1)

    registry = display.get_registry()
    # "dispatcher" = which function to call for which event (like an event listener in JS).
    registry.dispatcher["global"] = on_global
    # roundtrip() = send everything and wait until KWin has answered all of it.
    display.roundtrip()

    if "manager" not in found or "seat" not in found:
        print("KWin does not offer the clipboard protocol, cannot copy the image", file=sys.stderr)
        display.disconnect()  # Close the connection first, or Python can crash on exit.
        sys.exit(1)  # Like exit(1) in PHP.

    # A "data source" = our offer: "I have data of type image/png".
    source = found["manager"].create_data_source()
    source.offer("image/png")

    # A yes/no value the event functions below can change.
    # (A dict, because a function cannot simply change a normal outer variable in Python.)
    state = {"cancelled": False}

    def on_send(source, mime_type, fd):
        """An app wants to paste: write the image into the pipe ("fd") it gave us."""
        # A pipe is like a file handle (a resource in PHP): we write, the app reads.
        # os.write() may write only a part at once, so we loop until all is written.
        try:
            written = 0
            while written < len(image_data):
                written += os.write(fd, image_data[written:])
        except OSError:
            # The app stopped reading (for example it only wanted to look). Not a problem.
            pass
        finally:
            os.close(fd)  # Closing tells the app "that was all".

    def on_cancelled(source):
        """Something else was copied: our image is no longer in the clipboard."""
        state["cancelled"] = True

    source.dispatcher["send"] = on_send
    source.dispatcher["cancelled"] = on_cancelled

    # Put our offer into the clipboard of this seat.
    device = found["manager"].get_data_device(found["seat"])
    device.set_selection(source)
    display.roundtrip()

    # Tell the app that started us: the image is in the clipboard now.
    # flush=True: send the line at once, do not keep it in a buffer.
    print("ready", flush=True)

    # Wait for events (paste requests, "cancelled") until something else is copied.
    while not state["cancelled"]:
        display.dispatch(block=True)

    display.disconnect()


# Run main() only when this file is started as a program (not when imported).
if __name__ == "__main__":
    main()
