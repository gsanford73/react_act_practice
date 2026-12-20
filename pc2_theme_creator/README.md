# PC2 AI Theme Creator

A desktop app for changing your Planet Coaster 2 park.

**1. Area to Update or Create** (changes in the game; no Gemini)
- Take a screenshot of the spot in your park and click this box to put it there.
- Type what you want in **What do you want here?**, e.g. "Remove the lights".
- Press **▶ Execute in PC2**. The app minimizes and Claude (computer use, model `claude-opus-5-5`)
  takes screenshots and uses your mouse and keyboard to make the change in the game, then
  shows you what it did. Every step is logged in `Documents/PC2 AI Theme Creator/logs/`.
- **To STOP**: move the mouse hard into the **top-left corner** of the screen.
- Have PC2 open and visible first, and don't touch the mouse while it works.
  Each run uses your Anthropic API account, so it costs a little money.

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
6. For **Execute in PC2**, create a key at console.anthropic.com > API Keys and paste it in
   Settings > Anthropic API key (tick Remember). Or set `ANTHROPIC_API_KEY`, or run `ant auth login`.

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
