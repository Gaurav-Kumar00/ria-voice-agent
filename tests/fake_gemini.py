"""A stand-in for the Gemini Live API. The lead's "Scenario" field picks the behaviour."""
import base64
import json
import re

import numpy as np
import websockets

USAGE = {"promptTokenCount": 1200, "cachedContentTokenCount": 1000, "responseTokenCount": 60, "totalTokenCount": 1260,
         "promptTokensDetails": [{"modality": "TEXT", "tokenCount": 1100}, {"modality": "AUDIO", "tokenCount": 100}],
         "cacheTokensDetails": [{"modality": "TEXT", "tokenCount": 1000}],
         "responseTokensDetails": [{"modality": "AUDIO", "tokenCount": 50}, {"modality": "TEXT", "tokenCount": 10}], "futureField": {"keep": "me"}}


def tone(seconds, hz=440):
    t = np.arange(int(24000 * seconds)) / 24000
    return (8000 * np.sin(2 * np.pi * hz * t)).astype("<i2").tobytes()


class FakeGemini:
    def __init__(self):
        self.setups, self.texts, self.tool_results, self.drops = [], {}, {}, {}

    async def say(self, ws, text, seconds, finish=True):
        pcm, cut = tone(seconds), len(text) // 2
        await ws.send(json.dumps({"serverContent": {"outputTranscription": {"text": text[:cut]}}}))
        for i in range(0, len(pcm), 9602):          # deliberately not aligned to 3 samples
            await ws.send(json.dumps({"serverContent": {"modelTurn": {"parts": [{"inlineData": {"mimeType": "audio/pcm;rate=24000", "data": base64.b64encode(pcm[i:i + 9602]).decode()}}]}}}))
        await ws.send(json.dumps({"serverContent": {"outputTranscription": {"text": text[cut:]}}}))
        if finish:
            await ws.send(json.dumps({"serverContent": {"generationComplete": True}}))
            await ws.send(json.dumps({"serverContent": {"turnComplete": True}, "usageMetadata": USAGE}))

    async def tool(self, ws, name, args):
        await ws.send(json.dumps({"toolCall": {"functionCalls": [{"id": "f1", "name": name, "args": args}]}}))

    async def handle(self, ws):
        setup = json.loads(await ws.recv())["setup"]
        prompt = setup["systemInstruction"]["parts"][0]["text"]
        sc = (re.search(r'"Scenario": "(\w+)"', prompt) or [None, "basic"])[1]
        self.setups.append((sc, setup))
        if sc == "refuse" and setup["model"] == "models/gemini-live-1":
            return await ws.close(1011, "RESOURCE_EXHAUSTED quota")
        await ws.send(json.dumps({"setupComplete": {}}))
        loud = quiet = turns = 0
        async for raw in ws:
            m = json.loads(raw)
            if "toolResponse" in m:
                r = m["toolResponse"]["functionResponses"][0]
                self.tool_results.setdefault(sc, []).append({**r["response"], "scheduling": r.get("scheduling")})
                if sc != "bye" and r.get("scheduling") != "SILENT":
                    await self.say(ws, "Ho gaya, bhej diya.", 0.5)
                continue
            ri = m.get("realtimeInput", {})
            if "text" in ri:
                self.texts.setdefault(sc, []).append(ri["text"])
                if "picked up" in ri["text"]:
                    if sc == "bye":
                        await self.say(ws, "Theek hai, bye!", 1.0, finish=False)
                        await self.tool(ws, "end_call", {"outcome": "not_interested"})
                        await ws.send(json.dumps({"serverContent": {"turnComplete": True}, "usageMetadata": USAGE}))
                    else:
                        await self.say(ws, "Namaste main Ria bol rahi hoon Thomas Cook se aapki trip ke baare mein", 6.0 if sc in ("barge", "backchannel") else 1.0)
                continue
            if "audio" in ri:
                x = np.frombuffer(base64.b64decode(ri["audio"]["data"]), "<i2").astype(float)
                if np.sqrt(np.mean(x * x)) > 1000:
                    loud, quiet = loud + 1, 0
                elif loud:
                    quiet += 1
                if loud >= 5 and quiet >= 25:
                    loud = quiet = 0
                    turns += 1
                    if sc == "drop" and not self.drops.get(sc):
                        self.drops[sc] = 1
                        await ws.send(json.dumps({"sessionResumptionUpdate": {"newHandle": "h-1", "resumable": True}}))
                        await ws.close(1011, "internal error")
                        return
                    await ws.send(json.dumps({"serverContent": {"inputTranscription": {"text": " haan 4111 1111 1111 1111 book kar do"}}}))
                    if sc == "pay":
                        await self.tool(ws, "send_payment_link", {"package": "europe_for_all", "departure_date": "2027-05-16" if turns > 1 else "2027-05-15", "adults": 2,
                                                                  "flights": "included", "customer_agreement": "haan book kar do"})
                    elif sc == "dnc":
                        await self.say(ws, "Maaf kijiye, aage se call nahi aayega.", 0.5, finish=False)
                        await self.tool(ws, "mark_do_not_call", {"reason": "asked"})
                    else:
                        await self.say(ws, "Achha, samajh gayi.", 0.5)

    def serve(self):
        return websockets.serve(self.handle, "localhost", 0, max_size=1 << 24)
