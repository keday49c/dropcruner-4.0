"""
DropCruner 4.0 - Configuração de Logging
Sistema de logs estruturados com rotação e formatação profissional.
"""

import sys
from pathlib import Path
from loguru import logger

from config.settings import settings

# Diretório de logs
LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
LOG_DIR.mkdir(exist_ok=True)


def setup_logging():
    """Configura o sistema de logging do DropCruner 4.0."""
    # Remove handlers padrão
    logger.remove()

    # Formato estruturado para arquivos
    file_format = (
        "{time:YYYY-MM-DD HH:mm:ss.SSS} | {level:<8} | "
        "{name}:{function}:{line} | {extra[agent]:<25} | {message}"
    )

    # Formato colorido para console
    console_format = (
        "<green>{time:HH:mm:ss}</green> | <level>{level:<8}</level> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan> | "
        "<yellow>{extra[agent]}</yellow> | <level>{message}</level>"
    )

    # Handler de console
    logger.add(
        sys.stdout,
        format=console_format,
        level=settings.system.log_level,
        colorize=True,
        filter=lambda record: record["extra"].setdefault("agent", "system"),
    )

    # Handler de arquivo geral
    logger.add(
        LOG_DIR / "dropcruner_{time:YYYY-MM-DD}.log",
        format=file_format,
        level="DEBUG",
        rotation="1 day",
        retention="30 days",
        compression="gz",
        filter=lambda record: record["extra"].setdefault("agent", "system"),
    )

    # Handler de arquivo de erros
    logger.add(
        LOG_DIR / "errors_{time:YYYY-MM-DD}.log",
        format=file_format,
        level="ERROR",
        rotation="1 day",
        retention="90 days",
        compression="gz",
        filter=lambda record: record["extra"].setdefault("agent", "system"),
    )

    # Handler de transações financeiras
    logger.add(
        LOG_DIR / "transactions_{time:YYYY-MM-DD}.log",
        format=file_format,
        level="INFO",
        rotation="1 day",
        retention="365 days",
        compression="gz",
        filter=lambda record: record["extra"].get("agent") == "finance_controller",
    )

    return logger


def get_agent_logger(agent_name: str):
    """Retorna um logger contextualizado para um agente específico."""
    return logger.bind(agent=agent_name)
