"""
AI Processor module for dialog analysis.
Использует абстракцию LLMProvider для поддержки различных провайдеров.
"""

import json
import logging
import os
from typing import Optional, Dict, Any

from dotenv import load_dotenv
from .llm_providers import LLMProvider, LLMProviderError
from .llm_providers_impl import OpenAIProvider, AnthropicProvider, OllamaProvider, GenAPIProvider

load_dotenv()

logger = logging.getLogger(__name__)


class AIProcessor:
    """
    Обработка диалогов с помощью ИИ для извлечения структурированных данных.
    
    Использует принцип Dependency Injection для поддержки различных LLM-провайдеров.
    """

    # Максимальный размер входного текста (символы)
    MAX_INPUT_LENGTH = 100000
    
    # Минимальный размер текста для анализа
    MIN_INPUT_LENGTH = 10

    # Карта провайдеров
    PROVIDER_MAP = {
        "openai": OpenAIProvider,
        "anthropic": AnthropicProvider,
        "ollama": OllamaProvider,
        "genapi": GenAPIProvider,
    }

    def __init__(self, provider: Optional[str] = None, config: Optional[Dict[str, Any]] = None):
        """
        Инициализация процессора.

        Args:
            provider: 'openai', 'anthropic' или 'ollama'. Если None, берётся из .env
            config: Дополнительная конфигурация для провайдера

        Raises:
            AIProcessorError: Если провайдер не поддерживается
        """
        self.provider_name = (provider or os.getenv("AI_PROVIDER", "openai")).lower()
        
        if self.provider_name not in self.PROVIDER_MAP:
            supported = ", ".join(self.PROVIDER_MAP.keys())
            raise AIProcessorError(
                f"Неподдерживаемый провайдер: {self.provider_name}. "
                f"Доступные: {supported}"
            )
        
        self.config = config or {}
        self.provider: LLMProvider = self._create_provider()
        
        logger.info(f"Инициализирован провайдер: {self.provider.get_model_info()}")

    def _create_provider(self) -> LLMProvider:
        """Создание экземпляра провайдера."""
        provider_class = self.PROVIDER_MAP[self.provider_name]
        return provider_class(config=self.config)

    def process_dialog(self, dialog_text: str) -> dict:
        """
        Обработка транскрибации диалога и извлечение структурированных данных.

        Args:
            dialog_text: Текст транскрибации диалога с клиентом

        Returns:
            Словарь с полями: client_name, topic, main_request, mood, next_steps

        Raises:
            AIProcessorError: Если текст невалиден или ошибка API
        """
        # Валидация входных данных
        self._validate_input(dialog_text)

        prompt = self._build_prompt(dialog_text)

        try:
            response_data = self.provider.generate(prompt)
            return self._parse_response(response_data)
        except LLMProviderError as e:
            logger.error(f"Ошибка провайдера {self.provider_name}: {e}")
            raise AIProcessorError(f"Ошибка при обработке диалога: {e}")
        except Exception as e:
            logger.error(f"Неожиданная ошибка обработки: {e}")
            raise AIProcessorError(f"Ошибка при обработке диалога: {e}")

    def _validate_input(self, dialog_text: str) -> None:
        """
        Валидация входного текста.

        Args:
            dialog_text: Текст для проверки

        Raises:
            AIProcessorError: Если текст невалиден
        """
        if not dialog_text or not isinstance(dialog_text, str):
            raise AIProcessorError("Текст диалога должен быть непустой строкой")
        
        text = dialog_text.strip()
        
        if len(text) < self.MIN_INPUT_LENGTH:
            raise AIProcessorError(
                f"Текст слишком короткий (минимум {self.MIN_INPUT_LENGTH} символов)"
            )
        
        if len(text) > self.MAX_INPUT_LENGTH:
            raise AIProcessorError(
                f"Текст слишком длинный (максимум {self.MAX_INPUT_LENGTH} символов)"
            )

    def _build_prompt(self, dialog_text: str) -> str:
        """Формирование промпта для ИИ."""
        return f"""Проанализируй следующую транскрибацию диалога с клиентом и извлеки структурированную информацию.

Транскрибация диалога:
---
{dialog_text}
---

Верни ответ ТОЛЬКО в формате JSON со следующими полями:
{{
    "client_name": "Имя клиента (если не указано, напиши 'Не указано')",
    "topic": "Основная тема разговора (1-2 предложения)",
    "main_request": "Основной запрос или проблема клиента",
    "mood": "Настроение клиента (позитивное/нейтральное/негативное/заинтересованное и т.д.)",
    "budget": "Желаемая стоимость или бюджет (если не указано, напиши 'Не указано')",
    "timeline": "Желаемые сроки выполнения (если не указано, напиши 'Не указано')",
    "product_requirements": "Что точно должно быть в финальном продукте (основные пожелания клиента, список функций/требований)",
    "next_steps": "Рекомендуемые следующие шаги (список действий)"
}}

Важно: верни только JSON, без дополнительного текста, без markdown-разметки."""

    def _parse_response(self, response_text: str) -> dict:
        """
        Парсинг ответа от ИИ в словарь.

        Args:
            response_text: Сырой текст ответа от ИИ

        Returns:
            Словарь с данными отчёта

        Raises:
            AIProcessorError: Если не удалось распарсить ответ
        """
        if not response_text or not isinstance(response_text, str):
            raise AIProcessorError("Пустой или невалидный ответ от ИИ")

        # Очистка от markdown-разметки, если есть
        text = response_text.strip()
        if text.startswith("```json"):
            text = text[7:]
        if text.startswith("```"):
            text = text[3:]
        if text.endswith("```"):
            text = text[:-3]
        text = text.strip()

        if not text:
            raise AIProcessorError("Пустой ответ после очистки от markdown")

        try:
            data = json.loads(text)
        except json.JSONDecodeError as e:
            # Попытка извлечь JSON из текста
            start = text.find("{")
            end = text.rfind("}") + 1
            if start != -1 and end > start:
                json_str = text[start:end]
                try:
                    data = json.loads(json_str)
                except json.JSONDecodeError:
                    raise AIProcessorError(f"Не удалось распарсить JSON из ответа ИИ: {e}")
            else:
                raise AIProcessorError(f"Не удалось найти JSON в ответе ИИ: {text[:200]}")

        # Валидация и заполнение полей по умолчанию
        result = {
            "client_name": str(data.get("client_name", "Не указано")).strip(),
            "topic": str(data.get("topic", "Не определено")).strip(),
            "main_request": str(data.get("main_request", "Не определено")).strip(),
            "mood": str(data.get("mood", "Не определено")).strip(),
            "budget": str(data.get("budget", "Не указано")).strip(),
            "timeline": str(data.get("timeline", "Не указано")).strip(),
            "product_requirements": data.get("product_requirements", []),
            "next_steps": data.get("next_steps", [])
        }

        # next_steps может быть строкой или списком
        if isinstance(result["next_steps"], str):
            result["next_steps"] = [
                step.strip() 
                for step in result["next_steps"].split("\n") 
                if step.strip()
            ]
        elif not isinstance(result["next_steps"], list):
            result["next_steps"] = []

        # product_requirements может быть строкой или списком
        if isinstance(result["product_requirements"], str):
            result["product_requirements"] = [
                req.strip() 
                for req in result["product_requirements"].split("\n") 
                if req.strip()
            ]
        elif not isinstance(result["product_requirements"], list):
            result["product_requirements"] = []

        # Дополнительная валидация полей
        for key in ["client_name", "topic", "main_request", "mood", "budget", "timeline"]:
            if not result[key]:
                if key in ("budget", "timeline"):
                    result[key] = "Не указано"
                else:
                    result[key] = "Не определено"

        return result

    def get_provider_info(self) -> Dict[str, Any]:
        """
        Получение информации о текущем провайдере.

        Returns:
            Информация о провайдере и модели
        """
        return self.provider.get_model_info()


class AIProcessorError(Exception):
    """Исключение для ошибок обработки ИИ."""
    pass


def process_dialog_with_ai(
    dialog_text: str, 
    provider: Optional[str] = None,
    config: Optional[Dict[str, Any]] = None
) -> dict:
    """
    Удобная функция для обработки диалога.

    Args:
        dialog_text: Текст транскрибации диалога
        provider: 'openai', 'anthropic' или 'ollama' (опционально)
        config: Дополнительная конфигурация

    Returns:
        Словарь с данными отчёта

    Raises:
        AIProcessorError: Если произошла ошибка обработки
    """
    processor = AIProcessor(provider=provider, config=config)
    return processor.process_dialog(dialog_text)


def list_ollama_models() -> list:
    """
    Получение списка доступных локальных моделей Ollama.

    Returns:
        Список моделей или пустой список при ошибке
    """
    try:
        provider = OllamaProvider()
        return provider.list_local_models()
    except Exception:
        return []
