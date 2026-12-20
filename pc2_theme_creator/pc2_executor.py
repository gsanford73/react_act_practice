"""Execute a request in Planet Coaster 2 with Claude computer use.

Claude looks at screenshots of the screen and asks for mouse/keyboard actions;
this module performs them on this PC with pyautogui and sends back the results,
until Claude says the change is done.

Safety: pyautogui's fail-safe is on - slam the mouse into the top-left corner of
the screen to stop immediately. Runs also stop after MAX_TURNS turns.
"""
import base64
import io
import time

import anthropic
from PIL import Image, ImageGrab

MODEL = "claude-opus-5-5"
TOOLSET = {"type": "computer_toolset_20260801"}
MAX_TURNS = 80
MAX_LONG_EDGE = 1280          # screenshots sent to Claude are scaled to fit this
SETTLE_SECONDS = 0.6          # let the game redraw before the next screenshot

SYSTEM_PROMPT = """You are operating the video game Planet Coaster 2 on the player's Windows PC, through
screenshots and mouse/keyboard actions. The game is open on the screen.

Do exactly what the player asks, in the game, using the game's own interface - nothing more.
- Start by taking a screenshot to see where things are.
- If a reference screenshot of the area is attached, make the change in that area only.
- Before deleting or moving anything, make sure it is what the player asked for. If you can't
  tell which pieces they mean, stop and ask instead of guessing.
- Don't open other programs, don't change game settings, and don't save, load or quit unless
  the player asked for it.
- When you're finished, take a final screenshot to check the result, then reply with one or two
  short sentences saying what you changed (or what stopped you)."""

# toolset key names -> pyautogui key names
KEY_NAMES = {
    "return": "enter", "enter": "enter", "escape": "esc", "esc": "esc", "tab": "tab",
    "backspace": "backspace", "back_space": "backspace", "delete": "delete", "space": "space",
    "ctrl": "ctrl", "control": "ctrl", "alt": "alt", "shift": "shift", "super": "win",
    "win": "win", "cmd": "win", "meta": "win", "page_up": "pageup", "pageup": "pageup",
    "prior": "pageup", "page_down": "pagedown", "pagedown": "pagedown", "next": "pagedown",
    "home": "home", "end": "end", "insert": "insert", "up": "up", "down": "down",
    "left": "left", "right": "right", "minus": "-", "plus": "+", "equal": "=",
}


class Stopped(Exception):
    pass


def _keys(combo):
    keys = []
    for part in str(combo).replace(" ", "").split("+"):
        if not part:
            continue
        low = part.lower()
        if low in KEY_NAMES:
            keys.append(KEY_NAMES[low])
        elif low.startswith("f") and low[1:].isdigit():
            keys.append(low)
        else:
            keys.append(low if len(part) > 1 else part.lower())
    return keys


def _png_b64(img):
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return base64.b64encode(buf.getvalue()).decode()


def _fit(img, long_edge=MAX_LONG_EDGE):
    scale = min(1.0, long_edge / max(img.size))
    if scale < 1.0:
        img = img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))),
                         Image.LANCZOS)
    return img


