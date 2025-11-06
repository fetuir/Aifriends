import base64
import datetime
import hashlib
import hmac
import json
import os
import time
from typing import Optional

import pyaudio
from dotenv import load_dotenv
from websocket import create_connection
from urllib.parse import urlencode


def _rfc1123_date() -> str:
    now = datetime.datetime.utcnow()
    return now.strftime('%a, %d %b %Y %H:%M:%S GMT')


def _build_ws_url(app_id: str, api_key: str, api_secret: str) -> str:
    host = "tts-api.xfyun.cn"
    request_line = "GET /v2/tts HTTP/1.1"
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
    return f"wss://{host}/v2/tts?{query}"


class IflytekTTS:
    """iFlytek online TTS client via WebSocket.

    Synthesizes text to PCM16 mono 16kHz and plays via PyAudio.
    """

    def __init__(self, app_id_env: str = "IFLYTEK_APPID", api_key_env: str = "IFLYTEK_API_KEY", api_secret_env: str = "IFLYTEK_API_SECRET") -> None:
        load_dotenv()
        self.app_id = os.getenv(app_id_env, "")
        self.api_key = os.getenv(api_key_env, "")
        self.api_secret = os.getenv(api_secret_env, "")
        if not (self.app_id and self.api_key and self.api_secret):
            raise RuntimeError("Missing iFlytek credentials in environment (.env)")

        self.rate = 16000
        self.channels = 1

    def synthesize_to_pcm(self, text: str, vcn: str = "xiaoyan", speed: int = 50, volume: int = 50, pitch: int = 50, debug: bool = False) -> Optional[bytes]:
        url = _build_ws_url(self.app_id, self.api_key, self.api_secret)
        if debug:
            print("[DEBUG][TTS] Connecting:", url)
        ws = create_connection(url, timeout=10)
        if debug:
            print("[DEBUG][TTS] Connected")
        pcm_all = bytearray()
        try:
            frame = {
                "common": {"app_id": self.app_id},
                "business": {
                    "aue": "raw",
                    "auf": "audio/L16;rate=16000",
                    "vcn": vcn,
                    "speed": speed,
                    "volume": volume,
                    "pitch": pitch,
                    "tte": "UTF8"
                },
                "data": {
                    "status": 2,
                    "text": base64.b64encode(text.encode("utf-8")).decode("utf-8")
                }
            }
            ws.send(json.dumps(frame))
            if debug:
                print("[DEBUG][TTS] Request sent")

            end_time = time.time() + 15
            while time.time() < end_time:
                try:
                    ws.settimeout(2)
                    resp = ws.recv()
                except Exception:
                    break
                if not resp:
                    break
                data = json.loads(resp)
                if data.get("code") != 0:
                    if debug:
                        print(f"[DEBUG][TTS] code={data.get('code')}, msg={data.get('message')}")
                    break
                payload = data.get("data", {})
                audio_b64 = payload.get("audio")
                if audio_b64:
                    pcm_all.extend(base64.b64decode(audio_b64))
                if payload.get("status") == 2:
                    break
        finally:
            try:
                ws.close()
            except Exception:
                pass

        return bytes(pcm_all) if pcm_all else None

    def play_pcm(self, pcm_data: bytes) -> None:
        p = pyaudio.PyAudio()
        stream = p.open(format=pyaudio.paInt16, channels=self.channels, rate=self.rate, output=True)
        try:
            stream.write(pcm_data)
        finally:
            stream.stop_stream()
            stream.close()
            p.terminate()


