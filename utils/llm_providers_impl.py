"""
Конкретные реализации LLM-провайдеров.
"""

import os
import time
from typing import Dict, Any, Optional

import httpx

from .llm_providers import LLMProvider, LLMProviderError, logger


class OpenAIProvider(LLMProvider):
    """Провайдер для OpenAI API."""

    provider_name = "openai"
    default_model = "gpt-4o-mini"

    def _validate_config(self) -> None:
        api_key = self.config.get("api_key") or os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise LLMProviderError("OPENAI_API_KEY не найден в .env файле")
        self.api_key = api_key
        self.model = self.config.get("model", self.default_model)

    def _init_client(self) -> None:
        try:
            from openai import OpenAI
            self.client = OpenAI(api_key=self.api_key)
        except ImportError:
            raise LLMProviderError("Библиотека openai не установлена: pip install openai")

    def generate(self, prompt: str) -> str:
        try:
            from openai import OpenAIError, RateLimitError, APIConnectionError

            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "Ты помощник для анализа диалогов с клиентами. Возвращай только JSON."},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.3,
                max_tokens=1000,
                timeout=30
            )

            if not response.choices or not response.choices[0].message.content:
                raise LLMProviderError("Пустой ответ от OpenAI API")

            return response.choices[0].message.content

        except RateLimitError:
            raise LLMProviderError("Превышен лимит запросов к OpenAI API")
        except APIConnectionError:
            raise LLMProviderError("Ошибка подключения к OpenAI API")
        except OpenAIError as e:
            raise LLMProviderError(f"Ошибка OpenAI API: {e}")
        except Exception as e:
            raise LLMProviderError(f"Неожиданная ошибка OpenAI: {e}")


class AnthropicProvider(LLMProvider):
    """Провайдер для Anthropic API (Claude)."""

    provider_name = "anthropic"
    default_model = "claude-3-haiku-20240307"

    def _validate_config(self) -> None:
        api_key = self.config.get("api_key") or os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            raise LLMProviderError("ANTHROPIC_API_KEY не найден в .env файле")
        self.api_key = api_key
        self.model = self.config.get("model", self.default_model)

    def _init_client(self) -> None:
        try:
            from anthropic import Anthropic
            self.client = Anthropic(api_key=self.api_key)
        except ImportError:
            raise LLMProviderError("Библиотека anthropic не установлена: pip install anthropic")

    def generate(self, prompt: str) -> str:
        try:
            from anthropic import AnthropicError, RateLimitError, APIConnectionError

            response = self.client.messages.create(
                model=self.model,
                max_tokens=1000,
                messages=[{"role": "user", "content": prompt}],
                timeout=30
            )

            if not response.content or not response.content[0].text:
                raise LLMProviderError("Пустой ответ от Anthropic API")

            return response.content[0].text

        except RateLimitError:
            raise LLMProviderError("Превышен лимит запросов к Anthropic API")
        except APIConnectionError:
            raise LLMProviderError("Ошибка подключения к Anthropic API")
        except AnthropicError as e:
            raise LLMProviderError(f"Ошибка Anthropic API: {e}")
        except Exception as e:
            raise LLMProviderError(f"Неожиданная ошибка Anthropic: {e}")


