import json
import os
from datetime import datetime
from typing import Optional

from dotenv import load_dotenv

from dialogue_manager import DialogueManager
from data_logger import log_conversation
from voice_io import VoiceIO
from llm_client import LLMClient


def load_config(config_path: str = "config.json") -> dict:
    """Load JSON config from path."""
    with open(config_path, "r", encoding="utf-8") as f:
        return json.load(f)


def simulate_dialogue() -> None:
    """Run a simple text-mode loop simulating wake-word detection and dialogue.

    Flow:
    1) Ask for user_id
    2) Idle listening for wake word (text input)
    3) When wake word is entered, enter dialogue mode until user says '再见'
    4) Each exchange is logged
    """
    load_dotenv()
    config = load_config()

    data_root = config.get("data_path", "./data/")
    wake_word = config.get("wake_word", "小星星")
    language = config.get("language", "zh-CN")

    os.makedirs(data_root, exist_ok=True)

    print("🎧 当前处于文本模拟模式（等待硬件接入后自动切换语音交互）")
    print("提示：输入用户ID开始。例如：001")
    user_id = input("请输入用户ID: ").strip() or "default"

    manager = DialogueManager(data_root=data_root, language=language)

    print(f"进入待机状态，等待唤醒词：{wake_word}。输入 Ctrl+C 可退出程序。")
    while True:
        try:
            text = input("(待机) 请输入内容: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n程序结束，再见～")
            break

        if not text:
            continue

        if text == wake_word:
            print("被唤醒啦～开始对话模式。对我说点什么吧！（输入 '再见' 退出对话模式）")
            while True:
                try:
                    user_text = input("你: ").strip()
                except (EOFError, KeyboardInterrupt):
                    print("\n对话模式结束，回到待机。")
                    break

                if not user_text:
                    continue
                if user_text in ["再见", "bye", "退出", "结束"]:
                    print("小伙伴: 再见啦～有需要再叫我！")
                    break

                ai_reply = manager.get_reply(user_id=user_id, user_text=user_text)
                print(f"小伙伴: {ai_reply}")

                # Log record
                record = {
                    "user_id": user_id,
                    "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "user_text": user_text,
                    "ai_reply": ai_reply,
                }
                log_conversation(data_root=data_root, record=record)


if __name__ == "__main__":
    load_dotenv()
    config = load_config()
    mode = config.get("mode", "voice")

    data_root = config.get("data_path", "./data/")
    wake_word = config.get("wake_word", "小星星")
    language = config.get("language", "zh-CN")

    os.makedirs(data_root, exist_ok=True)

    # Initialize optional LLM client
    llm = None
    if config.get("llm_provider") == "openai":
        try:
            llm = LLMClient(provider="openai", model=config.get("llm_model", "gpt-4o-mini"))
        except Exception as e:
            print("LLM 未启用：", e)
    elif config.get("llm_provider") == "deepseek":
        try:
            llm = LLMClient(provider="deepseek", model=config.get("llm_model", "deepseek-chat"))
        except Exception as e:
            print("LLM 未启用：", e)

    manager = DialogueManager(data_root=data_root, language=language, llm_client=llm)

    if mode == "text":
        simulate_dialogue()
    else:
        # Voice mode
        stt_provider = config.get("stt_provider", "speechrecognition")
        tts_provider = config.get("tts_provider", "pyttsx3")
        debug = bool(config.get("debug", False))
        voice = VoiceIO(language=language, stt_provider=stt_provider, tts_provider=tts_provider, debug=debug)
        print("🎤 语音交互模式已启动：对我说唤醒词以开始，例如：小星星")
        if debug:
            # Quick self test: short ASR and TTS
            print("[DEBUG] Running startup self-test (ASR 2s + TTS)...")
            try:
                # Directly invoke iFlytek ASR/TTS internals via voice
                if hasattr(voice, "_iflytek") and voice._iflytek:
                    text = voice._iflytek.transcribe_once(max_seconds=2, debug=True)
                    print("[DEBUG] ASR result:", text)
                if hasattr(voice, "_iflytek_tts") and voice._iflytek_tts:
                    pcm = voice._iflytek_tts.synthesize_to_pcm("语音系统已连接。", debug=True)
                    if pcm:
                        voice._iflytek_tts.play_pcm(pcm)
            except Exception as e:
                print("[DEBUG] Self-test error:", e)
        # Remove user input for user_id; use a fixed default for now
        user_id = "default"

        while True:
            try:
                print("(待机) 正在监听唤醒词……")
                voice.listen_until_wake_word(wake_word)
                voice.speak("我在呢～请说话吧！说'再见'可以结束本次对话。")

                while True:
                    text = voice.listen_once(timeout=None, phrase_time_limit=6)
                    if not text:
                        continue
                    print("你:", text)
                    if text in ["再见", "拜拜", "结束", "退出"]:
                        voice.speak("再见啦～有需要再叫我！")
                        break

                    ai_reply = manager.get_reply(user_id=user_id, user_text=text)
                    print("小伙伴:", ai_reply)
                    voice.speak(ai_reply)

                    record = {
                        "user_id": user_id,
                        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "user_text": text,
                        "ai_reply": ai_reply,
                    }
                    log_conversation(data_root=data_root, record=record)
            except (KeyboardInterrupt, EOFError):
                print("\n程序结束，再见～")
                break


