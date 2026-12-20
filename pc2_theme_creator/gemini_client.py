"""Minimal Google Gemini REST client (standard library only).

Gemini is only used to create images. Model IDs are not hardcoded: call
list_models() to get the image models your key can actually use.
"""
import base64
import json
import urllib.error
import urllib.request

API_ROOT = "https://generativelanguage.googleapis.com/v1beta"
TIMEOUT = 180


class GeminiError(Exception):
    pass


def _request(api_key, method, path, body=None):
    if not api_key:
        raise GeminiError("No Gemini API key set. Open Settings and paste your key.")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{API_ROOT}/{path}",
        data=data,
        method=method,
        headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode())["error"]["message"]
        except Exception:
            msg = e.reason
        raise GeminiError(f"Gemini API error {e.code}: {msg}") from None
    except urllib.error.URLError as e:
        raise GeminiError(f"Could not reach Gemini: {e.reason}") from None


def list_models(api_key):
    """Return the image-capable model IDs (those that support generateContent)."""
    names, token = [], None
    while True:
        path = "models?pageSize=1000" + (f"&pageToken={token}" if token else "")
        data = _request(api_key, "GET", path)
        for m in data.get("models", []):
            methods = m.get("supportedGenerationMethods", [])
            if "generateContent" in methods:
                names.append(m["name"].split("/", 1)[-1])
        token = data.get("nextPageToken")
        if not token:
            break
    return sorted(n for n in names if "image" in n)


def _parts(response):
    feedback = response.get("promptFeedback", {})
    if feedback.get("blockReason"):
        raise GeminiError(f"Gemini blocked the request: {feedback['blockReason']}")
    cands = response.get("candidates") or []
    if not cands:
        raise GeminiError("Gemini returned no result.")
    parts = (cands[0].get("content") or {}).get("parts") or []
    if not parts:
        reason = cands[0].get("finishReason", "unknown")
        raise GeminiError(f"Gemini returned an empty result (finish reason: {reason}).")
    return parts


def _image_part(image_bytes, mime):
    return {"inlineData": {"mimeType": mime, "data": base64.b64encode(image_bytes).decode()}}


def generate_image(api_key, model, prompt, images=()):
    """Text (+ optional reference images as (bytes, mime) pairs) -> (image_bytes, mime_type, text_notes)."""
    parts = [{"text": prompt}]
    for data, mime in images:
        parts.append(_image_part(data, mime))
    body = {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]},
    }
    resp = _request(api_key, "POST", f"models/{model}:generateContent", body)
    notes, image, mime = [], None, None
    for p in _parts(resp):
        inline = p.get("inlineData") or p.get("inline_data")
        if inline and image is None:
            image = base64.b64decode(inline["data"])
            mime = inline.get("mimeType") or inline.get("mime_type") or "image/png"
        elif "text" in p:
            notes.append(p["text"])
    if image is None:
        raise GeminiError("Gemini answered without an image: " + (" ".join(notes)[:300] or "no details"))
    return image, mime, "\n".join(notes)
