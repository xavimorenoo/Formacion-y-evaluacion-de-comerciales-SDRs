"""Adapt one pinned Piper voice to Pein's private WAV provider contract."""

import io
import json
import wave
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer

from piper_tts import PiperVoice

VOICE = "es_ES-davefx-medium"
SYNTHESIZER = PiperVoice.load(f"/models/{VOICE}.onnx")


class SpeechHandler(BaseHTTPRequestHandler):
    timeout = 5

    def log_message(self, _format: str, *args: object) -> None:
        # Provider access logs must not include request targets or speech content.
        return

    def do_POST(self) -> None:
        if self.path != "/v1/audio/speech":
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 8192 or self.headers.get_content_type() != "application/json":
                raise ValueError
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError
            text = data.get("input")
            if (
                not isinstance(text, str)
                or not text.strip()
                or len(text) > 2000
                or data.get("model") != "piper"
                or data.get("voice") != VOICE
                or data.get("response_format") != "wav"
            ):
                raise ValueError
        except (ValueError, UnicodeError, TimeoutError):
            self.send_error(HTTPStatus.BAD_REQUEST)
            return

        audio = io.BytesIO()
        try:
            with wave.open(audio, "wb") as target:
                SYNTHESIZER.synthesize_wav(text, target)
        except (RuntimeError, ValueError, wave.Error):
            self.send_error(HTTPStatus.SERVICE_UNAVAILABLE)
            return
        if audio.getbuffer().nbytes > 10 * 1024 * 1024:
            self.send_error(HTTPStatus.SERVICE_UNAVAILABLE)
            return

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Content-Length", str(audio.getbuffer().nbytes))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(audio.getbuffer())
        except (ConnectionError, TimeoutError):
            return


if __name__ == "__main__":
    with HTTPServer(("0.0.0.0", 8080), SpeechHandler) as server:
        server.serve_forever()
