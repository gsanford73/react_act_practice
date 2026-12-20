"""PC2 AI Theme Creator

Box 1: screenshot the park area, say what you want, press Execute: Claude
(computer use) makes the change in Planet Coaster 2 on this PC.
Box 2 (optional): Gemini creates an image, you make direct changes, then approve it.

Run:  python pc2_ai_theme_creator.py
Needs: Python 3.9+ with tkinter, and Pillow  (pip install -r requirements.txt)
"""
import base64
import io
import json
import os
import queue
import socket
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext, ttk

from PIL import Image, ImageDraw, ImageEnhance, ImageGrab, ImageTk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gemini_client as gemini  # noqa: E402

APP_NAME = "PC2 AI Theme Creator"
CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".pc2_ai_theme_creator.json")

# ---- colours ---------------------------------------------------------------
# Planet Coaster 2 palette
COASTER_BLUE = "#0057B8"   # primary brand: backgrounds, headers
SKY_BLUE = "#00A6E6"       # highlights, active states, secondary buttons
WHITE = "#FFFFFF"          # main text
TURQUOISE = "#00C2D1"      # approve / done
SUN_YELLOW = "#FFD100"     # main actions, headings, held-screenshot callout
CORAL_RED = "#E63946"      # discard / remove
# supporting shades
NAVY = "#002B5C"           # dark text on bright colours and in white boxes
PANEL_BLUE = "#004A9F"     # panels, a shade darker than COASTER_BLUE
MUTED = "#CFE3FF"          # secondary text on blue
PANEL_DARK = "#00336E"     # picture backgrounds

BG = COASTER_BLUE
PANEL = PANEL_BLUE
FIELD = WHITE
FIELD_TEXT = NAVY
TEXT = WHITE

# ---- prompts ---------------------------------------------------------------
CREATE_PROMPT = """Create a single image of a theme-park build for the video game
Planet Coaster 2.

What the player wants:
{desc}

Requirements:
- Show it from an elevated three-quarter view, like an in-game screenshot,
  with guests and paths around it for scale.
- Make it buildable in Planet Coaster 2: believable structures, paths,
  lighting and scale on flat ground.
- No text, captions, watermarks or game UI in the image."""

AREA_PROMPT = """The attached screenshot shows an area of the player's park in the video game
Planet Coaster 2. Create a single image of this same area after this change:
{desc}

Requirements:
- Keep the same camera angle, terrain and everything the request does not mention.
- Make the result buildable in Planet Coaster 2: believable structures, paths,
  lighting and scale.
- No text, captions, watermarks or game UI in the image."""

CHANGE_PROMPT = """Edit the attached image (a Planet Coaster 2 park visual). Make only this change
and keep everything else exactly the same:
{change}

No text, captions, watermarks or game UI in the image."""

QUESTION_NOTE = """

If something important is unclear, still make your best image, then ask at most
two short questions in text so the player can answer them in the next change."""


STEPS_TEXT = """Gemini only runs from this Gemini box. It only creates images.

1. Type what Gemini should create in 'What should Gemini create?'.
   This button then becomes 'Send to Gemini'.
   If the 'Area to Update or Create' box has a screenshot, Gemini
   draws that same area with your change.

2. Send to Gemini. Gemini creates the image.

3. Want something different? Type it in 'Direct change' and press
   'Apply change'. Repeat until it's right. Any questions Gemini has
   show up in 'Questions from Gemini'.

4. Approve. The approved image and your screenshot are saved."""


# ---- config ----------------------------------------------------------------
def load_config():
    try:
        with open(CONFIG_PATH) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_config(cfg):
    try:
        with open(CONFIG_PATH, "w") as f:
            json.dump(cfg, f, indent=2)
        if os.name != "nt":
            os.chmod(CONFIG_PATH, 0o600)
    except OSError:
        pass


# ---- demo backend (no API key needed, for trying the UI) -------------------
def demo_image(prompt, images=()):
    time.sleep(1.0)
    img = Image.new("RGB", (1024, 640), SKY_BLUE)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 470, 1024, 640], fill="#6fbf4a")
    d.rectangle([300, 180, 724, 470], fill=COASTER_BLUE, outline=WHITE, width=6)
    d.rectangle([450, 360, 574, 470], fill=CORAL_RED, outline=WHITE, width=4)
    d.rectangle([330, 200, 694, 260], fill=SUN_YELLOW)
    d.text((340, 520), "DEMO MODE - placeholder image (no Gemini call made)", fill=WHITE)
    d.text((340, 545), "Add a Gemini API key in Settings for real images.", fill=NAVY)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue(), "image/png", "Demo question: which side should the entrance face?"


# ---- settings dialog -------------------------------------------------------
class SettingsDialog(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.title("Settings")
        self.configure(bg=PANEL)
        self.transient(app.root)
        self.resizable(False, False)
        cfg = app.cfg
        pad = {"padx": 10, "pady": 6, "sticky": "w"}

        ttk.Label(self, text="Gemini API key", style="Panel.TLabel").grid(row=0, column=0, **pad)
        self.key = tk.StringVar(value=app.api_key)
        self.key_entry = ttk.Entry(self, textvariable=self.key, width=46, show="•")
        self.key_entry.grid(row=0, column=1, **pad)
        self.show = tk.BooleanVar(value=False)
        ttk.Checkbutton(self, text="Show", variable=self.show, style="Panel.TCheckbutton",
                        command=lambda: self.key_entry.config(show="" if self.show.get() else "•")
                        ).grid(row=0, column=2, **pad)
        self.remember = tk.BooleanVar(value=bool(cfg.get("api_key")))
        ttk.Checkbutton(self, text="Remember key on this PC (saved in plain text in your user folder)",
                        variable=self.remember, style="Panel.TCheckbutton"
                        ).grid(row=1, column=1, columnspan=2, **pad)

        ttk.Label(self, text="Image model", style="Panel.TLabel").grid(row=2, column=0, **pad)
        self.image_model = ttk.Combobox(self, width=44, values=app.image_models)
        self.image_model.set(app.image_model)
        self.image_model.grid(row=2, column=1, **pad)
        ttk.Button(self, text="Fetch models", command=self.fetch).grid(row=2, column=2, **pad)
        self.info = ttk.Label(self, text="'Fetch models' asks Gemini which models your key can use.",
                              style="Muted.TLabel")
        self.info.grid(row=4, column=0, columnspan=3, **pad)

        self.demo = tk.BooleanVar(value=app.demo)
        ttk.Checkbutton(self, text="Demo mode (no API calls, placeholder results - for trying the app)",
                        variable=self.demo, style="Panel.TCheckbutton"
                        ).grid(row=5, column=0, columnspan=3, **pad)

        ttk.Label(self, text="Anthropic API key\n(for Execute in PC2)", style="Panel.TLabel"
                  ).grid(row=6, column=0, **pad)
        self.akey = tk.StringVar(value=app.anthropic_key)
        ttk.Entry(self, textvariable=self.akey, width=46, show="•").grid(row=6, column=1, **pad)
        self.aremember = tk.BooleanVar(value=bool(cfg.get("anthropic_key")))
        ttk.Checkbutton(self, text="Remember", variable=self.aremember, style="Panel.TCheckbutton"
                        ).grid(row=6, column=2, **pad)

        row = ttk.Frame(self, style="Panel.TFrame")
        row.grid(row=7, column=0, columnspan=3, sticky="e", padx=10, pady=10)
        ttk.Button(row, text="Cancel", command=self.destroy).pack(side="right", padx=4)
        ttk.Button(row, text="Save", style="Accent.TButton", command=self.save).pack(side="right", padx=4)

    def fetch(self):
        key = self.key.get().strip()
        self.info.config(text="Asking Gemini for models...")

        def done(result):
            image = result
            if not self.winfo_exists():
                return
            self.image_model.config(values=image)
            if image and self.image_model.get() not in image:
                self.image_model.set(image[0])
            self.info.config(text=f"Found {len(image)} image model(s)." if image
                             else "Your key has no image models.")

        def fail(err):
            if self.winfo_exists():
                self.info.config(text=str(err)[:90])

        self.app.run_task("Fetching models", lambda: gemini.list_models(key), done, fail)

    def save(self):
        a = self.app
        a.api_key = self.key.get().strip()
        a.image_model = self.image_model.get().strip()
        a.image_models = list(self.image_model.cget("values"))
        a.demo = self.demo.get()
        a.cfg.update(image_model=a.image_model, demo=a.demo)
        if self.remember.get():
            a.cfg["api_key"] = a.api_key
        else:
            a.cfg.pop("api_key", None)
        a.anthropic_key = self.akey.get().strip()
        if self.aremember.get() and a.anthropic_key:
            a.cfg["anthropic_key"] = a.anthropic_key
        else:
            a.cfg.pop("anthropic_key", None)
        save_config(a.cfg)
        a.refresh_status()
        self.destroy()


# ---- screenshot area picker -------------------------------------------------
class ScreenshotOverlay(tk.Toplevel):
    """Full-screen picture of the screen; drag a box to choose the area to keep."""

    def __init__(self, app, shot):
        super().__init__(app.root)
        self.app, self.shot = app, shot
        self.overrideredirect(True)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{sw}x{sh}+0+0")
        self.attributes("-topmost", True)
        # Windows display scaling: the screenshot is in real pixels, the window in scaled units
        self.scale_x, self.scale_y = shot.width / sw, shot.height / sh
        view = shot.resize((sw, sh)) if (shot.width, shot.height) != (sw, sh) else shot
        self.view = view
        self._dim = ImageTk.PhotoImage(ImageEnhance.Brightness(view).enhance(0.45))
        self.canvas = tk.Canvas(self, width=sw, height=sh, highlightthickness=0, cursor="crosshair")
        self.canvas.pack()
        self.canvas.create_image(0, 0, anchor="nw", image=self._dim)
        self.canvas.create_rectangle(sw // 2 - 330, 14, sw // 2 + 330, 54, fill=COASTER_BLUE, outline=SUN_YELLOW, width=2)
        self.canvas.create_text(sw // 2, 34, fill=TEXT, font=("Segoe UI", 12, "bold"),
                                text="Drag to select an area   ·   Enter = whole screen   ·   Esc = cancel")
        self.start = None
        self._bright = None
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._drag)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        self.bind("<Escape>", lambda e: self._finish(None))
        self.bind("<Return>", lambda e: self._finish(self.shot))
        self.focus_force()
        self.grab_set()

    def _press(self, e):
        self.start = (e.x, e.y)

    def _drag(self, e):
        if not self.start:
            return
        x0, y0 = self.start
        box = (min(x0, e.x), min(y0, e.y), max(x0, e.x), max(y0, e.y))
        self.canvas.delete("sel")
        if box[2] - box[0] > 1 and box[3] - box[1] > 1:
            self._bright = ImageTk.PhotoImage(self.view.crop(box))
            self.canvas.create_image(box[0], box[1], anchor="nw", image=self._bright, tags="sel")
        self.canvas.create_rectangle(*box, outline=SUN_YELLOW, width=2, tags="sel")
        self.canvas.create_text(box[0] + 4, box[3] + 14, anchor="w", fill=SUN_YELLOW, tags="sel",
                                text=f"{int((box[2] - box[0]) * self.scale_x)} × "
                                     f"{int((box[3] - box[1]) * self.scale_y)}")

    def _release(self, e):
        if not self.start:
            return
        x0, y0 = self.start
        self.start = None
        left, top, right, bottom = min(x0, e.x), min(y0, e.y), max(x0, e.x), max(y0, e.y)
        if right - left < 8 or bottom - top < 8:
            self.canvas.delete("sel")  # too small - treat as a stray click, try again
            return
        box = (int(left * self.scale_x), int(top * self.scale_y),
               int(right * self.scale_x), int(bottom * self.scale_y))
        self._finish(self.shot.crop(box))

    def _finish(self, image):
        self.grab_release()
        self.destroy()
        self.app._overlay_done(image)


# ---- main window -----------------------------------------------------------
class App:
    def __init__(self, root):
        self.root = root
        self.cfg = load_config()
        self.api_key = os.environ.get("GEMINI_API_KEY") or self.cfg.get("api_key", "")
        self.anthropic_key = os.environ.get("ANTHROPIC_API_KEY") or self.cfg.get("anthropic_key", "")
        self.image_model = self.cfg.get("image_model", "")
        self.image_models = []
        self.demo = self.cfg.get("demo", False)
        self.area = None      # screenshot of the park area: {"image": bytes, "mime": str}
        self.visual = None    # Gemini's current visual: {"image": bytes, "mime": str}
        self.approved = False
        self.held = None      # screenshot waiting to be placed
        self.busy = False
        self.jobs = queue.Queue()
        self._photos = {}

        root.title(APP_NAME)
        root.geometry("1200x720")
        root.minsize(960, 600)
        root.configure(bg=BG)
        self._style()
        self._menu()
        self._build()
        self.refresh_status()
        root.after(100, self._poll)

    # -- look ---------------------------------------------------------------
    def _style(self):
        s = ttk.Style(self.root)
        s.theme_use("clam")
        s.configure(".", background=BG, foreground=TEXT, fieldbackground=FIELD,
                    bordercolor=PANEL, font=("Segoe UI", 10))
        s.configure("TFrame", background=BG)
        s.configure("Panel.TFrame", background=PANEL)
        s.configure("TLabel", background=BG, foreground=TEXT)
        s.configure("Panel.TLabel", background=PANEL, foreground=TEXT)
        s.configure("Muted.TLabel", background=PANEL, foreground=MUTED, font=("Segoe UI", 9))
        s.configure("Title.TLabel", background=BG, foreground=WHITE, font=("Segoe UI", 20, "bold"))
        s.configure("H.TLabel", background=PANEL, foreground=SUN_YELLOW, font=("Segoe UI", 11, "bold"))
        s.configure("Panel.TCheckbutton", background=PANEL, foreground=TEXT)
        s.map("Panel.TCheckbutton", background=[("active", PANEL)])
        s.configure("TEntry", fieldbackground=FIELD, foreground=FIELD_TEXT, insertcolor=FIELD_TEXT)
        s.configure("TButton", background=SKY_BLUE, foreground=NAVY, padding=(10, 6), borderwidth=0,
                    font=("Segoe UI", 10, "bold"))
        s.map("TButton", background=[("disabled", "#2f6db8"), ("active", "#33b8eb")],
              foreground=[("disabled", "#8fb4e0")])
        s.configure("Accent.TButton", background=SUN_YELLOW, foreground=NAVY)
        s.map("Accent.TButton", background=[("disabled", "#7f7a3a"), ("active", "#ffdd40")])
        s.configure("Ok.TButton", background=TURQUOISE, foreground=NAVY)
        s.map("Ok.TButton", background=[("disabled", "#2a7f9a"), ("active", "#33d0dc")])
        s.configure("Danger.TButton", background=CORAL_RED, foreground=WHITE, padding=(8, 4))
        s.map("Danger.TButton", background=[("active", "#ec5f6a")])
        s.configure("TNotebook", background=BG, borderwidth=0)
        s.configure("TNotebook.Tab", background=PANEL, foreground=MUTED, padding=(14, 6),
                    font=("Segoe UI", 10, "bold"))
        s.map("TNotebook.Tab", background=[("selected", SKY_BLUE)], foreground=[("selected", NAVY)])
        s.configure("Horizontal.TProgressbar", background=SUN_YELLOW, troughcolor=PANEL)
        s.configure("TCombobox", fieldbackground=FIELD, background=SKY_BLUE, foreground=FIELD_TEXT,
                    arrowcolor=NAVY)
        s.map("TCombobox", fieldbackground=[("readonly", FIELD)], foreground=[("readonly", FIELD_TEXT)],
              selectbackground=[("readonly", FIELD)], selectforeground=[("readonly", FIELD_TEXT)])
        self.root.option_add("*TCombobox*Listbox.background", FIELD)
        self.root.option_add("*TCombobox*Listbox.foreground", FIELD_TEXT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", SKY_BLUE)

    def _text(self, parent, height):
        return tk.Text(parent, height=height, width=20, wrap="word", bg=FIELD, fg=FIELD_TEXT, insertbackground=FIELD_TEXT,
                       relief="flat", padx=8, pady=6, font=("Segoe UI", 10))

    def _panel(self, parent):
        return tk.Frame(parent, bg=PANEL, highlightthickness=3, highlightbackground=PANEL,
                        highlightcolor=PANEL)

    def _menu(self):
        bar = tk.Menu(self.root)
        file = tk.Menu(bar, tearoff=False)
        file.add_command(label="Open project...", command=self.open_project)
        file.add_command(label="Save project...", command=self.save_project)
        file.add_separator()
        file.add_command(label="Export images...", command=self.export)
        file.add_separator()
        file.add_command(label="Settings...", command=self.open_settings)
        file.add_command(label="Exit", command=self.root.destroy)
        bar.add_cascade(label="File", menu=file)
        self.root.config(menu=bar)

    def _build(self):
        top = ttk.Frame(self.root)
        top.pack(fill="x", padx=14, pady=(10, 8))
        ttk.Label(top, text=APP_NAME, style="Title.TLabel").pack(side="left")
        ttk.Button(top, text="Settings", command=self.open_settings).pack(side="right", padx=3)
        self.delay = ttk.Combobox(top, width=7, state="readonly", values=["no delay", "3 s", "5 s", "10 s"])
        self.delay.set("no delay")
        self.delay.pack(side="right", padx=(3, 12))
        ttk.Label(top, text="delay", foreground=MUTED).pack(side="right")
        self.shot_btn = ttk.Button(top, text="📷 Take screenshot", style="Accent.TButton",
                                   command=self.take_screenshot)
        self.shot_btn.pack(side="right", padx=3)

        # banner shown while a screenshot is waiting to be placed
        self.hold_bar = tk.Frame(self.root, bg=SUN_YELLOW)
        self.hold_thumb = tk.Label(self.hold_bar, bg=SUN_YELLOW)
        self.hold_thumb.pack(side="left", padx=8, pady=4)
        tk.Label(self.hold_bar, bg=SUN_YELLOW, fg=NAVY, font=("Segoe UI", 10, "bold"),
                 text="Screenshot held. Left-click a box to put it there.   Esc = discard").pack(side="left")
        ttk.Button(self.hold_bar, text="Discard", style="Danger.TButton",
                   command=self.discard_held).pack(side="right", padx=8, pady=4)

        body = ttk.Frame(self.root)
        body.pack(fill="both", expand=True, padx=14)
        self.body = body
        body.columnconfigure(0, weight=2, uniform="col")
        body.columnconfigure(1, weight=3, uniform="col")
        body.rowconfigure(0, weight=1)

        # box 1: area to update or create
        self.left = self._panel(body)
        self.left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        inner = tk.Frame(self.left, bg=PANEL)
        inner.pack(fill="both", expand=True, padx=12, pady=10)
        ttk.Label(inner, text="Area to Update or Create", style="H.TLabel").pack(anchor="w")
        ttk.Label(inner, text="Screenshot the area in your park (leave it empty to start fresh)",
                  style="Muted.TLabel").pack(anchor="w")
        bottom = tk.Frame(inner, bg=PANEL)
        bottom.pack(side="bottom", fill="x")
        ttk.Label(bottom, text="What do you want here?", style="Panel.TLabel").pack(anchor="w", pady=(8, 2))
        self.desc = self._text(bottom, 4)
        self.desc.pack(fill="x")
        self.exec_btn = ttk.Button(bottom, text="▶ Execute in PC2", style="Accent.TButton",
                                   command=self.execute)
        self.exec_btn.pack(fill="x", pady=(8, 0))
        ttk.Label(bottom, text="Claude does it in the game. STOP: mouse to top-left corner.",
                  style="Muted.TLabel").pack(anchor="w", pady=(4, 0))
        self.area_canvas = tk.Canvas(inner, bg=PANEL_DARK, highlightthickness=0, width=200, height=120)
        self.area_canvas.pack(fill="both", expand=True, pady=(6, 0))
        self.area_canvas.bind("<Configure>", lambda e: self._draw_area())
        self.area_remove = ttk.Button(self.area_canvas, text="✕ Remove", style="Danger.TButton",
                                      command=self.remove_area)

        # box 2: Gemini
        self.right = self._panel(body)
        self.right.grid(row=0, column=1, sticky="nsew")
        rin = tk.Frame(self.right, bg=PANEL)
        rin.pack(fill="both", expand=True, padx=12, pady=10)
        ttk.Label(rin, text="Gemini", style="H.TLabel").pack(anchor="w")
        ttk.Label(rin, text="What should Gemini create?", style="Panel.TLabel").pack(anchor="w", pady=(4, 2))
        grow = tk.Frame(rin, bg=PANEL)
        grow.pack(fill="x")
        self.gemini_prompt = self._text(grow, 2)
        self.gemini_prompt.pack(side="left", fill="x", expand=True)
        # one button: "Gemini" (shows the steps) while the box is empty, "Send to Gemini" once you type
        self.send_btn = ttk.Button(grow, text="Gemini", width=15, command=self.show_steps)
        self.send_btn.pack(side="left", fill="y", padx=(8, 0))
        self.gemini_prompt.bind("<<Modified>>", self._prompt_changed)
        rbottom = tk.Frame(rin, bg=PANEL)
        rbottom.pack(side="bottom", fill="x")
        ttk.Label(rbottom, text="Direct change (e.g. remove the lights that are in the visual)",
                  style="Panel.TLabel").pack(anchor="w", pady=(8, 2))
        row = tk.Frame(rbottom, bg=PANEL)
        row.pack(fill="x")
        self.change = self._text(row, 2)
        self.change.pack(side="left", fill="x", expand=True)
        self.change_btn = ttk.Button(row, text="Apply change", command=self.apply_change)
        self.change_btn.pack(side="left", fill="y", padx=(8, 0))
        row2 = tk.Frame(rbottom, bg=PANEL)
        row2.pack(fill="x", pady=(8, 0))
        self.approve_btn = ttk.Button(row2, text="✔ Approve", style="Ok.TButton", command=self.approve)
        self.approve_btn.pack(side="left", fill="x", expand=True)
        self.export_btn = ttk.Button(row2, text="Export", command=self.export)
        self.export_btn.pack(side="left", padx=(8, 0))
        ttk.Label(rbottom, text="Questions from Gemini", style="H.TLabel").pack(anchor="w", pady=(10, 2))
        self.questions = scrolledtext.ScrolledText(rbottom, wrap="word", height=2, width=40, bg=FIELD,
                                                   fg=FIELD_TEXT, relief="flat", padx=8, pady=6,
                                                   font=("Segoe UI", 10), state="disabled")
        self.questions.pack(fill="x")
        self.canvas = tk.Canvas(rin, bg=PANEL_DARK, highlightthickness=0, width=300, height=120)
        self.canvas.pack(fill="both", expand=True, pady=(6, 0))
        self.canvas.bind("<Configure>", lambda e: self._draw_visual())

        # status bar
        bar = ttk.Frame(self.root)
        bar.pack(fill="x", padx=14, pady=(6, 8))
        self.status = ttk.Label(bar, text="", foreground=MUTED)
        self.status.pack(side="left")
        self.progress = ttk.Progressbar(bar, mode="indeterminate", length=180)
        self.progress.pack(side="right")

        self.root.bind_all("<Button-1>", self._on_click_anywhere, add="+")
        self.root.bind_all("<Escape>", lambda e: self.discard_held() if self.held else None, add="+")
        self.root.bind("<Control-Shift-S>", lambda e: self.take_screenshot())
        self.root.bind("<Control-Shift-V>", lambda e: self.paste_clipboard_image())

    # -- state --------------------------------------------------------------
    def refresh_status(self, msg=None):
        if msg is None:
            if self.demo:
                msg = "Demo mode: no Gemini calls are made."
            elif not self.api_key:
                msg = "No Gemini API key - open Settings."
            elif not self.image_model:
                msg = "Pick an image model in Settings (use 'Fetch models')."
            else:
                msg = f"Ready  ·  Gemini image model: {self.image_model}"
        self.status.config(text=msg)
        has = self.visual is not None
        for btn, need_visual in [(self.send_btn, False), (self.shot_btn, False), (self.exec_btn, False),
                                 (self.change_btn, True),
                                 (self.approve_btn, True), (self.export_btn, True)]:
            btn.state(["disabled"] if self.busy or (need_visual and not has) else ["!disabled"])
        self._update_send_button()

    def _ready(self):
        if self.demo:
            return True
        if not self.api_key:
            messagebox.showwarning(APP_NAME, "Add your Gemini API key in Settings first.")
            return False
        if not self.image_model:
            messagebox.showwarning(APP_NAME, "Choose an image model in Settings "
                                             "('Fetch models' lists the ones your key can use).")
            return False
        return True

    # -- background work ----------------------------------------------------
    def run_task(self, label, fn, on_done, on_fail=None):
        self.busy = True
        self.progress.start(12)
        self.refresh_status(label + "...")

        def worker():
            try:
                self.jobs.put((on_done, fn(), None, on_fail))
            except Exception as e:  # reported in the UI thread
                self.jobs.put((on_done, None, e, on_fail))

        threading.Thread(target=worker, daemon=True).start()

    def _poll(self):
        try:
            while True:
                on_done, result, err, on_fail = self.jobs.get_nowait()
                self.busy = False
                self.progress.stop()
                if err is not None:
                    self.refresh_status()
                    (on_fail or (lambda e: messagebox.showerror(APP_NAME, str(e))))(err)
                else:
                    on_done(result)
                    self.refresh_status()
        except queue.Empty:
            pass
        self.root.after(100, self._poll)

    def _img_call(self, prompt, images):
        images = list(images)
        if self.demo:
            return lambda: demo_image(prompt, images)
        key, model = self.api_key, self.image_model
        return lambda: gemini.generate_image(key, model, prompt, images)

    # -- Gemini actions -----------------------------------------------------
    def send(self):
        desc = self.gemini_prompt.get("1.0", "end").strip()
        if not desc:
            self.show_steps()
            return
        if not self._ready():
            return
        if self.area:
            prompt, images = AREA_PROMPT.format(desc=desc), [(self.area["image"], self.area["mime"])]
        else:
            prompt, images = CREATE_PROMPT.format(desc=desc), []
        prompt += QUESTION_NOTE
        self.run_task("Gemini is drawing it", self._img_call(prompt, images), self._set_visual)

    def apply_change(self):
        change = self.change.get("1.0", "end").strip()
        if not change:
            messagebox.showinfo(APP_NAME, "Type the change first, e.g. 'remove the lights'.")
            return
        if self.visual is None or not self._ready():
            return
        prompt = CHANGE_PROMPT.format(change=change) + QUESTION_NOTE

        def done(result):
            self._set_visual(result)
            self.change.delete("1.0", "end")

        self.run_task("Gemini is making the change",
                      self._img_call(prompt, [(self.visual["image"], self.visual["mime"])]), done)

    def _set_visual(self, result):
        image, mime, notes = result
        self.visual = {"image": image, "mime": mime}
        self.approved = False
        self._set_questions(notes)
        self._draw_visual()

    def _set_questions(self, text):
        self.questions.config(state="normal")
        self.questions.delete("1.0", "end")
        self.questions.insert("1.0", (text or "").strip() or "No questions.")
        self.questions.config(state="disabled")

    def _prompt_changed(self, _event=None):
        self.gemini_prompt.edit_modified(False)  # re-arm so the next change fires again
        self._update_send_button()

    def _update_send_button(self):
        if self.gemini_prompt.get("1.0", "end").strip():
            self.send_btn.config(text="Send to Gemini", style="Accent.TButton", command=self.send)
        else:
            self.send_btn.config(text="Gemini", style="TButton", command=self.show_steps)

    def execute(self):
        request = self.desc.get("1.0", "end").strip()
        if not request:
            messagebox.showinfo(APP_NAME, "Type what you want in 'What do you want here?' first, "
                                          "e.g. 'Remove the lights'.")
            return
        self.anthropic_key = (self.anthropic_key or "").strip()
        if not self.anthropic_key:
            messagebox.showwarning(APP_NAME, "Execute needs an Anthropic API key in Settings.\n"
                                   "Buying credits alone is not enough - the app needs the key itself.\n\n"
                                   "1. Go to console.anthropic.com > API Keys > Create Key, copy it\n"
                                   "2. Paste it in Settings > Anthropic API key, tick Remember, Save\n\n"
                                   "(This is separate from your Claude app subscription.)")
            self.open_settings()
            return
        try:
            import pc2_executor
        except ImportError as e:
            messagebox.showerror(APP_NAME, f"Missing package ({e.name}). In the app folder run:\n\n"
                                           "py -m pip install -r requirements.txt")
            return
        if not messagebox.askyesno(APP_NAME, "Claude will now control your mouse and keyboard to do this "
                                   f"in Planet Coaster 2:\n\n\"{request}\"\n\n"
                                   "Have PC2 open and visible. Don't touch the mouse while it works.\n"
                                   "To STOP at any time, move the mouse hard into the TOP-LEFT corner.\n\n"
                                   "This uses your Anthropic API key (it costs a little per run). Start?"):
            return
        log_dir = os.path.join(os.path.expanduser("~"), "Documents", "PC2 AI Theme Creator", "logs")
        os.makedirs(log_dir, exist_ok=True)
        log_path = os.path.join(log_dir, time.strftime("%Y-%m-%d %H-%M-%S") + ".txt")
        area = self.area

        def log(line):
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(time.strftime("%H:%M:%S ") + line + "\n")

        def work():
            log(f"Request: {request}")
            ex = pc2_executor.PC2Executor(api_key=self.anthropic_key or None, log=log)
            result = ex.run(request, area["image"] if area else None)
            log(f"Result: {result}")
            return result

        def done(result):
            self.root.deiconify()
            self.root.lift()
            messagebox.showinfo(APP_NAME, f"{result}\n\nFull log: {log_path}")

        def fail(err):
            self.root.deiconify()
            messagebox.showerror(APP_NAME, f"Execute failed: {err}\n\nLog: {log_path}")

        self.root.iconify()  # get the app out of the way so Claude sees the game
        self.run_task("Claude is working in PC2", work, done, fail)

    def show_steps(self):
        messagebox.showinfo(APP_NAME + " - steps", STEPS_TEXT)

    def approve(self):
        if self.visual is None:
            return
        self.approved = True
        self._draw_visual()
        folder = os.path.join(os.path.expanduser("~"), "Documents", "PC2 AI Theme Creator",
                              time.strftime("%Y-%m-%d %H-%M-%S"))
        try:
            self._write_images(folder)
        except OSError as e:
            messagebox.showerror(APP_NAME, f"Approved, but could not save the images: {e}")
            return
        self.refresh_status(f"Approved. Saved to {folder}")
        messagebox.showinfo(APP_NAME, "Approved.\n\nThe approved image and your area screenshot are saved in:\n"
                            f"{folder}\n\nTo build it in Planet Coaster 2, say what you want in 'What do you want "
                            "here?' and press 'Execute in PC2'.")

    # -- drawing ------------------------------------------------------------
    def _fit(self, canvas, data, key):
        w, h = max(canvas.winfo_width(), 50), max(canvas.winfo_height(), 50)
        img = Image.open(io.BytesIO(data))
        img.thumbnail((w - 16, h - 16))
        self._photos[key] = ImageTk.PhotoImage(img)
        canvas.create_image(w // 2, h // 2, image=self._photos[key])
        return w, h

    def _draw_area(self):
        c = self.area_canvas
        c.delete("all")
        if self.area is None:
            w, h = max(c.winfo_width(), 50), max(c.winfo_height(), 50)
            c.create_text(w // 2, h // 2, fill=MUTED, font=("Segoe UI", 11), justify="center",
                          text="📷 Take a screenshot of your park,\nthen click here to put it in this box")
            self.area_remove.place_forget()
        else:
            self._fit(c, self.area["image"], "area")
            self.area_remove.place(relx=1.0, x=-6, y=6, anchor="ne")

    def _draw_visual(self):
        c = self.canvas
        c.delete("all")
        if self.visual is None:
            w, h = max(c.winfo_width(), 50), max(c.winfo_height(), 50)
            c.create_text(w // 2, h // 2, fill=MUTED, font=("Segoe UI", 13), justify="center",
                          text="Gemini's visual will appear here.")
            return
        self._fit(c, self.visual["image"], "visual")
        if self.approved:
            c.create_rectangle(10, 10, 164, 46, fill=TURQUOISE, outline="")
            c.create_text(87, 28, text="✔ APPROVED", fill=NAVY, font=("Segoe UI", 14, "bold"))

    def remove_area(self):
        self.area = None
        self._draw_area()

    # -- screenshots ----------------------------------------------------------
    def take_screenshot(self):
        if self.busy:
            return
        delay = {"3 s": 3, "5 s": 5, "10 s": 10}.get(self.delay.get(), 0)
        self.root.withdraw()  # hide the app so it isn't in the picture
        # give the window time to disappear (and you time to switch to the game)
        self.root.after(350 + delay * 1000, self._grab_screen)

    def _grab_screen(self):
        try:
            shot = ImageGrab.grab()
        except Exception as e:
            self.root.deiconify()
            messagebox.showerror(APP_NAME, f"Could not take a screenshot: {e}")
            return
        ScreenshotOverlay(self, shot)

    def _overlay_done(self, image):
        """Called by the overlay with the cropped PIL image, or None if cancelled."""
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()
        if image is not None:
            self.hold(image)

    def paste_clipboard_image(self):
        """Ctrl+Shift+V: hold an image already on the system clipboard (e.g. from Win+Shift+S)."""
        try:
            img = ImageGrab.grabclipboard()
        except Exception:
            img = None
        if not isinstance(img, Image.Image):
            self.refresh_status("No image on the clipboard.")
            return
        self.hold(img)

    def hold(self, pil_image):
        buf = io.BytesIO()
        pil_image.convert("RGB").save(buf, "PNG")
        self.held = {"image": buf.getvalue(), "mime": "image/png"}
        thumb = pil_image.copy()
        thumb.thumbnail((72, 44))
        self._photos["held"] = ImageTk.PhotoImage(thumb)
        self.hold_thumb.config(image=self._photos["held"])
        self.hold_bar.pack(fill="x", padx=14, pady=(0, 8), before=self.body)
        for p in (self.left, self.right):
            p.config(highlightbackground=SUN_YELLOW, highlightcolor=SUN_YELLOW, cursor="hand2")
        self.refresh_status(f"Screenshot held ({pil_image.width}×{pil_image.height}). Click a box to place it.")

    def discard_held(self):
        self.held = None
        self.hold_bar.pack_forget()
        for p in (self.left, self.right):
            p.config(highlightbackground=PANEL, highlightcolor=PANEL, cursor="")
        self.refresh_status()

    def _on_click_anywhere(self, event):
        if not self.held or isinstance(event.widget, (ttk.Button, tk.Button)):
            return None
        w, target = event.widget, None
        while w is not None:
            if w is self.left:
                target = "area"
                break
            if w is self.right:
                target = "visual"
                break
            w = getattr(w, "master", None)
        if target is None:
            return None  # not a box: keep holding the screenshot
        shot = self.held
        self.discard_held()
        if target == "area":
            self.area = shot
            self._draw_area()
            self.refresh_status("Screenshot put in 'Area to Update or Create'.")
        else:
            self._set_visual((shot["image"], shot["mime"], ""))
            self.refresh_status("Screenshot put in the Gemini box: use Direct change to edit it.")
        return "break"

    # -- files --------------------------------------------------------------
    @staticmethod
    def _ext(mime):
        return {"image/jpeg": "jpg", "image/webp": "webp"}.get(mime, "png")

    def _write_images(self, folder):
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, f"visual.{self._ext(self.visual['mime'])}"), "wb") as f:
            f.write(self.visual["image"])
        if self.area:
            with open(os.path.join(folder, f"area_before.{self._ext(self.area['mime'])}"), "wb") as f:
                f.write(self.area["image"])
        with open(os.path.join(folder, "gemini_request.txt"), "w", encoding="utf-8") as f:
            f.write(self.gemini_prompt.get("1.0", "end").strip() + "\n")

    def export(self):
        if self.visual is None:
            return
        folder = filedialog.askdirectory(title="Export to folder")
        if folder:
            self._write_images(folder)
            self.refresh_status(f"Exported to {folder}")

    @staticmethod
    def _pack_img(d):
        return {**d, "image": base64.b64encode(d["image"]).decode()} if d else None

    @staticmethod
    def _unpack_img(d):
        return {**d, "image": base64.b64decode(d["image"])} if d else None

    def save_project(self):
        path = filedialog.asksaveasfilename(title="Save project", defaultextension=".pc2theme",
                                            filetypes=[("PC2 theme project", "*.pc2theme")])
        if not path:
            return
        data = {"request": self.desc.get("1.0", "end").strip(), "approved": self.approved,
                "gemini_request": self.gemini_prompt.get("1.0", "end").strip(),
                "area": self._pack_img(self.area), "visual": self._pack_img(self.visual)}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        self.refresh_status(f"Saved {os.path.basename(path)}")

    def open_project(self):
        path = filedialog.askopenfilename(title="Open project",
                                          filetypes=[("PC2 theme project", "*.pc2theme"), ("All files", "*.*")])
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            area, visual = self._unpack_img(data.get("area")), self._unpack_img(data.get("visual"))
        except (OSError, ValueError, KeyError, TypeError) as e:
            messagebox.showerror(APP_NAME, f"Could not open project: {e}")
            return
        self.area, self.visual = area, visual
        self.approved = bool(data.get("approved")) and visual is not None
        self.desc.delete("1.0", "end")
        self.desc.insert("1.0", data.get("request", ""))
        self.gemini_prompt.delete("1.0", "end")
        self.gemini_prompt.insert("1.0", data.get("gemini_request", ""))
        self._draw_area()
        self._draw_visual()
        self.refresh_status(f"Opened {os.path.basename(path)}")

    def open_settings(self):
        SettingsDialog(self)


# ---- single instance -------------------------------------------------------
# The first copy listens on a private localhost port. A second copy that finds
# it there asks it to come to the front, then exits. Nothing leaves this PC.
INSTANCE_PORT = 47653
HELLO, WELCOME = b"PC2-THEME-SHOW\n", b"PC2-THEME-OK\n"


def ask_running_copy_to_show():
    """Return True if another copy of the app is running (and was told to show itself)."""
    try:
        with socket.create_connection(("127.0.0.1", INSTANCE_PORT), timeout=1.5) as s:
            s.sendall(HELLO)
            return s.recv(64) == WELCOME
    except OSError:
        return False


def claim_single_instance():
    """Bind the instance port. Returns the listening socket, or None if it is taken."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if os.name == "nt":
        s.setsockopt(socket.SOL_SOCKET, getattr(socket, "SO_EXCLUSIVEADDRUSE", -5), 1)
    else:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind(("127.0.0.1", INSTANCE_PORT))
        s.listen(5)
        return s
    except OSError:
        s.close()
        return None


def serve_show_requests(listener, root):
    def bring_to_front():
        root.deiconify()
        root.lift()
        root.attributes("-topmost", True)
        root.after(300, lambda: root.attributes("-topmost", False))
        root.focus_force()

    requests = queue.Queue()

    def check():  # runs on the Tk thread; Tk must not be touched from the socket thread
        try:
            while True:
                requests.get_nowait()
                bring_to_front()
        except queue.Empty:
            pass
        root.after(200, check)

    root.after(200, check)

    def loop():
        while True:
            try:
                conn, _ = listener.accept()
            except OSError:
                return
            with conn:
                conn.settimeout(1.5)
                try:
                    if conn.recv(64) == HELLO:
                        conn.sendall(WELCOME)
                        requests.put(True)
                except OSError:
                    pass

    threading.Thread(target=loop, daemon=True).start()


def main():
    if ask_running_copy_to_show():
        return  # already open: that window was brought to the front
    listener = claim_single_instance()
    if listener is None and ask_running_copy_to_show():
        return  # another copy started at the same moment
    root = tk.Tk()
    if listener is not None:
        serve_show_requests(listener, root)
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
