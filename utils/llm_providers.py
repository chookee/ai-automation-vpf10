"""
Базовые классы для LLM-провайдеров.
Реализация принципа Dependency Inversion из чистой архитектуры.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)


class LLMProviderError(Exception):
    """Базовое исключение для ошибок LLM-провайдера."""
    pass


class LLMProvider(ABC):
    """
    Абстрактный базовый класс для всех LLM-провайдеров.
    
    Определяет контракт, который должны реализовывать все провайдеры.
    """

    # Название провайдера для логирования
    provider_name: str = "base"
    
    # Модель по умолчанию
    default_model: str = "unknown"

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        """
        Инициализация провайдера.

        Args:
            config: Конфигурация провайдера (ключи, URL, настройки)
        """
        self.config = config or {}
        self._validate_config()
        self._init_client()

    @abstractmethod
    def _validate_config(self) -> None:
        """
        Валидация конфигурации провайдера.

        Raises:
            LLMProviderError: Если конфигурация невалидна
        """
        pass

    @abstractmethod
    def _init_client(self) -> None:
        """
        Инициализация клиента провайдера.

        Raises:
            LLMProviderError: Если клиент не удалось инициализировать
        """
        pass

    @abstractmethod
    def generate(self, prompt: str) -> str:
        """
        Генерация ответа от LLM.

        Args:
            prompt: Текст промпта

        Returns:
            Текст ответа от модели

        Raises:
            LLMProviderError: Если произошла ошибка при генерации
        """
        pass

    def get_model_info(self) -> Dict[str, str]:
        """
        Получение информации о модели.

        Returns:
            Словарь с информацией о модели
        """
        return {
            "provider": self.provider_name,
            "model": self.default_model
        }
