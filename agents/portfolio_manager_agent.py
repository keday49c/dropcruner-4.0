"""
DropCruner 4.0 - Portfolio Manager Agent
Agente responsável por alocar capital entre produtos aprovados.

Utiliza Kelly Criterion e princípios de Markowitz para otimizar
a distribuição de capital e maximizar retorno ajustado ao risco.
"""

from crewai import Agent, Task
from crewai.tools import tool
import json

from config.logging_config import get_agent_logger

logger = get_agent_logger("portfolio_manager")


@tool("allocate_capital")
def allocate_capital(portfolio_data: str) -> str:
    """
    Aloca capital entre produtos aprovados usando Kelly Criterion.
    Recebe JSON com: products (lista com pas_score e margin_potential),
    total_capital disponível.
    """
    from core.portfolio_engine import PortfolioEngine
    from core.alpha_engine import (
        AlphaEngine, ProductCandidate, TrendData, PASResult,
        SaturationMetrics, LogisticsMetrics, ProductTier,
    )

    try:
        data = json.loads(portfolio_data)
        total_capital = float(data.get("total_capital", 1000))
        products = data.get("products", [])

        engine = PortfolioEngine(initial_capital=total_capital)
        alpha = AlphaEngine()

        pas_results = []
        for p in products:
            trend = TrendData(
                keyword=p.get("keyword", ""),
                search_volume=float(p.get("search_volume", 0)),
                trend_velocity=float(p.get("trend_velocity", 0)),
                competition_level=50,
                cpc_estimate=0,
            )
            candidate = ProductCandidate(
                name=p["name"],
                keyword=p.get("keyword", ""),
                niche=p.get("niche", "general"),
                trend_data=trend,
                estimated_cost=float(p.get("estimated_cost", 0)),
                estimated_sell_price=float(p.get("estimated_sell_price", 0)),
            )
            saturation = SaturationMetrics(
                competitor_count=int(p.get("competitor_count", 50)),
                avg_competitor_price=float(p.get("avg_price", 0)),
                market_saturation_index=float(p.get("saturation_index", 0.5)),
                ad_density=5,
            )
            logistics = LogisticsMetrics(
                shipping_time_days=14,
                shipping_cost=5,
                supplier_reliability_score=70,
                return_rate_estimate=3,
            )
            result = alpha.calculate_pas(candidate, saturation, logistics)
            pas_results.append(result)

        positions = engine.allocate_capital(pas_results)

        output = []
        for pos in positions:
            output.append({
                "product_name": pos.product_name,
                "allocated_capital": pos.allocated_capital,
                "allocation_percent": pos.allocation_percent,
                "target_roas": pos.target_roas,
                "pas_score": pos.pas_result.pas_score,
                "tier": pos.pas_result.tier.value,
            })

        return json.dumps({
            "total_capital": total_capital,
            "allocated": sum(p.allocated_capital for p in positions),
            "remaining": engine.available_capital,
            "positions": output,
        }, indent=2)

    except Exception as e:
        logger.error(f"Erro na alocação de capital: {e}")
        return json.dumps({"error": str(e)})


@tool("rebalance_portfolio")
def rebalance_portfolio(current_positions: str) -> str:
    """
    Rebalanceia o portfólio baseado em performance atual.
    Remove produtos com ROAS abaixo do stop-loss ou margem insuficiente.
    """
    try:
        data = json.loads(current_positions)
        actions = {"stop": [], "maintain": [], "increase": []}

        for pos in data.get("positions", []):
            roas = float(pos.get("current_roas", 0))
            margin = float(pos.get("current_margin", 0))
            name = pos.get("name", "Unknown")

            if roas < 1.3 and pos.get("units_sold", 0) > 0:
                actions["stop"].append({
                    "name": name,
                    "reason": f"ROAS ({roas:.2f}) abaixo do stop-loss (1.3)",
                    "freed_capital": pos.get("remaining_capital", 0),
                })
            elif margin < 12 and pos.get("units_sold", 0) > 0:
                actions["stop"].append({
                    "name": name,
                    "reason": f"Margem ({margin:.1f}%) abaixo do mínimo (12%)",
                    "freed_capital": pos.get("remaining_capital", 0),
                })
            elif roas > 2.5:
                actions["increase"].append({
                    "name": name,
                    "reason": f"ROAS excelente ({roas:.2f}), aumentar alocação",
                })
            else:
                actions["maintain"].append({"name": name})

        return json.dumps(actions, indent=2)

    except Exception as e:
        logger.error(f"Erro no rebalanceamento: {e}")
        return json.dumps({"error": str(e)})


def create_portfolio_manager_agent() -> Agent:
    """Cria e retorna o Portfolio Manager Agent configurado."""
    return Agent(
        role="Portfolio Manager - Gestor de Portfólio de Produtos",
        goal=(
            "Otimizar a alocação de capital entre produtos aprovados para maximizar "
            "o retorno ajustado ao risco. Aplicar Kelly Criterion para dimensionamento "
            "de posições e princípios de Markowitz para diversificação. Garantir que "
            "nenhum produto receba mais de 25% do capital total."
        ),
        backstory=(
            "Você é um portfolio manager com experiência em gestão de fundos de "
            "investimento. Sua abordagem combina análise quantitativa rigorosa com "
            "gestão de risco conservadora. Você trata cada produto como um ativo "
            "financeiro e aplica as mesmas disciplinas de um fundo institucional: "
            "diversificação, dimensionamento de posição, rebalanceamento periódico "
            "e stop-loss automático. Seu objetivo é maximizar o Sharpe Ratio do "
            "portfólio de produtos, não apenas o retorno bruto."
        ),
        tools=[allocate_capital, rebalance_portfolio],
        verbose=True,
        allow_delegation=False,
        max_iter=10,
    )


def create_portfolio_manager_task(agent: Agent, context_tasks: list = None) -> Task:
    """Cria a tarefa principal do Portfolio Manager Agent."""
    return Task(
        description=(
            "Com base nos produtos aprovados pelo Risk Quant Agent e seus PAS scores, "
            "execute a alocação de capital otimizada:\n\n"
            "1. Receba a lista de produtos com PAS > 50 (tiers aggressive e test).\n"
            "2. Aplique Kelly Criterion (half-Kelly) para dimensionar cada posição.\n"
            "3. Garanta diversificação entre nichos diferentes.\n"
            "4. Limite cada posição a no máximo 25% do capital total.\n"
            "5. Defina ROAS target para cada posição baseado no tier.\n"
            "6. Gere o portfólio final com alocações detalhadas.\n"
            "7. Prepare instruções de deploy para o Store Deployment Agent."
        ),
        expected_output=(
            "Portfólio JSON com: total_capital, positions (cada uma com product_name, "
            "allocated_capital, allocation_percent, target_roas, tier, deploy_priority), "
            "e resumo de diversificação por nicho."
        ),
        agent=agent,
        context=context_tasks or [],
    )
