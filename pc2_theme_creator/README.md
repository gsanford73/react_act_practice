# PC2 AI Theme Creator

A desktop app for designing Planet Coaster 2 builds with Google Gemini:

1. **Describe**: type your theme idea.
2. **Visualize**: Gemini draws a concept image of the build.
3. **Approve**: refine it ("make the sign bigger") until you like a version, then approve it.
4. **Build guide**: Gemini writes a step-by-step guide to recreate the approved visual in PC2's build mode.

Planet Coaster 2 has no scripting or modding API, so the app does not build in the game for you.
You follow the guide in the game's editor.

## Setup (Windows)

1. Install Python 3.9+ from python.org (it includes tkinter).
2. `pip install -r requirements.txt`
3. Get a Gemini API key from Google AI Studio.
4. `python pc2_ai_theme_creator.py`
5. Open **Settings**, paste your key, press **Fetch models**, then pick an image model and a text model.

The key can also come from the `GEMINI_API_KEY` environment variable. "Remember key" saves it in
plain text in `~/.pc2_ai_theme_creator.json`; leave it off on a shared PC.

**Fetch models** asks Gemini which models your key can use, so the app needs no update when Google
renames or retires models. Image models are the ones with "image" in their ID.

**Demo mode** (in Settings) runs the whole flow with placeholder results and no API calls, so you
can try the app without a key.

## Game piece list (optional)

**Load game piece list** takes a `.txt` or `.csv` file with one piece name per line (first column
of a CSV; lines starting with `#` are skipped). When a list is loaded, the build guide may only name
pieces from it. Without a list, the guide describes pieces by shape, size, material and colour
instead of guessing in-game names.

## Projects and export

- **Save project / Open project**: a `.pc2theme` file holding your description, every image version,
  the approved choice, the piece list and the guide.
- **Export**: writes `concept.png` (or `.jpg`) and `build_guide.md` to a folder.

Only one copy of the app runs at a time: opening it again brings the existing window to the front.

Image and guide quality depend on Gemini. Check the guide against what you see in the game.
