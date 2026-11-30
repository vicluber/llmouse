#!/usr/bin/env bash
# The line above ("shebang") tells Linux to run this file with bash.

# Starts voice-type. The NVIDIA libraries live inside .venv (not on the system),
# so we tell the program where to find them before Python starts.

# Go to the folder of this script ($0 = this file), so it works from any folder.
cd "$(dirname "$0")"

# Ask the Python in .venv where its installed packages are.
# Result: something like .venv/lib/python3.14/site-packages
SITE_PACKAGES=$(.venv/bin/python -c "import site; print(site.getsitepackages()[0])")

# LD_LIBRARY_PATH = extra folders where Linux looks for libraries (.so files).
# We add the two NVIDIA library folders (cuBLAS: GPU math, cuDNN: neural networks).
# This must be set before Python starts, that is why we need this script.
export LD_LIBRARY_PATH="$SITE_PACKAGES/nvidia/cublas/lib:$SITE_PACKAGES/nvidia/cudnn/lib"

# Start the app with the Python from .venv (not the system Python).
# "exec" replaces this script with Python, so Ctrl+C goes directly to the app.
# "$PWD/main.py" = the full path of main.py. Then the process shows up as
# ".../voice-type/main.py", so it can be found and stopped with:
#   pkill -f voice-type/main.py
# "-u" = unbuffered: every message is written to voice-type.log at once.
# Without it, Python keeps the messages in memory and writes them later
# (or never, if the app hangs), so the log would miss them.
exec .venv/bin/python -u "$PWD/main.py"
