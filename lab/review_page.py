"""A local page for a person to listen to calls and score them. python -m lab.review_page calls/<id> [...]

The page hides the judge's score until you have saved your own, so it can't influence you.
Your scores go to lab/human_scores.json, where they are compared with the judge's.
"""
import html
import json
import pathlib
import sys
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from agent.versions import ROOT
from lab.judge import RUBRIC

SCORES = ROOT / "lab/human_scores.json"
CSS = """body{font:16px/1.5 system-ui;max-width:860px;margin:2rem auto;padding:0 1rem;color:#1c2430;background:#fafaf8}
section{background:#fff;border:1px solid #dcdcd4;border-radius:10px;padding:1.2rem;margin:1.5rem 0}audio{width:100%;margin:.6rem 0}
.t{max-height:260px;overflow:auto;font-size:14px;border-top:1px solid #eee;padding-top:.5rem}.agent{color:#0b5c57}.t p{margin:.3rem 0;cursor:pointer}
label{display:grid;grid-template-columns:1fr 250px;gap:.6rem;margin:.35rem 0;align-items:center}textarea{width:100%;height:5rem;font:inherit}
button{font:inherit;padding:.5rem 1.2rem;background:#0b5c57;color:#fff;border:0;border-radius:6px;margin-top:.6rem}.r{margin-top:.6rem;font-weight:600}"""
JS = """document.querySelectorAll('.t p').forEach(p=>p.onclick=()=>{const a=p.closest('section').querySelector('audio');a.currentTime=p.dataset.s;a.play()});
document.querySelectorAll('form').forEach(f=>f.onsubmit=async e=>{e.preventDefault();const r=await fetch('/save',{method:'POST',body:JSON.stringify(Object.fromEntries(new FormData(f)))});
f.querySelector('.r').textContent=await r.text()})"""


def page(folders):
    out = []
    for i, f in enumerate(folders):
        d = json.loads((f / "call.json").read_text())
        lines = "".join(f"<p class={t['role']} data-s={t['start_ms'] / 1000}>{t['start_ms'] // 60000}:{t['start_ms'] // 1000 % 60:02d} <b>{'Ria' if t['role'] == 'agent' else 'Customer'}</b> "
                        f"{html.escape(t['text'])}</p>" for t in d["transcript"])
        rows = "".join(f"<label>{html.escape(q.replace('Ria, the saleswoman,', 'Ria'))}<select name={k} required><option value=''>choose</option>"
                       + "".join(f"<option value={n}>{n}: {html.escape(lv[:70])}</option>" for n, lv in enumerate(levels)) + "</select></label>" for k, (_, q, levels) in RUBRIC.items())
        out.append(f"<section><h2>Call {i + 1} <small>({d['duration_s'] / 60:.1f} min)</small></h2><audio controls preload=metadata src=/audio/{i}></audio><div class=t>{lines}</div>"
                   f"<form><input type=hidden name=call value={f.name}>{rows}<p>What did you hear? What felt right or wrong? (your own words, any language)</p><textarea name=notes required></textarea>"
                   f"<button>Save</button><div class=r></div></form></section>")
    return f"<!doctype html><meta charset=utf-8><title>Listen to Ria</title><style>{CSS}</style><h1>Listen to Ria</h1><p>Left ear is the customer, right ear is Ria. Click a line to jump there.</p>{''.join(out)}<script>{JS}</script>"


def main(paths, port=8799):
    folders = [pathlib.Path(p).resolve() for p in paths]

    class H(BaseHTTPRequestHandler):
        def reply(self, body, kind="text/html; charset=utf-8", code=200, extra=()):
            self.send_response(code)
            for k, v in [("Content-Type", kind), ("Content-Length", str(len(body))), *extra]:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/":
                return self.reply(page(folders).encode())
            name = self.path.removeprefix("/audio/")
            if not name.isdigit() or int(name) >= len(folders):
                return self.reply(b"", code=404)
            data = (folders[int(name)] / "audio.wav").read_bytes()
            rng = self.headers.get("Range", "")                 # Safari needs ranges to play and seek
            if rng.startswith("bytes="):
                a, _, b = rng[6:].partition("-")
                a, b = int(a or 0), min(int(b or len(data) - 1), len(data) - 1)
                return self.reply(data[a:b + 1], "audio/wav", 206, [("Content-Range", f"bytes {a}-{b}/{len(data)}"), ("Accept-Ranges", "bytes")])
            self.reply(data, "audio/wav", extra=[("Accept-Ranges", "bytes")])

        def do_POST(self):
            form = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 20000)))
            f = next(f for f in folders if f.name == form["call"])
            levels = {k: int(form[k]) for k in RUBRIC}
            mine = round(sum(RUBRIC[k][0] * v / 3 for k, v in levels.items()), 1)
            judge = json.loads((f / "judge.json").read_text()) if (f / "judge.json").exists() else {}
            rows = json.loads(SCORES.read_text()) if SCORES.exists() else []
            rows = [r for r in rows if r["call"] != f.name] + [{"call": f.name, "human_score": mine, "levels": levels, "notes": form["notes"],
                                                                "judge_rubric_score": judge.get("rubric_score"), "judge_levels": judge.get("levels_0_to_3")}]
            SCORES.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n")
            self.reply(f"Saved. You: {mine}/100. Judge: {judge.get('rubric_score', 'not judged')}/100.".encode(), "text/plain; charset=utf-8")

        def log_message(self, *a):
            pass

    print(f"Open http://localhost:{port}  (Ctrl+C when you have saved every call)")
    webbrowser.open(f"http://localhost:{port}")
    ThreadingHTTPServer(("localhost", port), H).serve_forever()


if __name__ == "__main__":
    main(sys.argv[1:])
