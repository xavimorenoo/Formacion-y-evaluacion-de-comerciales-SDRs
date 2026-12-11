"""Adapt one pinned Piper voice to Pein's private WAV provider contract."""

import io
import json
import wave
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from struct import iter_unpack

from onnxruntime import InferenceSession, SessionOptions
from piper_tts import PiperVoice
from piper_tts.config import PiperConfig

VOICE = "es_ES-davefx-medium"
VOICE_MODEL = Path(f"/models/{VOICE}.onnx")
MAX_WAV_BYTES = 10 * 1024 * 1024
LEADING_SCAN_MS = 320
ONSET_PADDING_MS = 35
ONSET_WINDOW_MS = 10
ONSET_PCM_RMS = 48
ONSET_PCM_PEAK = 256
SESSION_OPTIONS = SessionOptions()
# Match the container's CPU budget instead of creating a pool for the whole host.
SESSION_OPTIONS.intra_op_num_threads = 2
SESSION_OPTIONS.inter_op_num_threads = 1
SESSION_OPTIONS.add_session_config_entry("session.intra_op.allow_spinning", "0")
SYNTHESIZER = PiperVoice(
    config=PiperConfig.from_dict(
        json.loads(VOICE_MODEL.with_suffix(".onnx.json").read_text("utf-8"))
    ),
    session=InferenceSession(
        str(VOICE_MODEL),
        sess_options=SESSION_OPTIONS,
        providers=["CPUExecutionProvider"],
    ),
)


def trim_leading_silence(audio: io.BytesIO) -> io.BytesIO:
    audio.seek(0)
    with wave.open(audio, "rb") as source:
        if source.getnchannels() != 1 or source.getsampwidth() != 2:
            return audio
        rate = source.getframerate()
        head = source.readframes(rate * LEADING_SCAN_MS // 1000)
        first_signal = speech_onset(head, max(1, rate * ONSET_WINDOW_MS // 1000))
        if first_signal is None:
            return audio
        skipped = first_signal - rate * ONSET_PADDING_MS // 1000
        if skipped <= 0:
            return audio

        # Preserve the onset and every subsequent sample, including internal pauses.
        source.setpos(skipped)
        trimmed = io.BytesIO()
        with wave.open(trimmed, "wb") as target:
            target.setparams(source.getparams())
            target.writeframes(source.readframes(source.getnframes() - skipped))
        return trimmed


def speech_onset(pcm: bytes, window_frames: int) -> int | None:
    window_bytes = window_frames * 2
    weak_onset: int | None = None
    for offset in range(0, len(pcm), window_bytes):
        samples = [
            value for (value,) in iter_unpack("<h", pcm[offset : offset + window_bytes])
        ]
        first_frame = offset // 2
        # Preserve a short attack or two adjacent quiet-but-voiced windows.
        if max(map(abs, samples)) >= ONSET_PCM_PEAK:
            return weak_onset if weak_onset is not None else first_frame
        if sum(value * value for value in samples) >= len(samples) * ONSET_PCM_RMS**2:
            if weak_onset is not None:
                return weak_onset
            weak_onset = first_frame
        else:
            weak_onset = None
    return None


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
            if (
                not 0 < length <= 8192
                or self.headers.get_content_type() != "application/json"
            ):
                raise ValueError
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise TypeError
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
        except (TypeError, ValueError, UnicodeError, TimeoutError):
            self.send_error(HTTPStatus.BAD_REQUEST)
            return

        audio = io.BytesIO()
        try:
            with wave.open(audio, "wb") as target:
                SYNTHESIZER.synthesize_wav(text, target)
            if audio.getbuffer().nbytes > MAX_WAV_BYTES:
                raise ValueError
            audio = trim_leading_silence(audio)
        except (EOFError, RuntimeError, ValueError, wave.Error):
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