class OllamaProvider(LLMProvider):
    """
    Провайдер для локальных LLM через Ollama.
    
    Ollama позволяет запускать модели локально:
    - llama3.2, mistral, gemma2, qwen2.5 и др.
    - Установка: https://ollama.com/download
    - Запуск модели: ollama run llama3.2
    """

    provider_name = "ollama"
    default_model = "llama3.2"

    def _validate_config(self) -> None:
        self.host = self.config.get("host") or os.getenv("OLLAMA_HOST", "http://localhost:11434")
        self.model = self.config.get("model") or os.getenv("OLLAMA_MODEL", self.default_model)
        
        # Убираем trailing slash
        self.host = self.host.rstrip('/')

    def _init_client(self) -> None:
        try:
            import ollama
            self.client = ollama.Client(host=self.host)
            
            # Проверка доступности сервера
            try:
                self.client.list()
            except Exception as e:
                logger.warning(f"Не удалось подключиться к Ollama: {e}")
                logger.warning("Убедитесь, что Ollama запущен: ollama serve")
                
        except ImportError:
            raise LLMProviderError("Библиотека ollama не установлена: pip install ollama")

    def generate(self, prompt: str) -> str:
        try:
            import ollama
            from ollama import ResponseError

            response = self.client.chat(
                model=self.model,
                messages=[
                    {"role": "system", "content": "Ты помощник для анализа диалогов с клиентами. Возвращай только JSON."},
                    {"role": "user", "content": prompt}
                ],
                options={
                    "temperature": 0.3,
                    "num_predict": 1000
                }
            )

            if not response or not response.get("message", {}).get("content"):
                raise LLMProviderError("Пустой ответ от Ollama")

            return response["message"]["content"]

        except ResponseError as e:
            if "model not found" in str(e).lower():
                raise LLMProviderError(
                    f"Модель '{self.model}' не найдена. "
                    f"Установите её: ollama pull {self.model}"
                )
            raise LLMProviderError(f"Ошибка Ollama API: {e}")
        except ConnectionError:
            raise LLMProviderError(
                "Не удалось подключиться к Ollama. "
                "Убедитесь, что Ollama запущен: ollama serve"
            )
        except Exception as e:
            raise LLMProviderError(f"Неожиданная ошибка Ollama: {e}")

    def get_model_info(self) -> Dict[str, str]:
        return {
            "provider": self.provider_name,
            "model": self.model,
            "host": self.host
        }

    def list_local_models(self) -> list:
        """
        Получение списка локально установленных моделей.

        Returns:
            Список моделей или пустой список при ошибке
        """
        try:
            response = self.client.list()
            return [model.get("name", "unknown") for model in response.get("models", [])]
        except Exception:
            return []


