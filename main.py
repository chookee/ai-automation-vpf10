"""
AI Client Report Generator
Основной модуль для генерации PDF-отчётов по диалогам с клиентами.

Использование:
    python main.py --file dialog.txt
    python main.py --text "Текст диалога..."
    python main.py --interactive
"""

import argparse
import logging
import sys
import io
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

from utils.ai_processor import AIProcessorError, process_dialog_with_ai, list_ollama_models
from utils.pdf_generator import PDFGeneratorError, generate_pdf_report


# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler()]
)
logger = logging.getLogger(__name__)

# Установка UTF-8 кодировки для Windows
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

load_dotenv()


def read_dialog_from_file(file_path: str) -> str:
    """
    Чтение транскрибации диалога из файла.

    Args:
        file_path: Путь к текстовому файлу

    Returns:
        Текст транскрибации

    Raises:
        FileNotFoundError: Если файл не найден
        ValueError: Если файл слишком большой
    """
    path = Path(file_path)
    
    if not path.exists():
        raise FileNotFoundError(f"Файл не найден: {file_path}")
    
    if not path.is_file():
        raise ValueError(f"Путь не является файлом: {file_path}")
    
    # Проверка размера файла (максимум 1MB)
    max_size = 1024 * 1024  # 1 MB
    if path.stat().st_size > max_size:
        raise ValueError(f"Файл слишком большой (максимум 1MB): {file_path}")
    
    try:
        with open(path, 'r', encoding='utf-8') as f:
            content = f.read().strip()
        
        if not content:
            raise ValueError("Файл пуст")
            
        return content
    except UnicodeDecodeError as e:
        raise ValueError(f"Ошибка кодировки файла (требуется UTF-8): {e}")


def create_report(
    dialog_text: str,
    provider: Optional[str] = None,
    output_filename: Optional[str] = None
) -> str:
    """
    Полный цикл создания отчёта: обработка ИИ + генерация PDF.

    Args:
        dialog_text: Текст транскрибации диалога
        provider: 'openai' или 'anthropic' (опционально)
        output_filename: Имя выходного файла (опционально)

    Returns:
        Путь к созданному PDF-файлу

    Raises:
        AIProcessorError: Если ошибка обработки ИИ
        PDFGeneratorError: Если ошибка генерации PDF
    """
    logger.info("Обработка диалога с помощью ИИ...")
    
    try:
        report_data = process_dialog_with_ai(dialog_text, provider=provider)
        logger.info(f"Данные получены: клиент={report_data.get('client_name', 'N/A')}")
    except AIProcessorError as e:
        logger.error(f"Ошибка ИИ-обработки: {e}")
        raise

    logger.info("Генерация PDF-отчёта...")
    
    try:
        pdf_path = generate_pdf_report(report_data, filename=output_filename)
        logger.info(f"PDF создан: {pdf_path}")
    except PDFGeneratorError as e:
        logger.error(f"Ошибка генерации PDF: {e}")
        raise

    return pdf_path


def interactive_mode(provider: Optional[str] = None) -> None:
    """
    Интерактивный режим ввода диалога.

    Args:
        provider: 'openai' или 'anthropic' (опционально)
    """
    print("=" * 60)
    print("AI Client Report Generator - Интерактивный режим")
    print("=" * 60)
    print("\nВведите текст транскрибации диалога.")
    print("Для завершения ввода введите пустую строку или нажмите Ctrl+D/Ctrl+Z.\n")

    lines = []
    try:
        while True:
            line = input()
            if not line.strip():
                break
            lines.append(line)
    except EOFError:
        pass

    dialog_text = "\n".join(lines).strip()

    if not dialog_text:
        print("Диалог не введён. Завершение программы.")
        return

    try:
        pdf_path = create_report(dialog_text, provider=provider)
        print("\n" + "=" * 60)
        print(f"Отчёт успешно создан: {pdf_path}")
        print("=" * 60)
    except (AIProcessorError, PDFGeneratorError) as e:
        print(f"\nОшибка при создании отчёта: {e}")
        sys.exit(1)
    except Exception as e:
        logger.exception("Неожиданная ошибка в интерактивном режиме")
        print(f"\nНеожиданная ошибка: {e}")
        sys.exit(1)


def main():
    """Точка входа в приложение."""
    parser = argparse.ArgumentParser(
        description="AI Client Report Generator - Генерация PDF-отчётов по диалогам с клиентами",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Примеры использования:
  python main.py --file dialog.txt
  python main.py --text "Клиент: Здравствуйте. Менеджер: Добрый день..."
  python main.py --interactive
  python main.py --file dialog.txt --provider anthropic
  python main.py --file dialog.txt --output my_report.pdf
        """
    )

    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--file", "-f",
        help="Путь к файлу с транскрибацией диалога"
    )
    group.add_argument(
        "--text", "-t",
        help="Текст транскрибации диалога (в кавычках)"
    )
    group.add_argument(
        "--interactive", "-i",
        action="store_true",
        help="Интерактивный режим ввода"
    )

    parser.add_argument(
        "--provider", "-p",
        choices=["openai", "anthropic", "ollama", "genapi"],
        help="Провайдер ИИ (по умолчанию из .env). Ollama — локальные модели, GenAPI — российский API"
    )
    parser.add_argument(
        "--output", "-o",
        help="Имя выходного PDF-файла"
    )
    parser.add_argument(
        "--list-models",
        action="store_true",
        help="Показать список локальных моделей Ollama"
    )

    args = parser.parse_args()

    # Обработка --list-models
    if args.list_models:
        print("\nДоступные локальные модели Ollama:")
        print("-" * 40)
        models = list_ollama_models()
        if models:
            for model in models:
                print(f"  • {model}")
        else:
            print("  Нет установленных моделей или Ollama не запущен.")
            print("\nУстановите Ollama: https://ollama.com/download")
            print("Запустите: ollama serve")
            print("Установите модель: ollama pull llama3.2")
        sys.exit(0)

    try:
        if args.interactive:
            interactive_mode(provider=args.provider)
        elif args.file:
            dialog_text = read_dialog_from_file(args.file)
            pdf_path = create_report(
                dialog_text,
                provider=args.provider,
                output_filename=args.output
            )
            print(f"Отчёт успешно создан: {pdf_path}")
        elif args.text:
            pdf_path = create_report(
                args.text,
                provider=args.provider,
                output_filename=args.output
            )
            print(f"Отчёт успешно создан: {pdf_path}")

    except FileNotFoundError as e:
        logger.error(f"Файл не найден: {e}")
        print(f"Ошибка: {e}")
        sys.exit(1)
    except ValueError as e:
        logger.error(f"Ошибка валидации: {e}")
        print(f"Ошибка: {e}")
        sys.exit(1)
    except AIProcessorError as e:
        logger.error(f"Ошибка ИИ-обработки: {e}")
        print(f"Ошибка ИИ-обработки: {e}")
        print("\nСовет: Убедитесь, что API-ключ в .env корректен и есть баланс.")
        sys.exit(1)
    except PDFGeneratorError as e:
        logger.error(f"Ошибка генерации PDF: {e}")
        print(f"Ошибка генерации PDF: {e}")
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nОперация отменена пользователем.")
        sys.exit(130)
    except Exception as e:
        logger.exception("Неожиданная ошибка")
        print(f"Неожиданная ошибка: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
