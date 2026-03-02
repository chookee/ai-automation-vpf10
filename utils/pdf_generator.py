"""
PDF Generator module for creating reports from HTML templates.
Uses Jinja2 for templating and pdfkit (wkhtmltopdf) for PDF generation.

wkhtmltopdf отлично поддерживает кириллицу и современные CSS.

Установка wkhtmltopdf:
- Windows: https://wkhtmltopdf.org/downloads.html или winget install wkhtmltopdf
- Linux: sudo apt-get install wkhtmltopdf
- macOS: brew install wkhtmltopdf
"""

import logging
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional

from jinja2 import Environment, FileSystemLoader, select_autoescape

# Пробуем импортировать pdfkit
try:
    import pdfkit
    PDFKIT_AVAILABLE = True
except ImportError:
    PDFKIT_AVAILABLE = False
    pdfkit = None

logger = logging.getLogger(__name__)


# Пути к wkhtmltopdf для разных систем
WKHTMLTOPDF_PATHS = {
    'win32': [
        r"C:\Program Files\wkhtmltopdf\bin\wkhtmltopdf.exe",
        r"C:\Program Files (x86)\wkhtmltopdf\bin\wkhtmltopdf.exe",
    ],
    'darwin': [
        "/usr/local/bin/wkhtmltopdf",
        "/opt/homebrew/bin/wkhtmltopdf",
    ],
    'linux': [
        "/usr/bin/wkhtmltopdf",
        "/usr/local/bin/wkhtmltopdf",
    ],
}


def find_wkhtmltopdf() -> Optional[str]:
    """
    Поиск исполняемого файла wkhtmltopdf в системе.

    Returns:
        Путь к wkhtmltopdf или None, если не найден
    """
    platform = sys.platform
    
    # Проверяем стандартные пути для платформы
    for path in WKHTMLTOPDF_PATHS.get(platform, []):
        if os.path.exists(path):
            return path
    
    # Проверяем PATH
    import shutil
    wkhtmltopdf_path = shutil.which('wkhtmltopdf')
    if wkhtmltopdf_path:
        return wkhtmltopdf_path
    
    return None


class PDFGeneratorError(Exception):
    """Исключение для ошибок генерации PDF."""
    pass