class PC2Executor:
    """Runs one request. Call run() from a background thread; stop() from any thread."""

    def __init__(self, api_key=None, model=MODEL, log=print):
        self.client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
        self.model = model
        self.log = log
        self._stop = False
        import pyautogui  # imported here so the GUI starts even if it's missing
        self.gui = pyautogui
        pyautogui.FAILSAFE = True   # mouse in the top-left corner -> FailSafeException
        pyautogui.PAUSE = 0.05
        self.scale = 1.0            # Claude's screenshot pixels -> real mouse pixels

    def stop(self):
        self._stop = True

    # -- screen ---------------------------------------------------------------
    def _screenshot(self):
        shot = ImageGrab.grab()
        sent = _fit(shot.convert("RGB"))
        mouse_w, _ = self.gui.size()
        self.scale = mouse_w / sent.width   # handles both resizing and Windows display scaling
        return sent

    def _pt(self, coordinate):
        x, y = coordinate
        return round(x * self.scale), round(y * self.scale)

    # -- actions --------------------------------------------------------------
    def _with_modifiers(self, text, fn):
        mods = _keys(text) if text else []
        for k in mods:
            self.gui.keyDown(k)
        try:
            fn()
        finally:
            for k in reversed(mods):
                self.gui.keyUp(k)

    def _do(self, name, inp):
        """Run one member action. Returns a list of tool_result content blocks."""
        g = self.gui
        ok = [{"type": "text", "text": "OK"}]
        if name == "screenshot":
            img = self._screenshot()
            return [{"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                 "data": _png_b64(img)}}]
        if name == "zoom":
            x0, y0, x1, y1 = inp["region"]
            shot = ImageGrab.grab()
            f = shot.width / (g.size()[0] / self.scale)  # screenshot-space -> captured pixels
            crop = shot.crop((round(x0 * f), round(y0 * f), round(x1 * f), round(y1 * f)))
            return [{"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                 "data": _png_b64(_fit(crop.convert("RGB")))}}]
        clicks = {"left_click": ("left", 1), "right_click": ("right", 1), "middle_click": ("middle", 1),
                  "double_click": ("left", 2), "triple_click": ("left", 3)}
        if name in clicks:
            button, n = clicks[name]
            pos = self._pt(inp["coordinate"]) if inp.get("coordinate") else None

            def click():
                if pos:
                    g.moveTo(*pos, duration=0.15)
                g.click(button=button, clicks=n, interval=0.08)
            self._with_modifiers(inp.get("text"), click)
            return ok
        if name == "left_click_drag":
            start, end = self._pt(inp["start_coordinate"]), self._pt(inp["coordinate"])

            def drag():
                g.moveTo(*start, duration=0.15)
                g.mouseDown(button="left")
                g.moveTo(*end, duration=0.4)
                g.mouseUp(button="left")
            self._with_modifiers(inp.get("text"), drag)
            return ok
        if name == "mouse_move":
            g.moveTo(*self._pt(inp["coordinate"]), duration=0.15)
            return ok
        if name == "left_mouse_down":
            g.mouseDown(button="left")
            return ok
        if name == "left_mouse_up":
            g.mouseUp(button="left")
            return ok
        if name == "cursor_position":
            x, y = g.position()
            return [{"type": "text", "text": f"X={round(x / self.scale)}, Y={round(y / self.scale)}"}]
        if name == "scroll":
            if inp.get("coordinate"):
                g.moveTo(*self._pt(inp["coordinate"]), duration=0.15)
            amount = int(inp.get("scroll_amount", 3))
            direction = inp.get("scroll_direction", "down")

            def scroll():
                if direction in ("up", "down"):
                    g.scroll(amount if direction == "up" else -amount)
                else:
                    g.hscroll(amount if direction == "right" else -amount)
            self._with_modifiers(inp.get("text"), scroll)
            return ok
        if name == "type":
            g.write(inp["text"], interval=0.02)
            return ok
        if name == "key":
            keys = _keys(inp["text"])
            for _ in range(max(1, min(100, int(inp.get("repeat", 1))))):
                g.hotkey(*keys)
            return ok
        if name == "hold_key":
            keys = _keys(inp["text"])
            for k in keys:
                g.keyDown(k)
            try:
                self._sleep(min(300, float(inp.get("duration", 1))))
            finally:
                for k in reversed(keys):
                    g.keyUp(k)
            return ok
        if name == "wait":
            self._sleep(min(300, float(inp.get("duration", 1))))
            return ok
        raise ValueError(f"Unknown action: {name}")

    def _sleep(self, seconds):
        end = time.time() + seconds
        while time.time() < end:
            if self._stop:
                raise Stopped()
            time.sleep(0.1)

    def _results(self, response):
        """Run every tool_use block in order; stop at the first failure (batch rules)."""
        results, failed = [], False
        for block in response.content:
            if block.type != "tool_use":
                continue
            base = {"type": "tool_result", "tool_use_id": block.id,
                    "toolset_name": getattr(block, "toolset_name", None) or "computer"}
            if failed:
                results.append({**base, "is_error": True,
                                "content": "Not executed: an earlier computer action in this turn failed."})
                continue
            if self._stop:
                raise Stopped()
            self.log(f"→ {block.name} {block.input or ''}")
            try:
                content = self._do(block.name, block.input or {})
                if block.name not in ("screenshot", "zoom", "cursor_position", "wait"):
                    time.sleep(SETTLE_SECONDS)
                results.append({**base, "content": content})
            except self.gui.FailSafeException:
                raise Stopped()
            except Stopped:
                raise
            except Exception as e:  # report the failure to Claude, skip the rest of the batch
                failed = True
                results.append({**base, "is_error": True, "content": f"Error: {e}"})
        return results

    # -- main loop ------------------------------------------------------------
    def run(self, request, area_image=None, area_mime="image/png"):
        """Returns Claude's final message (or why it stopped)."""
        content = []
        if area_image:
            ref = _fit(Image.open(io.BytesIO(area_image)).convert("RGB"))
            content.append({"type": "text", "text": "Reference screenshot of the area I mean:"})
            content.append({"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                                        "data": _png_b64(ref)}})
        content.append({"type": "text", "text": request})
        messages = [{"role": "user", "content": content}]
        final = ""
        try:
            for turn in range(MAX_TURNS):
                if self._stop:
                    raise Stopped()
                response = self.client.beta.messages.create(
                    model=self.model,
                    max_tokens=16000,
                    system=SYSTEM_PROMPT,
                    tools=[TOOLSET],
                    output_config={"effort": "high"},
                    betas=["server-side-fallback-2026-07-01"],
                    fallbacks="default",
                    messages=messages,
                )
                messages.append({"role": "assistant", "content": response.content})
                text = " ".join(b.text for b in response.content if b.type == "text").strip()
                if text:
                    self.log(f"Claude: {text}")
                    final = text
                if response.stop_reason == "refusal":
                    return "Claude declined this request."
                if response.stop_reason != "tool_use":
                    return final or "Done."
                results = self._results(response)
                if not results:
                    return final or "Done."
                messages.append({"role": "user", "content": results})
            return f"Stopped after {MAX_TURNS} turns without finishing. Last note: {final or 'none'}"
        except Stopped:
            return "Stopped by you."
        except anthropic.AuthenticationError:
            return "Your Anthropic API key was rejected. Check it in Settings."
        except anthropic.PermissionDeniedError:
            return "Your Anthropic API key isn't allowed to use this model or computer use."
        except anthropic.BadRequestError as e:
            return f"Claude rejected the request: {e.message}"
        except anthropic.RateLimitError:
            return "Anthropic rate limit hit. Try again in a minute."
        except anthropic.APIConnectionError:
            return "Couldn't reach Anthropic. Check your internet connection."
        except anthropic.APIStatusError as e:
            return f"Anthropic API error ({e.status_code}): {e.message}"
        except Exception as e:
            if "authentication method" in str(e):
                return "No Anthropic API key found. Paste one in Settings > Anthropic API key, tick Remember, Save."
            raise
