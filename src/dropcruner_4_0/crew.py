"""
DropCruner 4.0 - Crew Configuration (CrewAI Standard Format)
Configuração e orquestração da Crew de agentes usando @CrewBase decorator.
"""

from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew, task
from crewai.agents.agent_builder.base_agent import BaseAgent
from typing import List

# Ferramentas reais (antes os agentes de deploy não tinham ferramenta
# nenhuma — só conversavam). Os pacotes agents/core/config/infrastructure
# vivem na raiz do repositório, fora de src/.
import sys
from pathlib import Path

for _candidate in (Path(__file__).resolve().parents[2], Path.cwd()):
    if (_candidate / "agents").is_dir() and str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))

from agents.alpha_hunter_agent import (
    search_trending_products, analyze_google_shopping,
    get_search_volume, search_news,
)
from agents.risk_quant_agent import (
    calculate_product_alpha_score, assess_market_saturation,
    evaluate_logistics_risk,
)
from agents.portfolio_manager_agent import allocate_capital, rebalance_portfolio
from agents.store_deployment_agent import (
    create_shopify_product, update_shopify_product,
    list_shopify_products, generate_product_description,
)
from agents.pricing_arbitrage_agent import (
    analyze_competitor_prices, calculate_optimal_price, update_product_price,
)
from agents.conversion_optimization_agent import (
    analyze_conversion_metrics, optimize_product_listing, apply_seo_optimization,
)
from agents.finance_controller_agent import (
    get_stripe_balance, list_recent_transactions,
    generate_pnl_report, allocate_profits,
)
from agents.black_swan_monitor_agent import (
    check_system_health, detect_anomalies, check_store_status,
    trigger_contingency,
)

AGENT_TOOLS = {
    "alpha_hunter": [search_trending_products, analyze_google_shopping,
                     get_search_volume, search_news],
    "risk_quant": [calculate_product_alpha_score, assess_market_saturation,
                   evaluate_logistics_risk],
    "portfolio_manager": [allocate_capital, rebalance_portfolio],
    "store_deployment": [create_shopify_product, update_shopify_product,
                         list_shopify_products, generate_product_description],
    "pricing_arbitrage": [analyze_competitor_prices, calculate_optimal_price,
                          update_product_price],
    "conversion_optimization": [analyze_conversion_metrics,
                                optimize_product_listing, apply_seo_optimization],
    "finance_controller": [get_stripe_balance, list_recent_transactions,
                           generate_pnl_report, allocate_profits],
    "black_swan_monitor": [check_system_health, detect_anomalies,
                           check_store_status, trigger_contingency],
}


@CrewBase
class DropcrunerCrew:
    """DropCruner 4.0 - E-Commerce Quant Hedge Fund Autônomo"""

    agents: List[BaseAgent]
    tasks: List[Task]

    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    # =============================================
    # Agents
    # =============================================

    @agent
    def alpha_hunter(self) -> Agent:
        return Agent(
            config=self.agents_config["alpha_hunter"],  # type: ignore[index]
            tools=AGENT_TOOLS["alpha_hunter"],
            verbose=True,
        )

    @agent
    def risk_quant(self) -> Agent:
        return Agent(
            config=self.agents_config["risk_quant"],  # type: ignore[index]
            tools=AGENT_TOOLS["risk_quant"],
            verbose=True,
        )

    @agent
    def portfolio_manager(self) -> Agent:
        return Agent(
            config=self.agents_config["portfolio_manager"],  # type: ignore[index]
            tools=AGENT_TOOLS["portfolio_manager"],
            verbose=True,
        )

    @agent
    def store_deployment(self) -> Agent:
        return Agent(
            config=self.agents_config["store_deployment"],  # type: ignore[index]
            tools=AGENT_TOOLS["store_deployment"],
            verbose=True,
        )

    @agent
    def pricing_arbitrage(self) -> Agent:
        return Agent(
            config=self.agents_config["pricing_arbitrage"],  # type: ignore[index]
            tools=AGENT_TOOLS["pricing_arbitrage"],
            verbose=True,
        )

    @agent
    def conversion_optimization(self) -> Agent:
        return Agent(
            config=self.agents_config["conversion_optimization"],  # type: ignore[index]
            tools=AGENT_TOOLS["conversion_optimization"],
            verbose=True,
        )

    @agent
    def finance_controller(self) -> Agent:
        return Agent(
            config=self.agents_config["finance_controller"],  # type: ignore[index]
            tools=AGENT_TOOLS["finance_controller"],
            verbose=True,
        )

    @agent
    def black_swan_monitor(self) -> Agent:
        return Agent(
            config=self.agents_config["black_swan_monitor"],  # type: ignore[index]
            tools=AGENT_TOOLS["black_swan_monitor"],
            verbose=True,
        )

    # =============================================
    # Tasks
    # =============================================

    @task
    def alpha_hunt_task(self) -> Task:
        return Task(
            config=self.tasks_config["alpha_hunt_task"],  # type: ignore[index]
        )

    @task
    def risk_analysis_task(self) -> Task:
        return Task(
            config=self.tasks_config["risk_analysis_task"],  # type: ignore[index]
        )

    @task
    def portfolio_allocation_task(self) -> Task:
        return Task(
            config=self.tasks_config["portfolio_allocation_task"],  # type: ignore[index]
        )

    @task
    def store_deployment_task(self) -> Task:
        return Task(
            config=self.tasks_config["store_deployment_task"],  # type: ignore[index]
        )

    @task
    def pricing_optimization_task(self) -> Task:
        return Task(
            config=self.tasks_config["pricing_optimization_task"],  # type: ignore[index]
        )

    @task
    def conversion_optimization_task(self) -> Task:
        return Task(
            config=self.tasks_config["conversion_optimization_task"],  # type: ignore[index]
        )

    @task
    def finance_control_task(self) -> Task:
        return Task(
            config=self.tasks_config["finance_control_task"],  # type: ignore[index]
        )

    @task
    def system_monitoring_task(self) -> Task:
        return Task(
            config=self.tasks_config["system_monitoring_task"],  # type: ignore[index]
        )

    # =============================================
    # Crew
    # =============================================

    @crew
    def crew(self) -> Crew:
        """Creates the DropCruner 4.0 crew"""
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )
