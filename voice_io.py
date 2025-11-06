import time
from typing import Optional

import pyttsx3
import speech_recognition as sr
from typing import Literal
from stt_iflytek import IflytekASR
from tts_iflytek import IflytekTTS


class VoiceIO:
    """Handle microphone input (STT) and speaker output (TTS).

    - STT: speech_recognition + PyAudio
    - TTS: pyttsx3 (offline, SAPI5 on Windows)
    """

    def __init__(self, language: str = "zh-CN", stt_provider: Literal["speechrecognition", "iflytek"] = "iflytek", tts_provider: Literal["pyttsx3", "iflytek"] = "iflytek", debug: bool = False) -> None:
        self.language = language
        self.debug = debug
        self.recognizer = sr.Recognizer()
        # Noise adjustment helps in real environments
        self.recognizer.pause_threshold = 0.6
        self.recognizer.energy_threshold = 300
        self.tts_provider = tts_provider
        if tts_provider == "pyttsx3":
            self.tts = pyttsx3.init()
            # Optional voice selection for zh-CN if available
            self._select_voice(language)
        else:
            self.tts = None
            self._iflytek_tts = IflytekTTS()
        self.stt_provider = stt_provider
        self._iflytek = None
        if stt_provider == "iflytek":
            self._iflytek = IflytekASR()

    def _select_voice(self, language: str) -> None:
        try:
            voices = self.tts.getProperty("voices")
            for v in voices:
                if language.lower() in (v.languages[0].decode().lower() if isinstance(v.languages[0], bytes) else str(v.languages[0]).lower()) or language.lower() in v.name.lower():
                    self.tts.setProperty("voice", v.id)
                    break
        except Exception:
            # Fallback to default voice
            pass

    def speak(self, text: str) -> None:
        if self.tts_provider == "pyttsx3" and self.tts is not None:
            self.tts.say(text)
            self.tts.runAndWait()
            return
        # iFlytek online TTS
        pcm = self._iflytek_tts.synthesize_to_pcm(text)
        if pcm:
            self._iflytek_tts.play_pcm(pcm)

    @staticmethod
    def _normalize(text: str) -> str:
        return "".join(ch for ch in text.strip().lower() if ch.isalnum() or '\u4e00' <= ch <= '\u9fff')

    @classmethod
    def _matches_wake(cls, heard: str, wake_word: str) -> bool:
        h = cls._normalize(heard)
        w = cls._normalize(wake_word)
        if not h or not w:
            return False
        if w in h:
            return True
        # simple similarity: count common chars
        common = sum(1 for c in set(w) if c in h)
        return common >= max(1, len(w) - 1)

    def listen_once(self, timeout: Optional[float] = None, phrase_time_limit: Optional[float] = None) -> Optional[str]:
        """Listen once from microphone and return recognized text (or None)."""
        if self.stt_provider == "iflytek" and self._iflytek is not None:
            # iFlytek handles its own capture inside
            seconds = int(phrase_time_limit) if phrase_time_limit else 5
            return self._iflytek.transcribe_once(max_seconds=seconds, debug=self.debug)

        with sr.Microphone() as source:
            try:
                self.recognizer.adjust_for_ambient_noise(source, duration=0.4)
            except Exception:
                pass
            audio = self.recognizer.listen(source, timeout=timeout, phrase_time_limit=phrase_time_limit)
        try:
            return self.recognizer.recognize_google(audio, language=self.language)
        except sr.UnknownValueError:
            return None
        except sr.RequestError:
            return None

    def listen_until_wake_word(self, wake_word: str) -> None:
        """Continuously listen until the wake word is heard."""
        while True:
            text = self.listen_once(timeout=None, phrase_time_limit=4)
            if self.debug:
                if text:
                    print(f"[DEBUG][ASR] Heard: {text}")
                else:
                    print("[DEBUG][ASR] No speech detected")
            if text and self._matches_wake(text, wake_word):
                if self.debug:
                    print(f"[DEBUG][ASR] Wake word matched: {wake_word}")
                return
            time.sleep(0.1)


