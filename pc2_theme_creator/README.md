# PC2 AI Theme Creator

A desktop app for changing your Planet Coaster 2 park.

**1. Area to Update or Create** (changes in the game; no Gemini)
- Take a screenshot of the spot in your park and click this box to put it there.
- Type what you want in **What do you want here?**, e.g. "Remove the lights".
- Press **Copy for Claude desktop**, then paste it (Ctrl+V) into the Claude desktop app on your
  laptop with computer use turned on. Claude looks at your screen and makes the change in PC2.
  This uses your normal Claude plan.

**2. Gemini** (optional; only runs when you use it)
- Type what Gemini should create in **What should Gemini create?** The button next to it says
  **Gemini** while that box is empty (it shows the steps) and **Send to Gemini** once you type.
  If box 1 has a screenshot, Gemini draws that same area with your change.
- **Direct change**: an edit like "remove the lights that are in the visual", then **Apply change**.
- **✔ Approve**: saves the image, your screenshot and your Gemini request to
  `Documents/PC2 AI Theme Creator/<date time>/`.
- **Questions from Gemini**: anything Gemini asks or says back. Answer it with a Direct change.

## Setup (Windows)

1. Install Python 3.9+ from python.org and tick "Add python.exe to PATH".
2. `py -m pip install -r requirements.txt`
3. Get a Gemini API key from Google AI Studio.
4. `py pc2_ai_theme_creator.py`
5. Open **Settings**, paste your key, press **Fetch models**, then pick an image model.

The key can also come from the `GEMINI_API_KEY` environment variable. "Remember key" saves it in
plain text in `~/.pc2_ai_theme_creator.json`.

**Fetch models** asks Gemini which image models your key can use, so no model names are hardcoded.
**Demo mode** (in Settings) runs everything with placeholder results and no API calls.

Only one copy of the app runs at a time. Opening it again brings the existing window to the front.

## Screenshots

**📷 Take screenshot** (or Ctrl+Shift+S) hides the app and shows your screen. Drag a box around the
part you want; Enter takes the whole screen, Esc cancels. Pick a **delay** first if you need time to
click back into the game.

The screenshot is held, shown in a yellow bar, until you left-click a box:

- **Area to Update or Create**: it becomes the area screenshot.
- **Gemini**: it becomes the image, so you can edit it directly with **Direct change**.

Clicking anywhere else keeps holding it; Esc or **Discard** throws it away. If you already took a
screenshot with Win+Shift+S, press Ctrl+Shift+V in the app to hold that one instead.

The picker covers your main monitor. If PC2 runs in exclusive fullscreen and the capture is black,
switch the game to borderless or windowed mode.

## File menu

- **Open project / Save project**: a `.pc2theme` file with both requests and both images.
- **Export images**: the Gemini image, the area screenshot and your Gemini request, saved to a folder you choose.

Image quality depends on Gemini.

## Gemini website script (no API key)

`gemini_web.py` drives the Gemini website in a real Chrome window. Setup once: `py -m pip install playwright pillow`.

1. Take a screenshot so it is on the clipboard (Win+Shift+S).
2. Run: `py gemini_web.py --prompt "Remove the lights from this park area"`
3. The first time, log in to Google in the window that opens. The login is remembered.
4. It pastes the clipboard image, sends your prompt, waits for the picture and saves it with a
   page screenshot to `Documents/PC2 AI Theme Creator/gemini_web/<date time>/`.

Use `--prompt-file file.txt` for long instructions, or `--no-image` for text only.
