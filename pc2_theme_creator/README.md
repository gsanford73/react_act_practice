# PC2 AI Theme Creator

A desktop app for designing Planet Coaster 2 builds with Google Gemini. It has two boxes:

**1. Area to Update or Create**
- Take a screenshot of the area in your park and click this box to put it there.
  Leave it empty to start fresh.
- Type what you want in **What do you want here?** and press **Send to Gemini**.

**2. Gemini**
- Gemini's visual appears here.
- **Direct change**: type an edit like "remove the lights that are in the visual" and press **Apply change**.
- **Approve & write build guide**: Gemini writes step-by-step instructions to build it in PC2.
  With an area screenshot, the guide is written as changes to that area (remove, keep, add).
- **Export** saves the visual, the before screenshot and `build_guide.md` to a folder.

Planet Coaster 2 has no scripting or modding API, so the app doesn't build in the game for you.
You follow the guide in the game's editor.

## Setup (Windows)

1. Install Python 3.9+ from python.org and tick "Add python.exe to PATH".
2. `py -m pip install -r requirements.txt`
3. Get a Gemini API key from Google AI Studio.
4. `py pc2_ai_theme_creator.py`
5. Open **Settings**, paste your key, press **Fetch models**, then pick an image model and a text model.

The key can also come from the `GEMINI_API_KEY` environment variable. "Remember key" saves it in
plain text in `~/.pc2_ai_theme_creator.json`.

**Fetch models** asks Gemini which models your key can use, so no model names are hardcoded.
**Demo mode** (in Settings) runs everything with placeholder results and no API calls.

Only one copy of the app runs at a time. Opening it again brings the existing window to the front.

## Screenshots

**📷 Take screenshot** (or Ctrl+Shift+S) hides the app and shows your screen. Drag a box around the
part you want; Enter takes the whole screen, Esc cancels. Pick a **delay** first if you need time to
click back into the game.

The screenshot is held, shown in a yellow bar, until you left-click a box:

- **Area to Update or Create**: it becomes the area screenshot.
- **Gemini**: it becomes the visual, so you can edit it directly with **Direct change**.

Clicking anywhere else keeps holding it; Esc or **Discard** throws it away. If you already took a
screenshot with Win+Shift+S, press Ctrl+Shift+V in the app to hold that one instead.

The picker covers your main monitor. If PC2 runs in exclusive fullscreen and the capture is black,
switch the game to borderless or windowed mode.

## File menu

- **Open project / Save project**: a `.pc2theme` file with your request, both images, the guide and
  the piece list.
- **Export image + build guide**.
- **Load game piece list**: a `.txt` or `.csv` file, one piece name per line (first CSV column;
  `#` lines skipped). When loaded, the guide may only name pieces from this list. Without it, the
  guide describes pieces by shape, size, material and colour instead of guessing in-game names.

Image and guide quality depend on Gemini. Check the guide against what you see in the game.
