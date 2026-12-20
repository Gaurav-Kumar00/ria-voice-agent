"""Settles what the docs leave open. Uses one session per Live model. Run: python -m lab.probe

1. Which models this key can reach.   2. Does usage report cached tokens, and is it per turn or cumulative?
3. Is streamed silence billed?        4. Does every model speak Hinglish with our real prompt and tools?
"""
import asyncio
import json
import os
import pathlib
import sys
import time
import urllib.request
import wave

from agent import cost
from agent.gemini_ws import GeminiLive, LiveError, audio_chunks
from agent.tools import DECLARATIONS
from agent.versions import ROOT, load, system_prompt

API = "https://generativelanguage.googleapis.com/v1beta/"
OUT = ROOT / "lab/runs/probe"


def get(path):
    req = urllib.request.Request(API + path, headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"]})
    return json.load(urllib.request.urlopen(req, timeout=30))


async def probe(model):
    lead = json.loads((ROOT / "data/lead.json").read_text())["lead"]
    setup = {"model": model, "generationConfig": {"responseModalities": ["AUDIO"]},
             "systemInstruction": {"parts": [{"text": system_prompt(load("baseline"), lead)}]},
             "tools": [{"functionDeclarations": DECLARATIONS}], "inputAudioTranscription": {}, "outputAudioTranscription": {}}
    r = {"model": model, "turns": []}
    try:
        g = await GeminiLive.connect(setup)
    except LiveError as e:
        return {**r, "error": str(e)}
    pcm, usage = b"", []
    stream = g.messages()

    async def turn(text):
        nonlocal pcm
        t0, first, said, seen = time.monotonic(), None, "", []
        await g.text(text)
        async for m in stream:
            if "usageMetadata" in m:
                usage.append(m["usageMetadata"])
                seen.append(m["usageMetadata"])
            sc = m.get("serverContent") or {}
            for a in audio_chunks(sc):
                first = first or time.monotonic() - t0
                pcm += a
            said += (sc.get("outputTranscription") or {}).get("text", "")
            if "toolCall" in m:
                said += f" <{[f['name'] for f in m['toolCall']['functionCalls']]}> "
                await g.tool_response([{"id": f["id"], "name": f["name"], "response": {"ok": True}} for f in m["toolCall"]["functionCalls"]])
            if sc.get("turnComplete"):
                break
        r["turns"].append({"first_audio_s": first and round(first, 2), "said": said, "usage": seen})

    try:
        await asyncio.wait_for(turn("[The customer picked up the phone. Greet them.]"), 40)
        await asyncio.wait_for(turn("Haan boliye, Rohan bol raha hoon. Kitna price hai?"), 40)
        for _ in range(250):                                # 10 s of real-time silence
            await g.audio(b"\0" * 1280)
            await asyncio.sleep(0.04)
        await asyncio.wait_for(turn("Budget 5 lakh hai, kya milega?"), 40)
    except Exception as e:
        r["error"] = f"{type(e).__name__}: {str(e)[:200]}"
    await g.close()
    r["cost_usd"] = cost.call_cost([{"model": model, "usageMetadata": u} for u in usage])
    with wave.open(str(OUT / f"{model}.wav"), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(24000)
        w.writeframes(pcm)
    return r


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    names = [m["name"].removeprefix("models/") for m in get("models?pageSize=1000")["models"]]
    print("reachable:", [n for n in names if any(k in n for k in ("live", "decision", "hydrogen", "3.8-flash", "flash-lite"))])
    models = sys.argv[1:] or ["gemini-live-1", "gemini-4-live", "gemini-3.8-live"]
    for r in await asyncio.gather(*(probe(m) for m in models)):
        (OUT / f"{r['model']}.json").write_text(json.dumps(r, ensure_ascii=False, indent=1))
        print(json.dumps(r, ensure_ascii=False, indent=1))


asyncio.run(main())
