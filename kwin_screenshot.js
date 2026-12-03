// voice-type: a small KWin script, used during one screenshot.
//
// KWin is KDE's window manager: it knows every window on the screen.
// voice-type loads this script into KWin just before it starts Spectacle,
// and unloads it again after the screenshot (see kwin_bridge.py).
// It is JavaScript, like in a browser, but it runs inside KWin.
//
// What it does:
//   1. Remembers the window you are typing in (the active window right now).
//   2. When Spectacle's dimmed screen appears: tells voice-type "OverlayReady".
//      Only then does voice-type send the fake left button press.
//   3. When Spectacle's window closes: gives the focus back to the remembered
//      window and tells voice-type "FocusRestored", with that window's app name
//      (e.g. "org.kde.konsole"). Then voice-type pastes the path or the image.
//
// How it "tells" voice-type: with DBus, the desktop's message system.
// voice-type listens under this name (see kwin_bridge.py, the names must match).
const SERVICE = "org.voicetype.VoiceType";
const PATH = "/VoiceType";
const INTERFACE = "org.voicetype.VoiceType";

// 1. The window you are typing in.
const typingWindow = workspace.activeWindow;

// True if this window belongs to Spectacle (its class is e.g. "org.kde.spectacle").
function isSpectacle(window) {
    return window && String(window.resourceClass).toLowerCase().indexOf("spectacle") !== -1;
}

// 2. A new window appeared. Spectacle shows one dimmed window per screen.
workspace.windowAdded.connect(function (window) {
    if (isSpectacle(window)) {
        callDBus(SERVICE, PATH, INTERFACE, "OverlayReady", String(window.resourceClass));
    }
});

// 3. A window closed.
workspace.windowRemoved.connect(function (window) {
    if (isSpectacle(window)) {
        // Give the focus back, if the window still exists.
        // The app name of that window ("" if there was none, or it is closed now).
        let typingApp = "";
        if (typingWindow && !typingWindow.deleted) {
            workspace.activeWindow = typingWindow;
            typingApp = String(typingWindow.resourceClass);
        }
        callDBus(SERVICE, PATH, INTERFACE, "FocusRestored", typingApp);
    }
});
