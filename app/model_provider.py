import abc
from typing import Protocol, Iterator

class ChatModel(Protocol):
    def generate(self, messages: list[dict]) -> str: ...
    def generate_stream(self, messages: list[dict]) -> Iterator[str]: ...

class BaseProvider(abc.ABC):
    @abc.abstractmethod
    def generate(self, messages: list[dict]) -> str:
        raise NotImplementedError
    
    def generate_stream(self, messages: list[dict]) -> Iterator[str]:
        """流式生成，默認實現為一次性返回完整回應"""
        full_response = self.generate(messages)
        yield full_response

class EchoProvider(BaseProvider):
    """Fallback provider: echoes last user message."""
    def generate(self, messages: list[dict]) -> str:
        for m in reversed(messages):
            if m.get('role') == 'user':
                return f"(echo) {m.get('content','')}"
        return "(echo)"

# Example: wrap a local function / model
class LocalFunctionProvider(BaseProvider):
    def __init__(self, fn):
        self._fn = fn
    def generate(self, messages: list[dict]) -> str:
        return self._fn(messages)

# Placeholder for future integration with VS Code model endpoint
class RESTProvider(BaseProvider):
    def __init__(self, url: str, api_key: str | None = None, timeout: int = 60):
        import requests
        self._requests = requests
        self.url = url.rstrip('/')
        self.api_key = api_key
        self.timeout = timeout
    def generate(self, messages: list[dict]) -> str:
        headers = {"Content-Type":"application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        resp = self._requests.post(self.url, json={"messages": messages}, headers=headers, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()
        # Expect data like {"reply": "..."} else try other common keys
        return data.get("reply") or data.get("content") or str(data)

class OpenRouterProvider(BaseProvider):
    """OpenRouter API provider using openai==0.28 style client.

    Set environment variable OPENROUTER_API_KEY to avoid hardcoding secrets.
    """
    def __init__(self, model: str = "deepseek/deepseek-r1:free", api_key: str | None = None, system_prompt: str | None = None):
        import os
        try:
            import openai  # type: ignore
        except ImportError as e:
            raise RuntimeError("需要安裝 openai==0.28 (pip install openai==0.28)") from e
        self._openai = openai
        self._openai.api_base = "https://openrouter.ai/api/v1"
        self.api_key = api_key or os.getenv("OPENROUTER_API_KEY")
        self.model = model
        self.system_prompt = system_prompt

    def generate(self, messages: list[dict]) -> str:
        import copy
        if not self.api_key:
            return "[缺少 OPENROUTER_API_KEY 環境變數或 api_key 參數]"
        self._openai.api_key = self.api_key
        msgs = copy.deepcopy(messages)
        if self.system_prompt and not any(m.get('role') == 'system' for m in msgs):
            msgs.insert(0, {"role": "system", "content": self.system_prompt})
        try:
            resp = self._openai.ChatCompletion.create(model=self.model, messages=msgs)
        except Exception as e:
            return f"[OpenRouter 錯誤] {e}"
        choice = resp.choices[0].message
        # openai 0.28 returns object with 'content'
        return getattr(choice, 'content', '') or choice.get('content', '') or ""

class OpenRouterHTTPProvider(BaseProvider):
    """直接使用 requests 呼叫 OpenRouter /chat/completions，提供較詳細錯誤訊息。

    優點：
      - 可自訂標頭 (Referer, X-Title) 以符合 OpenRouter 推薦
      - 更容易印出錯誤返回 JSON
      - 支援流式輸出
    """
    def __init__(self,
                 model: str = "deepseek/deepseek-r1:free",
                 api_key: str | None = None,
                 system_prompt: str | None = None,
                 referer: str | None = None,
                 title: str | None = None,
                 timeout: int = 120):
        import os, requests
        self._requests = requests
        self.api_key = api_key or os.getenv("OPENROUTER_API_KEY")
        self.model = model
        self.system_prompt = system_prompt
        self.referer = referer
        self.title = title
        self.timeout = timeout
        self.endpoint = "https://openrouter.ai/api/v1/chat/completions"

    def generate(self, messages: list[dict]) -> str:
        import copy, json
        if not self.api_key:
            return "[缺少 OPENROUTER_API_KEY 環境變數或 api_key]"
        msgs = copy.deepcopy(messages)
        if self.system_prompt and not any(m.get('role') == 'system' for m in msgs):
            msgs.insert(0, {"role": "system", "content": self.system_prompt})
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        def _ascii_safe(val: str) -> str:
            try:
                val.encode('latin-1')
                return val
            except UnicodeEncodeError:
                # 盡量保留英數，剔除其他字元
                filtered = ''.join(ch for ch in val if ord(ch) < 128)
                return filtered or "App"
        if self.referer:
            headers["HTTP-Referer"] = _ascii_safe(self.referer)
        if self.title:
            headers["X-Title"] = _ascii_safe(self.title)
        payload = {"model": self.model, "messages": msgs}
        try:
            resp = self._requests.post(self.endpoint, headers=headers, json=payload, timeout=self.timeout)
        except Exception as e:
            return f"[網路錯誤] {e}"
        if not resp.ok:
            snippet = resp.text[:500]
            return f"[HTTP {resp.status_code}] {snippet}"
        try:
            data = resp.json()
        except json.JSONDecodeError:
            return f"[解析錯誤] 非 JSON 回應: {resp.text[:300]}"
        try:
            return data["choices"][0]["message"]["content"]
        except Exception:
            return f"[格式異常] {data}"

    def generate_stream(self, messages: list[dict]) -> Iterator[str]:
        """流式生成回應"""
        import copy, json
        if not self.api_key:
            yield "[缺少 OPENROUTER_API_KEY 環境變數或 api_key]"
            return
            
        msgs = copy.deepcopy(messages)
        if self.system_prompt and not any(m.get('role') == 'system' for m in msgs):
            msgs.insert(0, {"role": "system", "content": self.system_prompt})
            
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        def _ascii_safe(val: str) -> str:
            try:
                val.encode('latin-1')
                return val
            except UnicodeEncodeError:
                filtered = ''.join(ch for ch in val if ord(ch) < 128)
                return filtered or "App"
                
        if self.referer:
            headers["HTTP-Referer"] = _ascii_safe(self.referer)
        if self.title:
            headers["X-Title"] = _ascii_safe(self.title)
            
        payload = {
            "model": self.model, 
            "messages": msgs,
            "stream": True  # 啟用流式輸出
        }
        
        try:
            resp = self._requests.post(
                self.endpoint, 
                headers=headers, 
                json=payload, 
                timeout=self.timeout,
                stream=True  # 重要：啟用流式回應
            )
        except Exception as e:
            yield f"[網路錯誤] {e}"
            return
            
        if not resp.ok:
            snippet = resp.text[:500]
            yield f"[HTTP {resp.status_code}] {snippet}"
            return
            
        try:
            # 處理 Server-Sent Events 格式
            for line in resp.iter_lines(decode_unicode=True):
                if not line:
                    continue
                    
                # SSE 格式: "data: {json}"
                if line.startswith("data: "):
                    data_str = line[6:]  # 移除 "data: " 前綴
                    
                    # 檢查結束標記
                    if data_str.strip() == "[DONE]":
                        break
                        
                    try:
                        data = json.loads(data_str)
                        # 提取增量內容
                        if "choices" in data and len(data["choices"]) > 0:
                            delta = data["choices"][0].get("delta", {})
                            content = delta.get("content", "")
                            if content:
                                yield content
                    except json.JSONDecodeError:
                        # 忽略無法解析的行
                        continue
                        
        except Exception as e:
            yield f"[流式解析錯誤] {e}"
