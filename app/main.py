import json
from pathlib import Path

from fastapi import FastAPI, WebSocket
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .text_utils import annotate

BASE = Path(__file__).resolve().parent.parent
app = FastAPI(title="Mandarin Reader")
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")


class AnnotateIn(BaseModel):
    text: str


@app.get("/")
def index():
    return FileResponse(BASE / "static" / "index.html")


@app.post("/api/annotate")
def api_annotate(body: AnnotateIn):
    return {"chars": annotate(body.text)}


@app.websocket("/ws/audio")
async def ws_audio(ws: WebSocket):
    """Receives raw Float32 PCM from the browser.
    1st message: JSON {"sampleRate": 48000}
    next messages: binary chunks (little-endian float32, mono)
    Sends back JSON events, e.g. {"type": "score", "index": 3, "score": 0.82}
    """
    await ws.accept()
    sample_rate = 48000
    buffer = bytearray()
    reported = 0.0

    while True:
        msg = await ws.receive()
        if msg["type"] == "websocket.disconnect":
            break

        if msg.get("text") is not None:
            sample_rate = json.loads(msg["text"]).get("sampleRate", sample_rate)
        elif msg.get("bytes") is not None:
            buffer.extend(msg["bytes"])
            seconds = len(buffer) / 4 / sample_rate

            # Stub: report buffered audio once per second.
            # TODO: VAD -> cut a phrase -> align to syllables -> score ->
            #       await ws.send_json({"type": "score", "index": i, "score": s})
            if seconds - reported >= 1.0:
                reported = seconds
                await ws.send_json({"type": "debug", "seconds": round(seconds, 1)})
