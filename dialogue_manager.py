import json
import os
from datetime import datetime
from typing import Dict, List, Any, Optional


class DialogueManager:
    """Manage multi-turn dialogue context per user with simple rule-based replies.

    Future extension points:
    - Integrate LLM API in `generate_ai_reply`
    - Add TTS/STT bridges in upper layers (kept out of core manager)
    - Safety/guardrail filters for kid-friendly content
    """

    def __init__(self, data_root: str, language: str = "zh-CN", llm_client: Optional[object] = None) -> None:
        """Initialize manager.

        Args:
            data_root: Base data directory (e.g., ./data/)
            language: Language code for responses
        """
        self.data_root = data_root
        self.users_dir = os.path.join(self.data_root, "users")
        self.language = language
        os.makedirs(self.users_dir, exist_ok=True)
        self.llm_client = llm_client

    def _user_context_path(self, user_id: str) -> str:
        return os.path.join(self.users_dir, f"{user_id}.json")

    def load_context(self, user_id: str) -> List[Dict[str, Any]]:
        """Load user's past messages; return empty if not present."""
        path = self._user_context_path(user_id)
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return []
        return []

    def save_context(self, user_id: str, messages: List[Dict[str, Any]]) -> None:
        """Persist user's messages to JSON."""
        path = self._user_context_path(user_id)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(messages, f, ensure_ascii=False, indent=2)

    def get_reply(self, user_id: str, user_text: str) -> str:
        """Generate AI reply and update context.

        Args:
            user_id: Unique user identifier
            user_text: Latest user input

        Returns:
            AI reply string
        """
        messages = self.load_context(user_id)
        messages.append({
            "role": "user",
            "text": user_text,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        })

        ai_reply = self.generate_ai_reply(messages)

        messages.append({
            "role": "assistant",
            "text": ai_reply,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        })

        self.save_context(user_id, messages)
        return ai_reply

    # -----------------
    # AI reply strategy
    # -----------------
    def generate_ai_reply(self, messages: List[Dict[str, Any]]) -> str:
        """Return a kid-friendly reply.

        Current: simple keyword/rule-based reply.
        Future: replace body to call LLM in `call_llm(messages)`.
        """
        last_user = next((m for m in reversed(messages) if m["role"] == "user"), None)
        text = (last_user or {}).get("text", "").strip()

        if not text:
            return "我在呢～可以和我聊聊你今天的事情吗？"

        lowered = text.lower()
        if any(k in text for k in ["你好", "嗨", "hello"]):
            return "你好呀！我是你的小伙伴～今天想聊点什么？"
        if any(k in text for k in ["开心", "高兴", "快乐"]):
            return "听到你这么开心我也好高兴！要不要分享开心的原因？"
        if any(k in text for k in ["难过", "伤心", "不开心", "生气"]):
            return "我在听呢～可以慢慢告诉我发生了什么，我们一起想办法。"
        if any(k in lowered for k in ["homework", "study", "学习", "作业"]):
            return "学习有时候很难，但一步一步来就会更容易哦，要不要试试番茄钟？"
        if any(k in text for k in ["讲个故事", "故事", "story"]):
            return "从前有颗小星星，最喜欢在夜空保护小朋友的梦想～你想听哪个主题的故事？"

        # Prefer LLM if configured, else fallback
        if self.llm_client is not None:
            try:
                return self.call_llm(messages)
            except Exception:
                pass
        return "我明白啦～要不要再多说一点点？或者我们换个话题也可以。"

    # -----------------
    # LLM placeholder
    # -----------------
    def call_llm(self, messages: List[Dict[str, Any]]) -> str:
        """Placeholder to integrate an LLM provider.

        Replace/extend this function to call OpenAI or other models.
        The input `messages` is a list of dicts with fields: role, text, timestamp.
        """
        if self.llm_client is None:
            raise NotImplementedError("LLM client not configured")
        # Strip timestamps for provider
        simple_messages = [
            {"role": m["role"], "text": m["text"]}
            for m in messages
            if m["role"] in ("user", "assistant", "system")
        ]
        return self.llm_client.chat(simple_messages)


