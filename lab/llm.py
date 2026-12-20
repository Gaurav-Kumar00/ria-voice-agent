"""HTTP calls to Gemini's text and decision models, built for free-tier limits."""
import json
import os
import random
import time
import urllib.error
import urllib.request

API = "https://generativelanguage.googleapis.com/v1beta/"
# Tried in order. Each has its own free quota, so a refused or overloaded model costs seconds, not minutes.
WRITERS = os.environ.get("WRITER_MODELS", "gemini-helium,gemini-3.8-flash,gemini-3.7-flash,gemini-3-flash-preview").split(",")
LISTENERS = os.environ.get("CRITIC_MODELS", "gemini-3-flash-preview,gemini-3.8-flash,gemini-3.7-flash,gemini-3.1-flash-lite").split(",")


class ApiError(RuntimeError):
    pass


def request(path, body, timeout=120):
    req = urllib.request.Request(API + path, json.dumps(body).encode(), {"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
    try:
        return json.load(urllib.request.urlopen(req, timeout=timeout))
    except urllib.error.HTTPError as e:
        raise ApiError(f"{path}: HTTP {e.code} {e.read().decode(errors='replace')[:200]}") from None
    except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
        raise ApiError(f"{path}: {e}") from None


def decisions(body, tries=6):
    for k in range(tries):
        try:
            return request("decisions", {"model": "gemini-decision-2", **body})["answers"]
        except ApiError as e:
            if k == tries - 1 or "HTTP 4" in str(e) and "HTTP 429" not in str(e):
                raise
        time.sleep(min(30, 3 * 2 ** k) + random.random() * 2)


def write_json(contents, models, laps=3, check=lambda x: x, timeout=120):
    """Asks for JSON, moving to the next model on any failure. `check` may raise ValueError to send it back once more."""
    err = None
    for lap in range(laps):
        for m in models:
            try:
                r = request(f"models/{m}:generateContent", {"contents": contents, "generationConfig": {"responseMimeType": "application/json"}}, timeout)
                return m, check(json.loads(r["candidates"][0]["content"]["parts"][-1]["text"]))
            except ApiError as e:
                err = str(e)
            except (ValueError, KeyError, TypeError, IndexError) as e:
                err = f"{type(e).__name__}: {e}"
                contents = contents[:1] + [{"role": "user", "parts": [{"text": f"The last reply was rejected: {err}. Send a corrected full JSON reply."}]}]
            print(f"  {m}: {err[:160]}", flush=True)
        if lap < laps - 1:
            time.sleep(20)
    raise ApiError(f"no model gave a usable answer: {err}")
