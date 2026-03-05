"""
DropCruner 4.0 - Task Definitions
Definições de tarefas adicionais e fluxos especializados.

Inclui tarefas de manutenção, rebalanceamento e auditoria
que podem ser executadas independentemente do ciclo principal.
"""

from crewai import Task

from agents.portfolio_manager_agent import create_portfolio_manager_agent
from agents.finance_controller_agent import create_finance_controller_agent
from agents.black_swan_monitor_agent import create_black_swan_monitor_agent
from agents.pricing_arbitrage_agent import create_pricing_arbitrage_agent

from config.logging_config import get_agent_logger

logger = get_agent_logger("tasks")


def create_daily_rebalance_task() -> Task:
    """Cria tarefa de rebalanceamento diário do portfólio."""
    agent = create_portfolio_manager_agent()
    return Task(
        description=(
            "Execute o rebalanceamento diário do portfólio:\n\n"
            "1. Revise a performance de todos os produtos ativos.\n"
            "2. Identifique produtos com ROAS abaixo de 1.3 (stop-loss).\n"
            "3. Identifique produtos com margem abaixo de 12% (corte).\n"
            "4. Identifique produtos com performance excepcional para escalar.\n"
            "5. Realoque capital de produtos cortados para oportunidades.\n"
            "6. Gere relatório de rebalanceamento."
        ),
        expected_output=(
            "Relatório JSON de rebalanceamento com: actions_taken (stop, increase, maintain), "
            "capital_freed, capital_reallocated, portfolio_health_score."
        ),
        agent=agent,
    )


def create_daily_financial_report_task() -> Task:
    """Cria tarefa de relatório financeiro diário."""
    agent = create_finance_controller_agent()
    return Task(
        description=(
            "Gere o relatório financeiro diário completo:\n\n"
            "1. Verifique o saldo Stripe.\n"
            "2. Liste todas as transações das últimas 24 horas.\n"
            "3. Calcule receita, custos e lucro do dia.\n"
            "4. Compare com a média dos últimos 7 dias.\n"
            "5. Identifique tendências financeiras.\n"
            "6. Execute alocação de lucros se aplicável."
        ),
        expected_output=(
            "Relatório financeiro JSON com: daily_revenue, daily_costs, daily_profit, "
            "comparison_7d, stripe_balance, allocation_executed, trends."
        ),
        agent=agent,
    )


def create_health_check_task() -> Task:
    """Cria tarefa de verificação de saúde do sistema."""
    agent = create_black_swan_monitor_agent()
    return Task(
        description=(
            "Execute verificação completa de saúde do sistema:\n\n"
            "1. Teste conectividade com todas as APIs.\n"
            "2. Verifique status de todas as lojas.\n"
            "3. Analise métricas em busca de anomalias.\n"
            "4. Verifique integridade dos dados.\n"
            "5. Gere relatório de saúde com score 0-100."
        ),
        expected_output=(
            "Relatório de saúde JSON com: overall_score (0-100), api_status, "
            "store_status, anomalies, recommendations."
        ),
        agent=agent,
    )


def create_price_optimization_task() -> Task:
    """Cria tarefa de otimização de preços em massa."""
    agent = create_pricing_arbitrage_agent()
    return Task(
        description=(
            "Execute otimização de preços para todos os produtos ativos:\n\n"
            "1. Analise preços atuais de concorrentes para cada produto.\n"
            "2. Calcule o preço ótimo considerando margem e competitividade.\n"
            "3. Atualize preços no Shopify.\n"
            "4. Documente todas as mudanças de preço.\n"
            "5. Estime impacto na margem do portfólio."
        ),
        expected_output=(
            "Relatório de pricing JSON com: products_updated, avg_price_change, "
            "estimated_margin_impact, pricing_strategy_summary."
        ),
        agent=agent,
    )


# Mapa de tarefas disponíveis para execução sob demanda
AVAILABLE_TASKS = {
    "daily_rebalance": create_daily_rebalance_task,
    "daily_financial_report": create_daily_financial_report_task,
    "health_check": create_health_check_task,
    "price_optimization": create_price_optimization_task,
}
