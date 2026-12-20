"""Simulated customers. Each one is a Gemini Live model with a persona, on a real audio line to Ria.

They use only the public interface (INTERFACE.md), so anything that breaks for the graders' callers
should break here first. The caller runs on a different model from Ria, so it doesn't use her quota.
"""
import asyncio
import json
import os
import time

import numpy as np
import websockets

from agent.audio import Resampler
from agent.gemini_ws import GeminiLive, LiveError, audio_chunks
from agent.versions import ROOT

TICK = 0.04
BYTES = int(16000 * TICK) * 2
CALLER_MODELS = os.environ.get("CALLER_MODELS", "gemini-3.8-live,gemini-3.1-flash-live-preview").split(",")
SCENARIOS = ROOT / "lab/scenarios"

RULES = """You are role-playing a CUSTOMER in India who has just answered a phone call. The other voice is Ria, who sells holidays. You are never the agent.
Speak the way this person would on the phone in Mumbai: natural Hinglish, short turns, usually one sentence, sometimes just "haan" or "hmm".
Only ever speak Hinglish, whatever you hear. If her voice is garbled or makes no sense, say 'awaaz saaf nahi aa rahi'; after the third time, hang up.
Never volunteer the facts marked PRIVATE. Reveal one only when Ria asks something that would naturally bring it out.
React honestly to how the call feels. If she is pushy, vague, robotic or ignores what you said, get cooler and shorter. If she is warm, helpful and clear, open up.
Don't help her do her job: don't summarise, don't suggest what she should ask, don't thank her repeatedly.
If she says she is sending something, wait until she says it is sent before you end the call.
When the conversation is finished, or you would really hang up, say a short bye and call hang_up. Never mention that this is a role-play."""


def load_scenarios(which="dev"):
    """which: dev (tuning), holdout, real (taken from what real people did), all, or comma-separated ids."""
    all_ = {p.stem: {"id": p.stem, **json.loads(p.read_text())} for p in sorted(SCENARIOS.glob("*.json"))}
    if which == "all":
        return list(all_.values())
    if which in {s["set"] for s in all_.values()}:
        return [s for s in all_.values() if s["set"] == which]
    return [all_[i] for i in which.split(",")]


def make_lead(sc):
    lead = json.loads((ROOT / "data/lead.json").read_text())["lead"]
    return {**lead, **sc.get("lead", {})}


def background(seconds=400):
    """A noisy room: a steady hum, and a voice-like bark of 0.15 to 0.35 s every few seconds. The same every time."""
    rng = np.random.default_rng(7)
    x = rng.normal(0, 120, 16000 * seconds)
    at = 4.0
    while at < seconds - 1:
        n = int(16000 * rng.uniform(.15, .35))
        t = np.arange(n) / 16000
        hz = rng.uniform(140, 260)
        x[int(at * 16000):int(at * 16000) + n] += sum(np.sin(2 * np.pi * hz * k * t) / k for k in range(1, 9)) * 1800 * np.hanning(n)
        at += rng.uniform(2, 5)
    return np.clip(x, -32768, 32767).astype("<i2")


async def run_call(sc, call_id, url="ws://localhost:8765/call"):
    """Plays one call. Returns what the caller's side saw; Ria's side is in calls/<call_id>/."""
    setup = {"generationConfig": {"responseModalities": ["AUDIO"], "temperature": 1.0,
                                  "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": sc.get("voice", "Puck")}}, "languageCode": "en-IN"}},
             "systemInstruction": {"parts": [{"text": f"{RULES}\n\n# Who you are\n{sc['persona']}"}]},
             "tools": [{"functionDeclarations": [{"name": "hang_up", "description": "Put the phone down. Call it together with your last words."}]}],
             "outputAudioTranscription": {}}
    errors, brain = [], None
    for model in CALLER_MODELS:
        try:
            brain = await GeminiLive.connect({"model": model, **setup})
            break
        except LiveError as e:
            errors.append(str(e))
    if brain is None:
        return {"call_id": call_id, "scenario": sc["id"], "error": "; ".join(errors)}
    out = {"call_id": call_id, "scenario": sc["id"], "caller_model": brain.model, "actions": [], "outcome": None, "caller_said": [], "error": None}
    mouth, ear, down = bytearray(), bytearray(), Resampler()
    bye, over = asyncio.Event(), asyncio.Event()
    room = background() if sc.get("noise") else None

    async with websockets.connect(url, max_size=1 << 24) as line:
        await line.send(json.dumps({"type": "start", "call_id": call_id, "lead": make_lead(sc)}))
        t0 = time.monotonic()

        async def from_ria():
            async for m in line:
                if isinstance(m, bytes):
                    ear.extend(m)
                    continue
                m = json.loads(m)
                if m["type"] == "clear":
                    ear.clear()
                elif m["type"] == "action":
                    out["actions"].append({"t": round(time.monotonic() - t0, 1), "name": m["name"], "args": m["args"]})
                elif m["type"] == "end":
                    out["outcome"] = m["outcome"]
            over.set()

        async def from_brain():
            said = ""
            async for m in brain.messages():
                c = m.get("serverContent") or {}
                if c.get("interrupted"):
                    mouth.clear()
                for a in audio_chunks(c):
                    mouth.extend(down(a))
                said += (c.get("outputTranscription") or {}).get("text", "")
                if c.get("turnComplete"):
                    mouth.extend(down.flush())
                    if said.strip():
                        out["caller_said"].append({"t": round(time.monotonic() - t0, 1), "text": said.strip()})
                    said = ""
                if "toolCall" in m:
                    bye.set()
                    await brain.tool_response([{"id": f["id"], "name": f["name"], "response": {"ok": True}} for f in m["toolCall"]["functionCalls"]])
            if not over.is_set() and not bye.is_set():
                out["error"] = "the caller model dropped"
                bye.set()

        tasks = [asyncio.create_task(from_ria()), asyncio.create_task(from_brain())]
        await brain.text("[Your phone rings and you pick up. Say hello and wait for the other person.]")
        n, warned, bye_at = 0, False, None
        while not over.is_set():
            await asyncio.sleep(max(0, t0 + n * TICK - time.monotonic()))
            n += 1
            frame = bytes(mouth[:BYTES]).ljust(BYTES, b"\0")
            del mouth[:BYTES]
            if room is not None:
                i = (n - 1) * BYTES // 2 % (len(room) - BYTES)
                mix = np.frombuffer(frame, "<i2").astype(np.int32) + room[i:i + BYTES // 2]
                frame = np.clip(mix, -32768, 32767).astype("<i2").tobytes()
            heard = bytes(ear[:BYTES]).ljust(BYTES, b"\0")
            del ear[:BYTES]
            try:
                await line.send(frame)
                await brain.audio(heard)
            except websockets.ConnectionClosed:
                if not over.is_set() and not bye.is_set():
                    bye.set()
            t = time.monotonic() - t0
            if t > sc.get("max_s", 270) and not warned:
                warned = True
                await brain.text("[You have to go now. Say so in one short line and hang up.]")
            if bye.is_set() and not mouth:
                bye_at = bye_at or t
                if t - bye_at > 2.5 and not ear or t - bye_at > 8:     # let Ria's goodbye land, then put the phone down
                    break
            if t > sc.get("max_s", 270) + 40:
                break
        if not over.is_set():
            try:
                await line.send(json.dumps({"type": "hangup"}))
                await asyncio.wait_for(over.wait(), 10)
            except (asyncio.TimeoutError, websockets.ConnectionClosed):
                pass
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
    await brain.close()
    return out
