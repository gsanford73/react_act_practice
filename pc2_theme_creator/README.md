# PC2 AI Theme Creator

A desktop app for designing Planet Coaster 2 changes with Google Gemini. Gemini is only used to
create images.

**1. Area to Update or Create**
- Take a screenshot of the spot in your park and click this box to put it there.
  Leave it empty to start from scratch.
- Type what you want in **What do you want here?**
- The button under it says **Gemini** while that box is empty (it shows the steps) and
  **Send to Gemini** once you've typed something.

**2. Gemini**
- Gemini's image appears here.
- **Direct change**: type an edit like "remove the lights that are in the visual" and press
  **Apply change**. Repeat until it's right.
- **✔ Approve**: saves the approved image, your area screenshot and your request to
  `Documents/PC2 AI Theme Creator/<date time>/`.
- **Questions from Gemini**: anything Gemini asks or says back about the image. Answer it with a
  Direct change.

Building the approved image in Planet Coaster 2 is not done by the app yet: the game has no
scripting or modding API, so other programs can't place pieces in it.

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

- **Open project / Save project**: a `.pc2theme` file with your request and both images.
- **Export images**: the image, the area screenshot and your request, saved to a folder you choose.

Image quality depends on Gemini.
