"""PC2 AI Theme Creator

Describe a theme -> Google Gemini draws a concept visual -> refine until you
approve it -> Gemini writes a step-by-step build guide you follow in
Planet Coaster 2.

Run:  python pc2_ai_theme_creator.py
Needs: Python 3.9+ with tkinter, and Pillow  (pip install -r requirements.txt)
"""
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

from PIL import Image, ImageDraw, ImageTk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gemini_client as gemini  # noqa: E402

APP_NAME = "PC2 AI Theme Creator"
CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".pc2_ai_theme_creator.json")

# ---- colours ---------------------------------------------------------------
BG = "#14121f"
PANEL = "#1f1c30"
FIELD = "#2a2640"
TEXT = "#ecebf5"
MUTED = "#9a96b8"
ACCENT = "#ff4fa3"
ACCENT2 = "#3fd8ff"
OK = "#4ee39a"

# ---- prompts ---------------------------------------------------------------
VISUAL_PROMPT = """Create a single concept image of a theme-park build designed for the
video game Planet Coaster 2.

Theme description from the player:
{desc}

Requirements:
- Show the build from an elevated three-quarter view, like an in-game screenshot,
  with guests and paths around it for scale.
- Make it buildable: clear structure, distinct facade, signage area, lighting,
  and a believable footprint on flat ground.
- No text, captions, watermarks or UI overlays in the image."""

REFINE_PROMPT = """Here is the current concept image for a Planet Coaster 2 build.
Original theme description:
{desc}

Change it according to this feedback, keeping everything else the same:
{feedback}

No text, captions, watermarks or UI overlays in the image."""

GUIDE_PROMPT = """You are helping a Planet Coaster 2 player recreate the attached approved
concept image in the game's build mode.

Theme description:
{desc}

{pieces_block}

Write a practical build guide in Markdown with these sections:
1. Overview - one paragraph on the look and feel.
2. Footprint & layout - approximate size in metres, orientation, entrance/exit,
   where paths connect.
3. Colour palette - 4-8 colours with hex codes and where each is used.
4. Build order - numbered steps: foundation, walls, roof, facade, signage,
   interior, lighting, landscaping. Each step says what to place, roughly where,
   and roughly how big.
5. Lighting & effects - day and night look.
6. Guest flow & extras - queue/paths, nearby facilities, benches, bins.
7. Final checklist.

Accuracy rules (important):
- Do NOT invent names of specific in-game pieces, menus, buttons or tools.
{piece_rule}
- If you are unsure about a game mechanic, say so instead of guessing."""

PIECES_WITH_LIST = """Available pieces (exported from the player's own game - use ONLY these
names when naming a piece):
{pieces}"""
RULE_WITH_LIST = "- You may name a piece only if it appears exactly in the 'Available pieces' list; otherwise describe it generically."
RULE_NO_LIST = "- Describe pieces generically by shape, material, size and colour (e.g. 'a 4 m tall brick wall section')."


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
def demo_image(prompt, ref_image=None):
    time.sleep(1.0)
    img = Image.new("RGB", (1024, 640), "#1b1030")
    d = ImageDraw.Draw(img)
    for i in range(0, 1024, 32):
        d.line([(512, 300), (i * 2 - 512, 640)], fill="#3a1a5a")
    d.rectangle([300, 180, 724, 470], fill="#2b2250", outline=ACCENT, width=6)
    d.rectangle([450, 360, 574, 470], fill="#120c22", outline=ACCENT2, width=4)
    d.rectangle([330, 200, 694, 260], fill=ACCENT)
    d.text((340, 520), "DEMO MODE - placeholder image (no Gemini call made)", fill=TEXT)
    d.text((340, 545), "Add a Gemini API key in Settings for real concept art.", fill=MUTED)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue(), "image/png", "Demo mode."


