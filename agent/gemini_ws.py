"""Thin raw WebSocket client for the Gemini Live API.

Raw rather than the SDK so every usageMetadata report is kept exactly as Google sent it.
The key travels in a header, never in the URL, so it can't leak through an error message.
"""
import asyncio
import base64
import json
import os

import websockets

URL = "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent"


class LiveError(Exception):
    pass


class GeminiLive:
    def __init__(self, ws, model):
        self.ws, self.model = ws, model

    @classmethod
    async def connect(cls, setup, *, key=None, timeout=15):
        """setup: the `setup` message with a bare model name. Raises LiveError if the session is refused."""
        url = os.environ.get("GEMINI_LIVE_URL", URL)       # tests point this at a fake server
        key = key or os.environ.get("GEMINI_API_KEY", "")
        model = setup["model"]
        ws = None
        try:
            ws = await websockets.connect(url, additional_headers={"x-goog-api-key": key}, max_size=16 * 1024 * 1024,
                                          open_timeout=timeout, ping_interval=20, ping_timeout=20)
            await ws.send(json.dumps({"setup": {**setup, "model": f"models/{model}"}}))
            first = json.loads(await asyncio.wait_for(ws.recv(), timeout))
            if "setupComplete" not in first:
                raise LiveError(f"{model}: unexpected first message {str(first)[:200]}")
            return cls(ws, model)
        except LiveError:
            await ws.close()
            raise
        except Exception as e:
            if ws is not None:
                await ws.close()
            raise LiveError(f"{model}: {type(e).__name__}: {str(e)[:300]}") from None

    async def _send(self, msg):
        await self.ws.send(json.dumps(msg))

    async def audio(self, pcm16k):
        await self._send({"realtimeInput": {"audio": {"data": base64.b64encode(pcm16k).decode(), "mimeType": "audio/pcm;rate=16000"}}})

    async def text(self, text):
        await self._send({"realtimeInput": {"text": text}})

    async def tool_response(self, responses):
        await self._send({"toolResponse": {"functionResponses": responses}})

    async def messages(self):
        async for raw in self.ws:
            yield json.loads(raw)

    async def close(self):
        await self.ws.close()


def audio_chunks(server_content):
    for part in (server_content.get("modelTurn") or {}).get("parts", []):
        blob = part.get("inlineData")
        if blob and blob.get("data"):
            yield base64.b64decode(blob["data"])
