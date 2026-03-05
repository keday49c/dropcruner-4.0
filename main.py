"""
DropCruner 4.0 - Main Entry Point
Ponto de entrada principal do sistema de automação de dropshipping.

Executa o ciclo completo da Crew ou tarefas específicas sob demanda.

Uso:
    python main.py                          # Ciclo completo
    python main.py --task health_check      # Tarefa específica
    python main.py --phase alpha_hunt       # Fase específica
    python main.py --schedule               # Modo agendado (loop contínuo)
"""

import argparse
import json
import sys
import time
from datetime import datetime

from config.settings import settings
from config.logging_config import setup_logging, get_agent_logger
from crew.crew_config import DropCrunerCrew
from crew.tasks import AVAILABLE_TASKS

logger = get_agent_logger("main")


def print_banner():
    """Exibe o banner do DropCruner 4.0."""
    banner = """
╔══════════════════════════════════════════════════════════════╗
║                                                              ║
║     ██████╗ ██████╗  ██████╗ ██████╗  ██████╗██████╗        ║
║     ██╔══██╗██╔══██╗██╔═══██╗██╔══██╗██╔════╝██╔══██╗       ║
║     ██║  ██║██████╔╝██║   ██║██████╔╝██║     ██████╔╝       ║
║     ██║  ██║██╔══██╗██║   ██║██╔═══╝ ██║     ██╔══██╗       ║
║     ██████╔╝██║  ██║╚██████╔╝██║     ╚██████╗██║  ██║       ║
║     ╚═════╝ ╚═╝  ╚═╝ ╚═════╝ ╚═╝      ╚═════╝╚═╝  ╚═╝       ║
║                                                              ║
║              DropCruner 4.0 - Quant Hedge Fund               ║
║           Autonomous E-commerce Automation System            ║
║                                                              ║
╚══════════════════════════════════════════════════════════════╝
    """
    print(banner)


def validate_environment() -> bool:
    """Valida que todas as configurações necessárias estão presentes."""
    issues = []

    if not settings.shopify.access_token:
        issues.append("SHOPIFY_ACCESS_TOKEN não configurado")
    if not settings.shopify.store_url:
        issues.append("SHOPIFY_STORE_URL não configurado")
    if not settings.stripe.secret_key:
        issues.append("STRIPE_SECRET_KEY não configurado")
    if not settings.serpapi.api_key:
        issues.append("SERPAPI_API_KEY não configurado")

    if issues:
        logger.warning("Problemas de configuração detectados:")
        for issue in issues:
            logger.warning(f"  - {issue}")
        return False

    logger.info("Ambiente validado com sucesso")
    return True


def test_connections() -> dict:
    """Testa conexões com todas as APIs."""
    results = {}

    # Teste Stripe
    try:
        from infrastructure.stripe_api import StripeClient
        client = StripeClient()
        results["stripe"] = client.test_connection()
    except Exception as e:
        results["stripe"] = False
        logger.error(f"Stripe: {e}")

    # Teste Shopify
    try:
        from infrastructure.shopify_api import ShopifyClient
        client = ShopifyClient()
        shop = client.get_shop_info()
        results["shopify"] = bool(shop.get("name"))
    except Exception as e:
        results["shopify"] = False
        logger.error(f"Shopify: {e}")

    # Teste SERPAPI
    try:
        from infrastructure.serpapi_client import SerpAPIClient
        client = SerpAPIClient()
        results["serpapi"] = client.test_connection()
    except Exception as e:
        results["serpapi"] = False
        logger.error(f"SERPAPI: {e}")

    return results


def run_full_cycle():
    """Executa o ciclo completo da Crew."""
    logger.info("Iniciando ciclo completo DropCruner 4.0")
    start_time = datetime.utcnow()

    crew = DropCrunerCrew()
    crew.setup()
    result = crew.run()

    elapsed = (datetime.utcnow() - start_time).total_seconds()
    logger.info(f"Ciclo completo finalizado em {elapsed:.1f}s")

    return result


def run_specific_task(task_name: str):
    """Executa uma tarefa específica."""
    if task_name not in AVAILABLE_TASKS:
        logger.error(f"Tarefa '{task_name}' não encontrada")
        logger.info(f"Tarefas disponíveis: {', '.join(AVAILABLE_TASKS.keys())}")
        return {"error": f"Tarefa '{task_name}' não encontrada"}

    logger.info(f"Executando tarefa: {task_name}")
    from crewai import Crew, Process

    task_creator = AVAILABLE_TASKS[task_name]
    task = task_creator()

    mini_crew = Crew(
        agents=[task.agent],
        tasks=[task],
        process=Process.sequential,
        verbose=True,
    )

    result = mini_crew.kickoff()
    return {"status": "success", "task": task_name, "result": str(result)}


def run_specific_phase(phase_name: str):
    """Executa uma fase específica da Crew."""
    crew = DropCrunerCrew()
    crew.setup()
    return crew.run_specific_phase(phase_name)


def run_scheduled_mode(interval_hours: int = 6):
    """Executa em modo agendado (loop contínuo)."""
    logger.info(f"Modo agendado ativado. Intervalo: {interval_hours}h")

    cycle_count = 0
    while True:
        cycle_count += 1
        logger.info(f"=== CICLO #{cycle_count} ===")

        try:
            result = run_full_cycle()
            logger.info(f"Ciclo #{cycle_count} resultado: {result.get('status')}")
        except Exception as e:
            logger.error(f"Erro no ciclo #{cycle_count}: {e}")

        logger.info(f"Próximo ciclo em {interval_hours} horas...")
        time.sleep(interval_hours * 3600)


def main():
    """Função principal."""
    parser = argparse.ArgumentParser(
        description="DropCruner 4.0 - Autonomous E-commerce Quant System"
    )
    parser.add_argument(
        "--task",
        type=str,
        help=f"Executar tarefa específica: {', '.join(AVAILABLE_TASKS.keys())}",
    )
    parser.add_argument(
        "--phase",
        type=str,
        help="Executar fase específica da Crew",
    )
    parser.add_argument(
        "--schedule",
        action="store_true",
        help="Executar em modo agendado (loop contínuo)",
    )
    parser.add_argument(
        "--interval",
        type=int,
        default=6,
        help="Intervalo em horas para modo agendado (padrão: 6)",
    )
    parser.add_argument(
        "--test",
        action="store_true",
        help="Testar conexões com APIs",
    )
    parser.add_argument(
        "--validate",
        action="store_true",
        help="Validar configuração do ambiente",
    )

    args = parser.parse_args()

    # Setup
    setup_logging()
    print_banner()

    # Validação
    if args.validate:
        valid = validate_environment()
        sys.exit(0 if valid else 1)

    # Teste de conexões
    if args.test:
        results = test_connections()
        print(json.dumps(results, indent=2))
        all_ok = all(results.values())
        sys.exit(0 if all_ok else 1)

    # Execução
    if args.task:
        result = run_specific_task(args.task)
    elif args.phase:
        result = run_specific_phase(args.phase)
    elif args.schedule:
        run_scheduled_mode(args.interval)
        return  # Nunca chega aqui (loop infinito)
    else:
        result = run_full_cycle()

    # Output
    print("\n" + "=" * 60)
    print("RESULTADO:")
    print("=" * 60)
    print(json.dumps(result, indent=2, default=str))


if __name__ == "__main__":
    main()