def demo_text(prompt, image=None):
    time.sleep(1.0)
    return ("# Demo build guide\n\nThis is placeholder text from demo mode. Turn demo mode off "
            "in Settings and add your Gemini API key to get a real guide.\n")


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
        ttk.Label(self, text="Text model", style="Panel.TLabel").grid(row=3, column=0, **pad)
        self.text_model = ttk.Combobox(self, width=44, values=app.text_models)
        self.text_model.set(app.text_model)
        self.text_model.grid(row=3, column=1, **pad)
        ttk.Button(self, text="Fetch models", command=self.fetch).grid(row=2, column=2, rowspan=2, **pad)
        self.info = ttk.Label(self, text="'Fetch models' asks Gemini which models your key can use.",
                              style="Muted.TLabel")
        self.info.grid(row=4, column=0, columnspan=3, **pad)

        self.demo = tk.BooleanVar(value=app.demo)
        ttk.Checkbutton(self, text="Demo mode (no API calls, placeholder results - for trying the app)",
                        variable=self.demo, style="Panel.TCheckbutton"
                        ).grid(row=5, column=0, columnspan=3, **pad)

        row = ttk.Frame(self, style="Panel.TFrame")
        row.grid(row=6, column=0, columnspan=3, sticky="e", padx=10, pady=10)
        ttk.Button(row, text="Cancel", command=self.destroy).pack(side="right", padx=4)
        ttk.Button(row, text="Save", style="Accent.TButton", command=self.save).pack(side="right", padx=4)

    def fetch(self):
        key = self.key.get().strip()
        self.info.config(text="Asking Gemini for models...")

        def done(result):
            image, text = result
            if not self.winfo_exists():
                return
            self.image_model.config(values=image)
            self.text_model.config(values=text)
            if image and self.image_model.get() not in image:
                self.image_model.set(image[0])
            if text and self.text_model.get() not in text:
                self.text_model.set(text[0])
            self.info.config(text=f"Found {len(image)} image model(s) and {len(text)} text model(s).")

        def fail(err):
            if self.winfo_exists():
                self.info.config(text=str(err)[:90])

        self.app.run_task("Fetching models", lambda: gemini.list_models(key), done, fail)

    def save(self):
        a = self.app
        a.api_key = self.key.get().strip()
        a.image_model = self.image_model.get().strip()
        a.text_model = self.text_model.get().strip()
        a.image_models = list(self.image_model.cget("values"))
        a.text_models = list(self.text_model.cget("values"))
        a.demo = self.demo.get()
        a.cfg.update(image_model=a.image_model, text_model=a.text_model, demo=a.demo)
        if self.remember.get():
            a.cfg["api_key"] = a.api_key
        else:
            a.cfg.pop("api_key", None)
        save_config(a.cfg)
        a.refresh_status()
        self.destroy()