class GenAPIProvider(LLMProvider):
    """
    Провайдер для GenAPI (gen-api.ru) — российский API-шлюз к LLM.
    
    Поддерживает модели: gpt-4o-mini, gpt-5-mini, claude-3-haiku и др.
    Документация: https://gen-api.ru
    
    Особенности:
    - Использует эндпоинт /networks/{model} (не /chat/completions)
    - Формат messages: content как массив блоков [{"type": "text", "text": "..."}]
    - Поддержка синхронного и асинхронного режима (опрос через request_id)
    """

    provider_name = "genapi"
    default_model = "gpt-4o-mini"
    base_url = "https://api.gen-api.ru/api/v1"

    def _validate_config(self) -> None:
        api_key = self.config.get("api_key") or os.getenv("GENAPI_KEY")
        if not api_key:
            raise LLMProviderError("GENAPI_KEY не найден в .env файле")
        self.api_key = api_key
        self.model = self.config.get("model") or os.getenv("GENAPI_MODEL", self.default_model)
        self.base_url = self.config.get("base_url", self.base_url).rstrip("/")

    def _init_client(self) -> None:
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def _sanitize_messages(self, messages: list) -> list:
        """Конвертация сообщений в формат GenAPI: content как массив блоков."""
        sanitized = []
        for msg in messages:
            if not isinstance(msg, dict):
                continue
            role = msg.get("role", "user")
            if role not in ("system", "user", "assistant"):
                role = "user"
            content = msg.get("content", "")
            # GenAPI требует content как массив блоков
            if isinstance(content, str):
                content = [{"type": "text", "text": content}]
            elif isinstance(content, list):
                # Оставляем как есть, если уже массив
                pass
            sanitized.append({"role": role, "content": content})
        return sanitized

    def _extract_text(self, data: Dict[str, Any]) -> str:
        """Извлечение текста из ответа GenAPI."""
        if not isinstance(data, dict):
            return ""
        
        # Кандидаты на поля с текстом
        candidates = ["output", "result", "data", "full_response", "response", "content"]
        for key in candidates:
            value = data.get(key)
            if not value:
                continue
            if isinstance(value, str):
                return value.strip()
            if isinstance(value, list) and value:
                # Может быть массивом блоков или сообщений
                first = value[0]
                if isinstance(first, dict):
                    # Проверяем message.content
                    msg = first.get("message")
                    if isinstance(msg, dict):
                        content = msg.get("content")
                        if isinstance(content, str):
                            return content.strip()
                        if isinstance(content, list):
                            # Массив блоков [{"type": "text", "text": "..."}]
                            texts = []
                            for block in content:
                                if isinstance(block, dict) and block.get("type") == "text":
                                    texts.append(block.get("text", ""))
                            if texts:
                                return "\n".join(texts).strip()
                    # Проверяем choices[0].message.content
                    choices = first.get("choices", [])
                    if choices and isinstance(choices[0], dict):
                        msg = choices[0].get("message", {})
                        if isinstance(msg, dict):
                            content = msg.get("content")
                            if isinstance(content, str):
                                return content.strip()
        return ""

    def _poll_until_success(self, request_id: str, max_attempts: int = 60, delay: float = 2.0) -> Dict[str, Any]:
        """Опрос результата по request_id до статуса success."""
        url = f"{self.base_url}/request/get/{request_id}"

        with httpx.Client(timeout=httpx.Timeout(30.0), headers=self.headers) as client:
            for _ in range(max_attempts):
                time.sleep(delay)
                response = client.get(url)
                if response.status_code != 200:
                    continue
                data = response.json()
                status = data.get("status")
                if status == "success":
                    return data
                if status == "failed":
                    msg = data.get("message", "Unknown error")
                    raise LLMProviderError(f"GenAPI request failed: {msg}")

        raise LLMProviderError(f"GenAPI polling timeout after {max_attempts} attempts")

    def generate(self, prompt: str) -> str:
        """
        Генерация ответа через GenAPI.

        Args:
            prompt: Текст промпта

        Returns:
            Текст ответа

        Raises:
            LLMProviderError: Если ошибка API
        """
        url = f"{self.base_url}/networks/{self.model}"
        payload = {
            "messages": self._sanitize_messages([
                {"role": "system", "content": [{"type": "text", "text": "Ты помощник для анализа диалогов с клиентами. Возвращай только JSON."}]},
                {"role": "user", "content": [{"type": "text", "text": prompt}]}
            ]),
            "is_sync": True,
            "temperature": 0.3,
            "max_tokens": 1000,
        }

        try:
            with httpx.Client(timeout=httpx.Timeout(60.0), headers=self.headers) as client:
                response = client.post(url, json=payload)
                
                if response.status_code == 429:
                    raise LLMProviderError("GenAPI rate limit exceeded")
                
                response.raise_for_status()
                data = response.json()

            # Проверка на синхронный ответ
            if data.get("status") == "success":
                text = self._extract_text(data)
                if not text:
                    raise LLMProviderError("Пустой ответ от GenAPI")
                return text
            
            # Асинхронный режим — опрос по request_id
            request_id = data.get("request_id")
            if not request_id:
                raise LLMProviderError(f"GenAPI unexpected response: {data}")
            
            data = self._poll_until_success(str(request_id))
            text = self._extract_text(data)
            
            if not text:
                raise LLMProviderError("Пустой ответ от GenAPI после опроса")
            
            return text

        except httpx.HTTPStatusError as e:
            raise LLMProviderError(f"GenAPI HTTP error: {e.response.status_code}")
        except httpx.RequestError as e:
            raise LLMProviderError(f"GenAPI connection error: {e}")
        except LLMProviderError:
            raise
        except Exception as e:
            raise LLMProviderError(f"Неожиданная ошибка GenAPI: {e}")

    def get_model_info(self) -> Dict[str, str]:
        return {
            "provider": self.provider_name,
            "model": self.model,
            "base_url": self.base_url
        }
