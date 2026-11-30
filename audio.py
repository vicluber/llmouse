"""Sound: recording from the microphone, and the beeps."""

import threading  # Runs functions in parallel ("threads"). PHP normally has nothing like it.

import numpy as np  # Fast math on big lists of numbers (audio is a big list of numbers).
import sounddevice as sd  # Records from the microphone and plays sounds.

# Digital audio is a list of numbers ("samples"): the position of the sound wave,
# measured many times per second. 16000 per second (16 kHz) is what Whisper expects.
SAMPLE_RATE = 16000

BEEP_SAMPLE_RATE = 48000  # Normal rate for speakers and headphones.
START_BEEP_HZ = 880  # High beep (880 vibrations per second): the microphone is ready.
STOP_BEEP_HZ = 440  # Low beep: recording stopped.
ERROR_BEEP_HZ = 220  # Very low beep: no microphone, or a job failed.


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
        """Open the microphone. From now on, _on_audio() receives the audio.

        Returns True if the microphone was opened, False if there is no microphone
        (for example: the Bluetooth headphones are not connected yet).
        """
        self.chunks = []  # Forget the previous recording.
        # try / except is try / catch in PHP.
        try:
            # Python lets you name the arguments (samplerate=..., channels=...),
            # like named arguments in PHP 8. channels=1 = mono.
            # callback=self._on_audio: we pass the method itself (without calling it),
            # so sounddevice can call it later.
            self.stream = sd.InputStream(
                samplerate=SAMPLE_RATE, channels=1, dtype="float32", callback=self._on_audio
            )
            self.stream.start()
        # sd.PortAudioError = "the sound system could not open the microphone".
        # Without this, the error would stop the whole app. Now we only report it,
        # and the next try works as soon as the headphones are connected.
        except sd.PortAudioError as error:
            print(f"No microphone found (headphones connected?): {error}")
            self.stream = None
            return False
        return True

    def stop(self):
        """Close the microphone and return all the recorded audio as one list of numbers.

        If start() found no microphone, this returns empty audio.
        """
        if self.stream is None:
            return np.zeros(0, dtype=np.float32)  # No microphone was open: empty audio.
        self.stream.stop()
        self.stream.close()  # Closing it lets the headphones go back to normal mode.
        self.stream = None
        if not self.chunks:
            return np.zeros(0, dtype=np.float32)  # Nothing recorded: empty audio.
        # np.concatenate joins all pieces into one long list.
        # [:, 0] takes the first (only) channel: numpy keeps audio as rows x channels.
        return np.concatenate(self.chunks)[:, 0]
