#!/usr/bin/env bash
# The line above ("shebang") tells Linux to run this file with bash.

# Installs voice-type on Manjaro KDE (Plasma 6 on Wayland, with an NVIDIA card).
#
# Run it from anywhere:   ./install.sh
# It asks for your password (sudo) only when something must be installed
# or when your user must be added to the "input" group.
#
# Safe to run again: every step first checks if it is already done.
# Run it again after moving the project folder (it fixes the autostart path).

# Stop at the first command that fails, instead of going on with a broken setup.
# (Like an uncaught exception in PHP: the script ends there.)
set -e

# Go to the folder of this script ($0 = this file), so it works from any folder.
cd "$(dirname "$0")"
# $PWD = the current folder, now the project folder (full path).
PROJECT_DIR="$PWD"

# Set to "yes" when the user was added to the "input" group (step 4):
# then a log out / log in is needed at the end.
NEEDS_RELOGIN="no"


echo "== 1. Checking the NVIDIA card"
# Whisper (faster-whisper) runs only on NVIDIA cards (CUDA).
# nvidia-smi is the NVIDIA driver's own tool: if it is missing or fails,
# there is no NVIDIA card, or its driver is not installed.
# "command -v" = does this program exist? (like function_exists() in PHP, for programs)
# ">/dev/null 2>&1" = throw away the output, we only want "worked or not".
if ! command -v nvidia-smi >/dev/null 2>&1 || ! nvidia-smi >/dev/null 2>&1; then
    echo "No working NVIDIA card found (nvidia-smi is missing or fails)."
    echo "voice-type needs an NVIDIA card with its driver installed."
    echo "On Manjaro: System Settings -> Hardware Configuration -> install the proprietary driver."
    exit 1
fi
echo "OK"

# Only a warning: the setup itself also works from a TTY or over SSH,
# but the app needs a Plasma Wayland session to run.
if [ "$XDG_SESSION_TYPE" != "wayland" ]; then
    echo "Warning: this is not a Wayland session. voice-type needs KDE Plasma on Wayland."
fi


echo "== 2. Installing missing system packages"
# What each package is for:
#   spectacle   KDE's screenshot app (screenshots with the mouse forward button)
#   qt5-tools   has "qdbus", used to talk to Klipper (clipboard) and KWin
#   uv          creates the Python environment (.venv) and installs the libraries
#   portaudio   lets Python use the microphone (needed by "sounddevice")
PACKAGES="spectacle qt5-tools uv portaudio"

# Collect the ones that are not installed yet.
# "pacman -Q name" succeeds only if the package is installed.
MISSING=""
for package in $PACKAGES; do
    if ! pacman -Q "$package" >/dev/null 2>&1; then
        MISSING="$MISSING $package"
    fi
done

# -n "$MISSING" = the text is not empty (like !empty($missing) in PHP).
if [ -n "$MISSING" ]; then
    echo "Installing:$MISSING"
    # --needed = skip anything that is already installed.
    # No quotes around $MISSING on purpose: each name must be its own argument.
    sudo pacman -S --needed $MISSING
else
    echo "OK, all installed"
fi


echo "== 3. Python environment (.venv) and libraries"
# Like "composer install" in PHP: everything goes into the project folder,
# nothing into the system. Includes the NVIDIA libraries (about 2.5 GB).
# The .venv is only created if it does not exist yet.
if [ ! -x .venv/bin/python ]; then
    uv venv .venv
fi
# Installs what is missing from requirements.txt (fast if all is there already).
uv pip install --python .venv/bin/python -r requirements.txt
echo "OK"


echo "== 4. Adding your user to the \"input\" group"
# The app reads the keyboard and mouse directly (/dev/input/...),
# which is only allowed for members of the "input" group.
# "id -nG" lists the user's groups; "grep -qw input" = is "input" one of the words?
if id -nG "$USER" | grep -qw input; then
    echo "OK, already a member"
else
    sudo gpasswd -a "$USER" input
    NEEDS_RELOGIN="yes"
fi


echo "== 5. Spectacle setting \"Accept on click-and-release\""
# Needed for the screenshot box: the app holds the (virtual) left mouse button
# while you hold the forward button, and the release takes the image.
# kwriteconfig6 writes a KDE setting, the same as ticking the box in Spectacle's settings.
# The file is ~/.config/spectaclerc, group [General], key useReleaseToCapture.
kwriteconfig6 --file spectaclerc --group General --key useReleaseToCapture true
echo "OK"


echo "== 6. Autostart (the app starts when you log in)"
# KDE starts every .desktop file in this folder at login.
# The file is written again every time, so the path is always the current folder.
AUTOSTART_FILE="$HOME/.config/autostart/voice-type.desktop"
mkdir -p "$HOME/.config/autostart"

# "cat > file << EOF ... EOF" writes the lines between the two EOF into the file
# (like a heredoc <<<EOF in PHP). $PROJECT_DIR is replaced by the real path.
cat > "$AUTOSTART_FILE" << EOF
[Desktop Entry]
Type=Application
Name=voice-type
Comment=Push-to-talk dictation (starts after the taskbar is ready)
# 1. Project folder gone? Delete this autostart file and stop.
# 2. Wait until plasmashell (the taskbar) is running, then 10 more seconds,
#    so voice-type does not start while KDE is still setting up.
# 3. Start run.sh in the background, console output goes to voice-type.log.
Exec=sh -c "cd '$PROJECT_DIR' 2>/dev/null || { rm -f ~/.config/autostart/voice-type.desktop; exit 0; }; until pgrep -x plasmashell >/dev/null; do sleep 1; done; sleep 10; exec setsid ./run.sh > voice-type.log 2>&1"
X-KDE-autostart-phase=2
EOF
echo "OK: $AUTOSTART_FILE"


echo
echo "== Done"
echo "The Whisper model (about 1.6 GB) is downloaded the first time the app starts."
if [ "$NEEDS_RELOGIN" = "yes" ]; then
    echo "Log out and log in again: the new \"input\" group only works after that."
    echo "voice-type then starts by itself."
else
    echo "Start it now with ./run.sh, or log out and in to let autostart start it."
fi
