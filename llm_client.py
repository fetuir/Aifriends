import os
from typing import List, Dict, Any

from dotenv import load_dotenv


class LLMClient:
    """Thin wrapper around an LLM provider (OpenAI by default).

    Expects messages as a list of {role: 'user'|'assistant', text: str}.
    """

    def __init__(self, provider: str = "openai", model: str = "gpt-4o-mini") -> None:
        load_dotenv()
        self.provider = provider
        self.model = model

        if self.provider == "openai":
            try:
                from openai import OpenAI  # type: ignore
            except Exception as e:
                raise RuntimeError("OpenAI SDK not installed. Please install 'openai'.") from e
            self._client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        elif self.provider == "deepseek":
            # DeepSeek provides an OpenAI-compatible API at https://api.deepseek.com
            try:
                from openai import OpenAI  # type: ignore
            except Exception as e:
                raise RuntimeError("OpenAI SDK not installed. Please install 'openai'.") from e
            api_key = os.getenv("DEEPSEEK_API_KEY")
            if not api_key:
                raise RuntimeError("Missing DEEPSEEK_API_KEY in environment.")
            self._client = OpenAI(api_key=api_key, base_url="https://api.deepseek.com")
        else:
            raise NotImplementedError(f"Unsupported LLM provider: {self.provider}")

    def chat(self, messages: List[Dict[str, Any]]) -> str:
        if self.provider in ("openai", "deepseek"):
            # Convert to OpenAI format
            formatted = [
                {"role": m["role"], "content": m["text"]}
                for m in messages
                if m.get("role") in ("user", "assistant", "system")
            ]
            resp = self._client.chat.completions.create(
                model=self.model,
                messages=formatted,
                temperature=0.7,
                max_tokens=256,
            )
            return resp.choices[0].message.content or ""
        raise NotImplementedError


