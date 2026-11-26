"""Whisper: turns recorded audio into text. Every result is also saved to the log."""

import time  # Clocks, and formatting dates.

import numpy as np  # Fast math on big lists of numbers (audio is a big list of numbers).
from faster_whisper import WhisperModel  # Runs the Whisper speech-to-text model.

# "from file import name" loads something from another file of this app.
# Like "use" in PHP: config.py -> PROJECT_DIR, audio.py -> SAMPLE_RATE.
from audio import SAMPLE_RATE
from config import PROJECT_DIR

LOG_FILE = PROJECT_DIR / "transcripts.log"  # Every transcribed text is added here.


class Transcriber:
    """Loads Whisper once, then turns audio into text as often as needed."""

    def __init__(self, config):
        # "A if condition else B" is Python's ternary, like (condition ? A : B) in PHP.
        # Whisper wants None (not "auto") when it should detect the language.
        self.language = None if config["language"] == "auto" else config["language"]
        self.beam_size = config["beam_size"]
        self.initial_prompt = config["initial_prompt"]

        # Load Whisper into the GPU memory. This takes a few seconds, but only once.
        # device="cuda" = use the NVIDIA GPU. download_root = where the model files are.
        print(f"Loading Whisper model '{config['model']}'...")
        self.model = WhisperModel(
            config["model"],
            device="cuda",
            compute_type=config["compute_type"],
            download_root=str(PROJECT_DIR / "models"),
        )

        # Warm up the GPU with 1 second of silence, so the first real recording is not slow.
        # np.zeros(16000) = 16000 zeros = 1 second of silence.
        # transcribe() is "lazy": it only really works when we read the segments.
        # list(...) reads them all. "_" is a name for a value we do not need.
        warmup_segments, _ = self.model.transcribe(
            np.zeros(SAMPLE_RATE, dtype=np.float32), language="en"
        )
        list(warmup_segments)

    def transcribe(self, audio):
        """Turn audio into text. Returns "" (empty) if no speech was found."""
        # time.monotonic() is a clock in seconds that is good for measuring durations
        # (it does not jump when the system time changes). Like microtime(true) in PHP.
        started = time.monotonic()

        # Here Whisper does its work on the GPU.
        # language=None means: detect the language.
        # initial_prompt: example text, Whisper copies its style and words.
        # vad_filter=True: first cuts away silence (VAD = voice activity detection),
        #   so Whisper does not "invent" text from silence.
        # It returns two values at once ("tuple"), like [$a, $b] = f() in PHP.
        segments, info = self.model.transcribe(
            audio,
            language=self.language,
            beam_size=self.beam_size,
            initial_prompt=self.initial_prompt,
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
            return ""

        line = f"[{info.language}, {seconds:.1f}s] {text}"
        print(f"  {line}")

        # "a" = append: add at the end of the file (it is created if missing).
        # time.strftime() formats the current date, like date('d.m.Y H:i:s') in PHP.
        with open(LOG_FILE, "a", encoding="utf-8") as log_file:
            log_file.write(f"{time.strftime('%d.%m.%Y %H:%M:%S')} {line}\n")

        return text
