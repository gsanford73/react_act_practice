"""Drive the Gemini website with Playwright (no API key).

What it does, on your laptop, in a real browser window:
  1. opens gemini.google.com (you log in once; the login is remembered in a profile folder)
  2. pastes the image that is on your clipboard (Win+Shift+S, or the app's screenshot)
  3. types your prompt and sends it
  4. waits for the picture Gemini makes, saves it, and saves a screenshot of the page

Usage:
  py gemini_web.py --prompt "Remove the lights from this park area"
  py gemini_web.py --prompt-file prompt.txt
  py gemini_web.py --prompt "..." --no-image          (text only)

Setup (once):  py -m pip install playwright pillow
Uses your installed Google Chrome. If you don't have it:  py -m playwright install chromium
Output goes to  Documents/PC2 AI Theme Creator/gemini_web/<date time>/
"""
import argparse
import base64
import os
import sys
import time

from playwright.sync_api import TimeoutError as PWTimeout, sync_playwright

PROFILE = os.path.join(os.path.expanduser("~"), ".pc2_gemini_profile")
OUT_ROOT = os.path.join(os.path.expanduser("~"), "Documents", "PC2 AI Theme Creator", "gemini_web")

# Gemini's page changes often, so each thing we look for has several candidate selectors.
INPUT_SELECTORS = [
    "rich-textarea div[contenteditable='true']",
    "div.ql-editor[contenteditable='true']",
    "div[role='textbox'][contenteditable='true']",
    "[contenteditable='true']",
]
SEND_SELECTORS = [
    "button[aria-label*='Send' i]",
    "button.send-button",
    "button[mattooltip*='Send' i]",
]


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def first_visible(page, selectors, timeout_ms):
    """Return a locator for the first selector that becomes visible, or None."""
    deadline = time.time() + timeout_ms / 1000
    while time.time() < deadline:
        for sel in selectors:
            loc = page.locator(sel).last
            try:
                if loc.count() and loc.is_visible():
                    return loc
            except Exception:
                pass
        page.wait_for_timeout(300)
    return None


def clipboard_image():
    try:
        from PIL import ImageGrab
        img = ImageGrab.grabclipboard()
    except Exception:
        return None
    return img if hasattr(img, "save") else None  # a list of file names is not an image


def count_images(page):
    return page.evaluate(
        "() => [...document.images].filter(i => i.naturalWidth > 200 && i.naturalHeight > 200).length")


def attach_image(page, box, img, out_dir):
    """Paste the clipboard image into the prompt box; fall back to the upload button."""
    before = count_images(page)
    box.click()
    page.keyboard.press("Control+V")
    for _ in range(20):  # up to ~6s for the thumbnail to appear
        page.wait_for_timeout(300)
        if count_images(page) > before:
            log("Image pasted from the clipboard.")
            return True
    log("Ctrl+V did not attach the image; trying the upload button instead.")
    path = os.path.join(out_dir, "input.png")
    img.save(path)
    for opener in ("button[aria-label*='upload' i]", "button[aria-label*='Add' i]",
                   "button[aria-label*='attach' i]"):
        btn = page.locator(opener).first
        try:
            if not btn.count():
                continue
            with page.expect_file_chooser(timeout=4000) as fc:
                btn.click()
                for item in ("text=Upload files", "text=Upload file", "text=Upload"):
                    m = page.locator(item).first
                    if m.count() and m.is_visible():
                        m.click()
                        break
            fc.value.set_files(path)
            page.wait_for_timeout(2500)
            if count_images(page) > before:
                log("Image uploaded with the file chooser.")
                return True
        except PWTimeout:
            continue
        except Exception as e:
            log(f"  upload attempt failed: {e}")
    return False


def wait_for_result(page, baseline, timeout_s):
    """Wait until a new big image shows up and stops changing; return its index or None."""
    deadline = time.time() + timeout_s
    last, stable = -1, 0
    while time.time() < deadline:
        n = count_images(page)
        if n > baseline:
            stable = stable + 1 if n == last else 0
            last = n
            if stable >= 4:  # same count for ~4 seconds
                return n
        else:
            last, stable = n, 0
        page.wait_for_timeout(1000)
    return None


def save_result_image(page, baseline, path):
    """Save the newest big image on the page. Returns True on success."""
    data = page.evaluate(
        """async (baseline) => {
            const imgs = [...document.images].filter(i => i.naturalWidth > 200 && i.naturalHeight > 200);
            const img = imgs[imgs.length - 1];
            if (!img) return null;
            try {
                const blob = await (await fetch(img.src)).blob();
                return await new Promise(res => { const r = new FileReader();
                    r.onload = () => res(r.result); r.readAsDataURL(blob); });
            } catch (e) { return null; }
        }""", baseline)
    if not data or "," not in data:
        return False
    with open(path, "wb") as f:
        f.write(base64.b64decode(data.split(",", 1)[1]))
    return True


