import base64
import datetime
import hashlib
import hmac
import json
import threading
import time
from typing import Optional

import pyaudio
from dotenv import load_dotenv
import os
from websocket import create_connection
from urllib.parse import quote, urlencode


def _rfc1123_date() -> str:
    now = datetime.datetime.utcnow()
    return now.strftime('%a, %d %b %Y %H:%M:%S GMT')


def _build_ws_url(app_id: str, api_key: str, api_secret: str) -> str:
    host = "iat-api.xfyun.cn"
    request_line = "GET /v2/iat HTTP/1.1"
    date = _rfc1123_date()
    signature_origin = f"host: {host}\n" f"date: {date}\n" f"{request_line}"
    signature_sha = hmac.new(api_secret.encode('utf-8'), signature_origin.encode('utf-8'), digestmod=hashlib.sha256).digest()
    signature = base64.b64encode(signature_sha).decode('utf-8')
    authorization_origin = f'api_key="{api_key}", algorithm="hmac-sha256", headers="host date request-line", signature="{signature}"'
    authorization = base64.b64encode(authorization_origin.encode('utf-8')).decode('utf-8')
    query = urlencode({
        "authorization": authorization,
        "date": date,
        "host": host,
    })
    return f"wss://{host}/v2/iat?{query}"


class IflytekASR:
    """Minimal iFlytek IAT (WebSocket) client with local microphone capture.

    Captures PCM16 mono at 16kHz and streams to iFlytek, returns the full text.
    """

    def __init__(self, app_id_env: str = "IFLYTEK_APPID", api_key_env: str = "IFLYTEK_API_KEY", api_secret_env: str = "IFLYTEK_API_SECRET") -> None:
        load_dotenv()
        self.app_id = os.getenv(app_id_env, "")
        self.api_key = os.getenv(api_key_env, "")
        self.api_secret = os.getenv(api_secret_env, "")
        if not (self.app_id and self.api_key and self.api_secret):
            raise RuntimeError("Missing iFlytek credentials in environment (.env)")

        # Audio capture settings
        self.rate = 16000
        self.format = pyaudio.paInt16
        self.channels = 1
        self.chunk = 1600  # 100ms of audio at 16k mono (2 bytes/sample)

    def _capture_generator(self, seconds: int):
        p = pyaudio.PyAudio()
        stream = p.open(format=self.format, channels=self.channels, rate=self.rate, input=True, frames_per_buffer=self.chunk)
        frames = int(self.rate / (self.chunk // 2) / 10 * seconds)  # approximate number of chunks
        try:
            for _ in range(int(seconds * 10)):
                data = stream.read(self.chunk, exception_on_overflow=False)
                yield data
        finally:
            stream.stop_stream()
            stream.close()
            p.terminate()

    def transcribe_once(self, max_seconds: int = 5, language: str = "zh_cn", accent: str = "mandarin", debug: bool = False) -> Optional[str]:
        url = _build_ws_url(self.app_id, self.api_key, self.api_secret)
        if debug:
            print("[DEBUG][IAT] Connecting:", url)
        ws = create_connection(url, timeout=10)
        if debug:
            print("[DEBUG][IAT] Connected")
        # Use segment buffer with replacement support
        segments = []  # list[str]

        try:
            # First frame
            first_frame = {
                "common": {"app_id": self.app_id},
                "business": {
                    "language": language,
                    "domain": "iat",
                    "accent": accent,
                    "vinfo": 1,
                    "vad_eos": 5000,
                    "ptt": 0  # no punctuation to reduce false punctuation-only outputs
                },
                "data": {
                    "status": 0,
                    "format": "audio/L16;rate=16000",
                    "encoding": "raw",
                    "audio": ""
                }
            }
            ws.send(json.dumps(first_frame))
            if debug:
                print("[DEBUG][IAT] First frame sent")

            # Stream audio chunks
            for chunk in self._capture_generator(max_seconds):
                frame = {
                    "data": {
                        "status": 1,
                        "format": "audio/L16;rate=16000",
                        "encoding": "raw",
                        "audio": base64.b64encode(chunk).decode('utf-8')
                    }
                }
                ws.send(json.dumps(frame))
                # Receive partial results if available
                try:
                    ws.settimeout(0.01)
                    msg = ws.recv()
                    if msg:
                        if debug:
                            _log_iat_message(msg)
                        seg_update = _parse_iat_segments(msg)
                        if seg_update is not None:
                            pgs, rg, text = seg_update
                            if pgs == 'rpl' and isinstance(rg, list) and len(rg) == 2:
                                start, end = rg
                                # ensure segments length
                                while len(segments) < end + 1:
                                    segments.append("")
                                for i in range(start, end + 1):
                                    segments[i] = ""
                                # put new text at start position
                                if start < len(segments):
                                    segments[start] = text
                            else:
                                segments.append(text)
                except Exception:
                    pass

            # Last frame
            last_frame = {
                "data": {
                    "status": 2,
                    "format": "audio/L16;rate=16000",
                    "encoding": "raw",
                    "audio": ""
                }
            }
            ws.send(json.dumps(last_frame))
            if debug:
                print("[DEBUG][IAT] Last frame sent")

            # Read final results until server closes or timeout
            end_time = time.time() + 5
            while time.time() < end_time:
                try:
                    ws.settimeout(0.5)
                    msg = ws.recv()
                    if not msg:
                        break
                    if debug:
                        _log_iat_message(msg)
                    seg_update = _parse_iat_segments(msg)
                    if seg_update is not None:
                        pgs, rg, text = seg_update
                        if pgs == 'rpl' and isinstance(rg, list) and len(rg) == 2:
                            start, end = rg
                            while len(segments) < end + 1:
                                segments.append("")
                            for i in range(start, end + 1):
                                segments[i] = ""
                            if start < len(segments):
                                segments[start] = text
                        else:
                            segments.append(text)
                except Exception:
                    break

        finally:
            try:
                ws.close()
            except Exception:
                pass

        assembled = "".join(s for s in segments if s)
        # If only punctuation, treat as no useful speech
        useful = "".join(ch for ch in assembled if ("\u4e00" <= ch <= "\u9fff") or ch.isalnum())
        return assembled.strip() if useful else None


def _parse_iat_result(message: str) -> Optional[str]:
    try:
        data = json.loads(message)
        if data.get("code") != 0:
            return None
        if "data" not in data:
            return None
        # Assemble text from ws result format
        wss = data["data"].get("result", {}).get("ws", [])
        text = "".join(w.get("cw", [{}])[0].get("w", "") for w in wss)
        # Some responses contain full transcription in "data.result" cumulatively
        return text
    except Exception:
        return None


def _parse_iat_segments(message: str) -> Optional[tuple]:
    """Parse iFlytek IAT result and return (pgs, rg, text) for segment handling.

    pgs can be 'apd' (append) or 'rpl' (replace). rg is [start, end] when pgs == 'rpl'.
    """
    try:
        data = json.loads(message)
        if data.get("code") != 0:
            return None
        result = data.get("data", {}).get("result", {})
        wss = result.get("ws", [])
        text = "".join(cw.get("w", "") for ws in wss for cw in ws.get("cw", []))
        pgs = result.get("pgs")
        rg = result.get("rg")
        return pgs, rg, text
    except Exception:
        return None


def _log_iat_message(message: str) -> None:
    try:
        data = json.loads(message)
        code = data.get("code")
        sid = data.get("sid")
        if code != 0:
            print(f"[DEBUG][IAT] code={code}, sid={sid}, msg={data.get('message')}")
        else:
            status = data.get("data", {}).get("status")
            print(f"[DEBUG][IAT] ok, status={status}, sid={sid}")
    except Exception as e:
        print("[DEBUG][IAT] parse error", e)