class PDFGenerator:
    """Генерация PDF-отчётов из HTML-шаблонов с использованием pdfkit."""

    # Разрешённые символы в имени файла
    SAFE_FILENAME_PATTERN = re.compile(r'^[\w\-\s\.]+$')
    
    # Максимальная длина имени файла
    MAX_FILENAME_LENGTH = 255

    def __init__(
        self,
        templates_dir: str = "templates",
        output_dir: str = "reports",
        wkhtmltopdf_path: Optional[str] = None
    ):
        """
        Инициализация генератора.

        Args:
            templates_dir: Путь к папке с шаблонами
            output_dir: Путь к папке для сохранения отчётов
            wkhtmltopdf_path: Путь к wkhtmltopdf (опционально)

        Raises:
            PDFGeneratorError: Если pdfkit или wkhtmltopdf не найдены
        """
        if not PDFKIT_AVAILABLE:
            raise PDFGeneratorError(
                "Библиотека pdfkit не установлена. Выполните: pip install pdfkit"
            )
        
        # Поиск wkhtmltopdf
        self.wkhtmltopdf_path = wkhtmltopdf_path or find_wkhtmltopdf()
        
        if not self.wkhtmltopdf_path:
            raise PDFGeneratorError(
                "wkhtmltopdf не найден. Установите его:\n"
                "  Windows: winget install wkhtmltopdf\n"
                "  или скачайте с https://wkhtmltopdf.org/downloads.html\n"
                "  Linux: sudo apt-get install wkhtmltopdf\n"
                "  macOS: brew install wkhtmltopdf"
            )
        
        logger.info(f"wkhtmltopdf найден: {self.wkhtmltopdf_path}")
        
        self.templates_dir = Path(templates_dir).resolve()
        self.output_dir = Path(output_dir).resolve()
        
        # Проверка существования директории с шаблонами
        if not self.templates_dir.exists():
            raise PDFGeneratorError(f"Папка с шаблонами не найдена: {self.templates_dir}")
        
        # Создание выходной директории
        self.output_dir.mkdir(parents=True, exist_ok=True)

        self.jinja_env = Environment(
            loader=FileSystemLoader(str(self.templates_dir)),
            autoescape=select_autoescape(['html', 'xml'])
        )
        
        # Конфигурация pdfkit
        self.pdfkit_config = pdfkit.configuration(wkhtmltopdf=self.wkhtmltopdf_path)
        
        # Опции для pdfkit
        self.pdfkit_options = {
            'page-size': 'A4',
            'margin-top': '15mm',
            'margin-right': '15mm',
            'margin-bottom': '15mm',
            'margin-left': '15mm',
            'encoding': 'UTF-8',
            'enable-local-file-access': '',
            'quiet': '',
            'print-media-type': '',
        }

    def _sanitize_filename(self, filename: str) -> str:
        """
        Очистка имени файла от опасных символов.

        Args:
            filename: Исходное имя файла

        Returns:
            Безопасное имя файла
        """
        # Удаление опасных символов
        filename = os.path.basename(filename)  # Удаляем путь
        filename = filename.replace('\x00', '')  # Null-байты
        
        # Проверка на соответствие паттерну
        if not self.SAFE_FILENAME_PATTERN.match(filename):
            # Замена небезопасных символов на подчёркивание
            filename = re.sub(r'[^\w\-\s\.]', '_', filename)
        
        # Ограничение длины
        if len(filename) > self.MAX_FILENAME_LENGTH:
            name, ext = os.path.splitext(filename)
            filename = f"{name[:self.MAX_FILENAME_LENGTH-len(ext)]}{ext}"
        
        # Принудительное расширение .pdf
        if not filename.lower().endswith('.pdf'):
            filename += '.pdf'
        
        return filename

    def _validate_output_path(self, output_path: Path) -> None:
        """
        Проверка безопасности пути вывода.

        Args:
            output_path: Путь для проверки

        Raises:
            PDFGeneratorError: Если путь небезопасен
        """
        resolved = output_path.resolve()
        
        # Проверка, что путь внутри output_dir
        try:
            resolved.relative_to(self.output_dir)
        except ValueError:
            raise PDFGeneratorError(
                f"Небезопасный путь вывода: {output_path}. "
                f"Файл должен сохраняться в {self.output_dir}"
            )

    def generate_report(
        self,
        data: Dict[str, Any],
        template_name: str = "report_template.html",
        filename: Optional[str] = None
    ) -> str:
        """
        Генерация PDF-отчёта.

        Args:
            data: Данные для подстановки в шаблон
            template_name: Имя HTML-шаблона
            filename: Имя выходного файла (опционально)

        Returns:
            Полный путь к созданному PDF-файлу

        Raises:
            PDFGeneratorError: Если произошла ошибка генерации
        """
        # Валидация имени шаблона (защита от path traversal)
        if '..' in template_name or template_name.startswith('/'):
            raise PDFGeneratorError(f"Небезопасное имя шаблона: {template_name}")
        
        # Генерация имени файла, если не указано
        if filename is None:
            timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
            filename = f"report_{timestamp}.pdf"
        
        # Очистка имени файла
        safe_filename = self._sanitize_filename(filename)

        output_path = self.output_dir / safe_filename
        
        # Валидация пути
        self._validate_output_path(output_path)

        try:
            # Рендеринг HTML из шаблона
            html_content = self._render_template(template_name, data)

            # Конвертация HTML в PDF
            self._html_to_pdf(html_content, output_path)
            
            logger.info(f"PDF успешно создан: {output_path}")
            return str(output_path)
        except Exception as e:
            logger.error(f"Ошибка генерации PDF: {e}")
            raise PDFGeneratorError(f"Не удалось создать PDF: {e}")

    def _render_template(self, template_name: str, data: Dict[str, Any]) -> str:
        """
        Рендеринг HTML-шаблона с данными.

        Args:
            template_name: Имя шаблона
            data: Данные для подстановки

        Returns:
            Отрендеренный HTML

        Raises:
            PDFGeneratorError: Если шаблон не найден или ошибка рендеринга
        """
        try:
            template = self.jinja_env.get_template(template_name)
        except Exception as e:
            raise PDFGeneratorError(f"Шаблон не найден: {template_name}") from e

        # Санитизация входных данных (защита от XSS в данных от ИИ)
        safe_data = self._sanitize_data(data)

        # Добавление метаданных
        render_data = {
            **safe_data,
            "generated_at": datetime.now().strftime("%d.%m.%Y %H:%M"),
            "report_id": datetime.now().strftime("%Y%m%d%H%M%S")
        }

        try:
            return template.render(**render_data)
        except Exception as e:
            raise PDFGeneratorError(f"Ошибка рендеринга шаблона: {e}")

    def _sanitize_data(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Санитизация данных для защиты от XSS-атак.

        Args:
            data: Исходные данные

        Returns:
            Очищенные данные
        """
        from html import escape
        
        sanitized = {}
        for key, value in data.items():
            if isinstance(value, str):
                # Экранирование HTML-символов
                sanitized[key] = escape(value, quote=True)
            elif isinstance(value, list):
                # Обработка списков (next_steps)
                sanitized[key] = [
                    escape(str(item), quote=True) if isinstance(item, str) else str(item)
                    for item in value
                ]
            else:
                sanitized[key] = value
        return sanitized

    def _html_to_pdf(self, html_content: str, output_path: Path) -> None:
        """
        Конвертация HTML-строки в PDF-файл с использованием pdfkit.

        Args:
            html_content: HTML-контент
            output_path: Путь для сохранения PDF

        Raises:
            PDFGeneratorError: Если конвертация не удалась
        """
        try:
            # Конвертация из HTML-строки в PDF
            pdfkit.from_string(
                html_content,
                str(output_path),
                configuration=self.pdfkit_config,
                options=self.pdfkit_options
            )

            # Проверка, что файл создан и не пуст
            if not output_path.exists():
                raise PDFGeneratorError("PDF файл не был создан")
            
            if output_path.stat().st_size == 0:
                raise PDFGeneratorError("PDF файл пуст")
                
            logger.info(f"PDF создан: {output_path} ({output_path.stat().st_size} байт)")

        except IOError as e:
            raise PDFGeneratorError(f"Ошибка записи файла: {e}")
        except Exception as e:
            if isinstance(e, PDFGeneratorError):
                raise
            raise PDFGeneratorError(f"Ошибка конвертации PDF: {e}")


def generate_pdf_report(
    data: Dict[str, Any],
    template_name: str = "report_template.html",
    filename: Optional[str] = None,
    templates_dir: str = "templates",
    output_dir: str = "reports",
    wkhtmltopdf_path: Optional[str] = None
) -> str:
    """
    Удобная функция для генерации PDF-отчёта.

    Args:
        data: Данные для отчёта
        template_name: Имя шаблона
        filename: Имя файла (опционально)
        templates_dir: Путь к шаблонам
        output_dir: Путь для вывода
        wkhtmltopdf_path: Путь к wkhtmltopdf (опционально)

    Returns:
        Путь к созданному файлу
    """
    generator = PDFGenerator(
        templates_dir=templates_dir, 
        output_dir=output_dir,
        wkhtmltopdf_path=wkhtmltopdf_path
    )
    return generator.generate_report(data, template_name, filename)