def main():
    ap = argparse.ArgumentParser(description="Send an image + prompt to the Gemini website.")
    ap.add_argument("--prompt", help="the instructions to send")
    ap.add_argument("--prompt-file", help="read the instructions from a text file")
    ap.add_argument("--no-image", action="store_true", help="don't paste the clipboard image")
    ap.add_argument("--url", default="https://gemini.google.com/app")
    ap.add_argument("--timeout", type=int, default=180, help="seconds to wait for the picture")
    ap.add_argument("--chrome-path", help="path to a browser program, if Chrome isn't installed normally")
    ap.add_argument("--headless", action="store_true", help="testing only; Google login needs a visible window")
    args = ap.parse_args()

    prompt = args.prompt
    if args.prompt_file:
        with open(args.prompt_file, encoding="utf-8") as f:
            prompt = f.read()
    if not prompt or not prompt.strip():
        sys.exit("Give me the instructions: --prompt \"...\" or --prompt-file file.txt")
    prompt = prompt.strip()

    out_dir = os.path.join(OUT_ROOT, time.strftime("%Y-%m-%d %H-%M-%S"))
    os.makedirs(out_dir, exist_ok=True)

    img = None
    if not args.no_image:
        img = clipboard_image()
        if img is None:
            sys.exit("There is no image on the clipboard. Take a screenshot first (Win+Shift+S), "
                     "then run this again. Or use --no-image.")
        log(f"Clipboard image found ({img.width}x{img.height}).")

    with sync_playwright() as p:
        opts = dict(user_data_dir=PROFILE, headless=args.headless, viewport=None,
                    args=["--start-maximized", "--disable-blink-features=AutomationControlled"],
                    ignore_default_args=["--enable-automation"])
        if args.chrome_path:
            opts["executable_path"] = args.chrome_path
        try:
            ctx = p.chromium.launch_persistent_context(**({} if args.chrome_path else {"channel": "chrome"}), **opts)
        except Exception:
            log("Google Chrome not found, using Playwright's Chromium.")
            ctx = p.chromium.launch_persistent_context(**opts)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        try:
            ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=args.url)
        except Exception:
            pass
        page.goto(args.url)
        log("Opened Gemini. If it asks you to sign in, do that in the window - I'll wait up to 5 minutes.")

        box = first_visible(page, INPUT_SELECTORS, 300_000)
        if box is None:
            page.screenshot(path=os.path.join(out_dir, "failed_no_prompt_box.png"))
            ctx.close()
            sys.exit(f"Couldn't find the prompt box. Screenshot saved in {out_dir}")
        log("Prompt box found.")

        if img is not None:
            if not attach_image(page, box, img, out_dir):
                page.screenshot(path=os.path.join(out_dir, "failed_attach.png"))
                log("Could not attach the image automatically. Attach it yourself in the window; "
                    "I'll wait 60 seconds, then send.")
                page.wait_for_timeout(60_000)

        baseline = count_images(page)  # count after the pasted thumbnail so only new pictures count
        box = first_visible(page, INPUT_SELECTORS, 10_000) or box
        box.click()
        page.keyboard.insert_text(prompt)
        page.wait_for_timeout(500)
        send = first_visible(page, SEND_SELECTORS, 3000)
        if send:
            send.click()
        else:
            page.keyboard.press("Enter")
        log("Prompt sent. Waiting for Gemini's picture...")

        done = wait_for_result(page, baseline, args.timeout)
        page.screenshot(path=os.path.join(out_dir, "page.png"), full_page=False)
        if done is None:
            log("No new picture appeared (Gemini may have answered with text or asked a question). "
                f"Page screenshot saved in {out_dir}")
        else:
            out = os.path.join(out_dir, "result.png")
            if save_result_image(page, baseline, out):
                log(f"Saved the picture: {out}")
            else:
                log("A picture appeared but I couldn't download it automatically - see page.png.")
        try:
            reply = page.locator("message-content, .model-response-text, .markdown").last.inner_text(timeout=2000)
            with open(os.path.join(out_dir, "reply.txt"), "w", encoding="utf-8") as f:
                f.write(reply)
            log("Gemini's text reply saved to reply.txt")
        except Exception:
            pass
        log(f"Done. Everything is in: {out_dir}")
        if not args.headless:
            input("Press Enter here to close the browser...")
        ctx.close()


if __name__ == "__main__":
    main()
