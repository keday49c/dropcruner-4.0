"""
DropCruner 4.0 - Agentes CrewAI
8 agentes especializados para automação de dropshipping.
"""

from agents.alpha_hunter_agent import create_alpha_hunter_agent, create_alpha_hunter_task
from agents.risk_quant_agent import create_risk_quant_agent, create_risk_quant_task
from agents.portfolio_manager_agent import create_portfolio_manager_agent, create_portfolio_manager_task
from agents.store_deployment_agent import create_store_deployment_agent, create_store_deployment_task
from agents.pricing_arbitrage_agent import create_pricing_arbitrage_agent, create_pricing_arbitrage_task
from agents.conversion_optimization_agent import create_conversion_optimization_agent, create_conversion_optimization_task
from agents.finance_controller_agent import create_finance_controller_agent, create_finance_controller_task
from agents.black_swan_monitor_agent import create_black_swan_monitor_agent, create_black_swan_monitor_task

__all__ = [
    "create_alpha_hunter_agent", "create_alpha_hunter_task",
    "create_risk_quant_agent", "create_risk_quant_task",
    "create_portfolio_manager_agent", "create_portfolio_manager_task",
    "create_store_deployment_agent", "create_store_deployment_task",
    "create_pricing_arbitrage_agent", "create_pricing_arbitrage_task",
    "create_conversion_optimization_agent", "create_conversion_optimization_task",
    "create_finance_controller_agent", "create_finance_controller_task",
    "create_black_swan_monitor_agent", "create_black_swan_monitor_task",
]