# ---- main window -----------------------------------------------------------
class App:
    STEPS = ["1 Describe", "2 Visualize", "3 Approve", "4 Build guide"]

    def __init__(self, root):
        self.root = root
        self.cfg = load_config()
        self.api_key = os.environ.get("GEMINI_API_KEY") or self.cfg.get("api_key", "")
        self.image_model = self.cfg.get("image_model", "")
        self.text_model = self.cfg.get("text_model", "")
        self.image_models, self.text_models = [], []
        self.demo = self.cfg.get("demo", False)
        self.pieces = []
        self.versions = []  # dicts: image, mime, prompt, notes
        self.current = None
        self.approved = None
        self.guide = ""
        self.busy = False
        self.jobs = queue.Queue()
        self._photo = None

        root.title(APP_NAME)
        root.geometry("1200x780")
        root.minsize(980, 640)
        root.configure(bg=BG)
        self._style()
        self._build()
        self.refresh_status()
        root.after(100, self._poll)

    # -- look ---------------------------------------------------------------
    def _style(self):
        s = ttk.Style(self.root)
        s.theme_use("clam")
        s.configure(".", background=BG, foreground=TEXT, fieldbackground=FIELD,
                    bordercolor=FIELD, font=("Segoe UI", 10))
        s.configure("TFrame", background=BG)
        s.configure("Panel.TFrame", background=PANEL)
        s.configure("TLabel", background=BG, foreground=TEXT)
        s.configure("Panel.TLabel", background=PANEL, foreground=TEXT)
        s.configure("Muted.TLabel", background=PANEL, foreground=MUTED, font=("Segoe UI", 9))
        s.configure("Title.TLabel", background=BG, foreground=ACCENT, font=("Segoe UI", 20, "bold"))
        s.configure("H.TLabel", background=PANEL, foreground=ACCENT2, font=("Segoe UI", 11, "bold"))
        s.configure("Step.TLabel", background=BG, foreground=MUTED, font=("Segoe UI", 10, "bold"))
        s.configure("StepOn.TLabel", background=BG, foreground=ACCENT, font=("Segoe UI", 10, "bold"))
        s.configure("StepDone.TLabel", background=BG, foreground=OK, font=("Segoe UI", 10, "bold"))
        s.configure("Panel.TCheckbutton", background=PANEL, foreground=TEXT)
        s.configure("TButton", background=FIELD, foreground=TEXT, padding=(10, 6), borderwidth=0)
        s.map("TButton", background=[("disabled", "#24212f"), ("active", "#3a3558")],
              foreground=[("disabled", "#5d5978")])
        s.configure("Accent.TButton", background=ACCENT, foreground="#14121f", font=("Segoe UI", 10, "bold"))
        s.map("Accent.TButton", background=[("disabled", "#4a2a3d"), ("active", "#ff79bb")])
        s.configure("Ok.TButton", background=OK, foreground="#14121f", font=("Segoe UI", 10, "bold"))
        s.map("Ok.TButton", background=[("disabled", "#264a39"), ("active", "#7af0b6")])
        s.configure("TNotebook", background=BG, borderwidth=0)
        s.configure("TNotebook.Tab", background=PANEL, foreground=MUTED, padding=(14, 6))
        s.map("TNotebook.Tab", background=[("selected", FIELD)], foreground=[("selected", TEXT)])
        s.configure("Horizontal.TProgressbar", background=ACCENT, troughcolor=PANEL)

    def _text(self, parent, height):
        return tk.Text(parent, height=height, wrap="word", bg=FIELD, fg=TEXT, insertbackground=TEXT,
                       relief="flat", padx=8, pady=6, font=("Segoe UI", 10))

    def _build(self):
        top = ttk.Frame(self.root)
        top.pack(fill="x", padx=14, pady=(12, 4))
        ttk.Label(top, text=APP_NAME, style="Title.TLabel").pack(side="left")
        for label, cmd in [("Settings", self.open_settings), ("Open project", self.open_project),
                           ("Save project", self.save_project), ("Load game piece list", self.load_pieces)]:
            ttk.Button(top, text=label, command=cmd).pack(side="right", padx=3)

        steps = ttk.Frame(self.root)
        steps.pack(fill="x", padx=16, pady=(0, 8))
        self.step_labels = []
        for i, name in enumerate(self.STEPS):
            lbl = ttk.Label(steps, text=name, style="Step.TLabel")
            lbl.pack(side="left")
            self.step_labels.append(lbl)
            if i < len(self.STEPS) - 1:
                ttk.Label(steps, text="  ›  ", style="Step.TLabel").pack(side="left")

        body = ttk.Frame(self.root)
        body.pack(fill="both", expand=True, padx=14)

        # left column
        left = ttk.Frame(body, style="Panel.TFrame", width=380)
        left.pack(side="left", fill="y", padx=(0, 10))
        left.pack_propagate(False)
        inner = ttk.Frame(left, style="Panel.TFrame")
        inner.pack(fill="both", expand=True, padx=12, pady=10)

        ttk.Label(inner, text="Describe your theme", style="H.TLabel").pack(anchor="w")
        ttk.Label(inner, text="What, where, mood, colours, era, size...", style="Muted.TLabel").pack(anchor="w")
        self.desc = self._text(inner, 7)
        self.desc.pack(fill="x", pady=(4, 6))
        self.gen_btn = ttk.Button(inner, text="Generate visual", style="Accent.TButton", command=self.generate)
        self.gen_btn.pack(fill="x")

        ttk.Label(inner, text="Refine", style="H.TLabel").pack(anchor="w", pady=(14, 0))
        ttk.Label(inner, text="Tell Gemini what to change in the current visual", style="Muted.TLabel").pack(anchor="w")
        self.feedback = self._text(inner, 3)
        self.feedback.pack(fill="x", pady=(4, 6))
        self.refine_btn = ttk.Button(inner, text="Refine current visual", command=self.refine)
        self.refine_btn.pack(fill="x")

        ttk.Label(inner, text="Versions", style="H.TLabel").pack(anchor="w", pady=(14, 4))
        self.version_list = tk.Listbox(inner, height=6, bg=FIELD, fg=TEXT, relief="flat",
                                       selectbackground=ACCENT, selectforeground=BG, activestyle="none",
                                       highlightthickness=0)
        self.version_list.pack(fill="both", expand=True)
        self.version_list.bind("<<ListboxSelect>>", self._pick_version)

        self.approve_btn = ttk.Button(inner, text="Approve visual & write build guide",
                                      style="Ok.TButton", command=self.approve)
        self.approve_btn.pack(fill="x", pady=(10, 0))
        self.pieces_lbl = ttk.Label(inner, text="", style="Muted.TLabel", wraplength=350)
        self.pieces_lbl.pack(anchor="w", pady=(8, 0))

        # right column
        right = ttk.Frame(body)
        right.pack(side="left", fill="both", expand=True)
        self.tabs = ttk.Notebook(right)
        self.tabs.pack(fill="both", expand=True)
        vis = ttk.Frame(self.tabs, style="Panel.TFrame")
        self.canvas = tk.Canvas(vis, bg=PANEL, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda e: self._show_image())
        self.tabs.add(vis, text="Visual")
        g = ttk.Frame(self.tabs, style="Panel.TFrame")
        self.guide_box = scrolledtext.ScrolledText(g, wrap="word", bg=FIELD, fg=TEXT, relief="flat",
                                                   insertbackground=TEXT, padx=12, pady=10,
                                                   font=("Consolas", 10))
        self.guide_box.pack(fill="both", expand=True)
        self.tabs.add(g, text="Build guide")
        row = ttk.Frame(right)
        row.pack(fill="x", pady=6)
        self.export_btn = ttk.Button(row, text="Export (image + guide)", command=self.export)
        self.export_btn.pack(side="right")

        # status bar
        bar = ttk.Frame(self.root)
        bar.pack(fill="x", padx=14, pady=(0, 10))
        self.status = ttk.Label(bar, text="", foreground=MUTED)
        self.status.pack(side="left")
        self.progress = ttk.Progressbar(bar, mode="indeterminate", length=180)
        self.progress.pack(side="right")

    # -- state --------------------------------------------------------------
    def refresh_status(self, msg=None):
        if msg is None:
            if self.demo:
                msg = "Demo mode: no Gemini calls are made."
            elif not self.api_key:
                msg = "No Gemini API key - open Settings."
            elif not self.image_model or not self.text_model:
                msg = "Pick models in Settings (use 'Fetch models')."
            else:
                msg = f"Ready  ·  image: {self.image_model}  ·  text: {self.text_model}"
        self.status.config(text=msg)
        has = self.current is not None
        self.gen_btn.state(["disabled"] if self.busy else ["!disabled"])
        self.refine_btn.state(["disabled"] if self.busy or not has else ["!disabled"])
        self.approve_btn.state(["disabled"] if self.busy or not has else ["!disabled"])
        self.export_btn.state(["disabled"] if self.busy or not has else ["!disabled"])
        if self.pieces:
            self.pieces_lbl.config(text=f"Game piece list loaded: {len(self.pieces)} pieces. "
                                        "The guide will only name pieces from this list.")
        else:
            self.pieces_lbl.config(text="No game piece list loaded: the guide will describe pieces "
                                        "generically instead of guessing in-game names.")
        step = 0
        if self.versions:
            step = 2
        if self.approved is not None:
            step = 3
        if self.guide:
            step = 4
        for i, lbl in enumerate(self.step_labels):
            lbl.config(style="StepDone.TLabel" if i < step else "StepOn.TLabel" if i == step else "Step.TLabel")

    def _ready(self):
        if self.demo:
            return True
        if not self.api_key:
            messagebox.showwarning(APP_NAME, "Add your Gemini API key in Settings first.")
            return False
        if not self.image_model or not self.text_model:
            messagebox.showwarning(APP_NAME, "Choose an image model and a text model in Settings "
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

    def _img_call(self, prompt, ref=None, mime="image/png"):
        if self.demo:
            return lambda: demo_image(prompt, ref)
        key, model = self.api_key, self.image_model
        return lambda: gemini.generate_image(key, model, prompt, ref, mime)

    # -- actions ------------------------------------------------------------
    def generate(self):
        desc = self.desc.get("1.0", "end").strip()
        if not desc:
            messagebox.showinfo(APP_NAME, "Describe your theme first.")
            return
        if not self._ready():
            return
        prompt = VISUAL_PROMPT.format(desc=desc)
        self.run_task("Gemini is drawing your concept", self._img_call(prompt),
                      lambda r: self._add_version(r, prompt, "New"))

    def refine(self):
        fb = self.feedback.get("1.0", "end").strip()
        if not fb:
            messagebox.showinfo(APP_NAME, "Type what you want changed first.")
            return
        if not self._ready():
            return
        v = self.versions[self.current]
        prompt = REFINE_PROMPT.format(desc=self.desc.get("1.0", "end").strip(), feedback=fb)
        self.run_task("Gemini is refining the concept", self._img_call(prompt, v["image"], v["mime"]),
                      lambda r: self._add_version(r, prompt, "Refined: " + fb[:30]))

    def _add_version(self, result, prompt, label):
        image, mime, notes = result
        self.versions.append({"image": image, "mime": mime, "prompt": prompt, "notes": notes, "label": label})
        self.version_list.insert("end", f"v{len(self.versions)}  {label}")
        self._select(len(self.versions) - 1)
        self.feedback.delete("1.0", "end")

    def _select(self, idx):
        self.current = idx
        self.version_list.selection_clear(0, "end")
        self.version_list.selection_set(idx)
        self.version_list.see(idx)
        self.tabs.select(0)
        self._show_image()
        self.refresh_status()

    def _pick_version(self, _):
        sel = self.version_list.curselection()
        if sel:
            self._select(sel[0])

    def _show_image(self):
        self.canvas.delete("all")
        w, h = max(self.canvas.winfo_width(), 50), max(self.canvas.winfo_height(), 50)
        if self.current is None:
            self.canvas.create_text(w // 2, h // 2, fill=MUTED, font=("Segoe UI", 13),
                                    text="Describe a theme and press 'Generate visual'.\n"
                                         "Your Gemini concept will appear here.", justify="center")
            return
        img = Image.open(io.BytesIO(self.versions[self.current]["image"]))
        img.thumbnail((w - 20, h - 20))
        self._photo = ImageTk.PhotoImage(img)
        self.canvas.create_image(w // 2, h // 2, image=self._photo)
        if self.approved == self.current:
            self.canvas.create_text(20, 20, anchor="nw", text="✔ APPROVED", fill=OK,
                                    font=("Segoe UI", 14, "bold"))

    def approve(self):
        if self.current is None or not self._ready():
            return
        self.approved = self.current
        v = self.versions[self.current]
        if self.pieces:
            pieces_block = PIECES_WITH_LIST.format(pieces="\n".join(self.pieces))
            rule = RULE_WITH_LIST
        else:
            pieces_block, rule = "", RULE_NO_LIST
        prompt = GUIDE_PROMPT.format(desc=self.desc.get("1.0", "end").strip(),
                                     pieces_block=pieces_block, piece_rule=rule)
        self._show_image()
        if self.demo:
            fn = lambda: demo_text(prompt)  # noqa: E731
        else:
            key, model, img, mime = self.api_key, self.text_model, v["image"], v["mime"]
            fn = lambda: gemini.generate_text(key, model, prompt, img, mime)  # noqa: E731
        self.run_task("Gemini is writing your build guide", fn, self._show_guide)

    def _show_guide(self, text):
        self.guide = text
        self.guide_box.delete("1.0", "end")
        self.guide_box.insert("1.0", text)
        self.tabs.select(1)

    def load_pieces(self):
        path = filedialog.askopenfilename(title="Load game piece list",
                                          filetypes=[("Text or CSV", "*.txt *.csv"), ("All files", "*.*")])
        if not path:
            return
        with open(path, encoding="utf-8", errors="replace") as f:
            names = [line.split(",")[0].strip() for line in f]
        self.pieces = sorted({n for n in names if n and not n.startswith("#")})
        self.refresh_status()

    def _ext(self, mime):
        return {"image/jpeg": "jpg", "image/webp": "webp"}.get(mime, "png")

    def export(self):
        if self.current is None:
            return
        folder = filedialog.askdirectory(title="Export to folder")
        if not folder:
            return
        idx = self.approved if self.approved is not None else self.current
        v = self.versions[idx]
        img_name = f"concept.{self._ext(v['mime'])}"
        with open(os.path.join(folder, img_name), "wb") as f:
            f.write(v["image"])
        guide = self.guide_box.get("1.0", "end").strip() or "_No build guide yet - approve a visual first._"
        with open(os.path.join(folder, "build_guide.md"), "w", encoding="utf-8") as f:
            f.write(f"# {APP_NAME} build\n\n![concept]({img_name})\n\n"
                    f"**Theme:** {self.desc.get('1.0', 'end').strip()}\n\n{guide}\n")
        self.refresh_status(f"Exported to {folder}")

    def save_project(self):
        path = filedialog.asksaveasfilename(title="Save project", defaultextension=".pc2theme",
                                            filetypes=[("PC2 theme project", "*.pc2theme")])
        if not path:
            return
        import base64
        data = {
            "description": self.desc.get("1.0", "end").strip(),
            "guide": self.guide_box.get("1.0", "end").strip(),
            "approved": self.approved,
            "pieces": self.pieces,
            "versions": [{**v, "image": base64.b64encode(v["image"]).decode()} for v in self.versions],
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        self.refresh_status(f"Saved {os.path.basename(path)}")

    def open_project(self):
        path = filedialog.askopenfilename(title="Open project",
                                          filetypes=[("PC2 theme project", "*.pc2theme"), ("All files", "*.*")])
        if not path:
            return
        import base64
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            versions = [{**v, "image": base64.b64decode(v["image"])} for v in data.get("versions", [])]
        except (OSError, ValueError, KeyError) as e:
            messagebox.showerror(APP_NAME, f"Could not open project: {e}")
            return
        self.versions = versions
        self.pieces = data.get("pieces", [])
        self.approved = data.get("approved")
        self.desc.delete("1.0", "end")
        self.desc.insert("1.0", data.get("description", ""))
        self.version_list.delete(0, "end")
        for i, v in enumerate(versions):
            self.version_list.insert("end", f"v{i + 1}  {v.get('label', '')}")
        self._show_guide(data.get("guide", "")) if data.get("guide") else None
        self.guide = data.get("guide", "")
        self.current = None
        if versions:
            self._select(self.approved if self.approved is not None else len(versions) - 1)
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
