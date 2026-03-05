"""
DropCruner 4.0 - Risk Quant Agent
Agente responsável por avaliar risco e calcular o Product Alpha Score (PAS).

Recebe produtos candidatos do Alpha Hunter e aplica o modelo quantitativo
para classificar cada produto em tiers de investimento.
"""

from crewai import Agent, Task
from crewai.tools import tool
from typing import Any
import json

from config.logging_config import get_agent_logger

logger = get_agent_logger("risk_quant")


@tool("calculate_product_alpha_score")
def calculate_product_alpha_score(product_data: str) -> str:
    """
    Calcula o Product Alpha Score (PAS) para um produto.
    Recebe JSON com: trend_velocity, search_volume, margin_potential,
    saturation_index, logistics_risk.
    Retorna PAS score e classificação (aggressive/test/discard).
    """
    from core.alpha_engine import (
        AlphaEngine, ProductCandidate, TrendData,
        SaturationMetrics, LogisticsMetrics,
    )

    try:
        data = json.loads(product_data)
        engine = AlphaEngine()

        trend = TrendData(
            keyword=data.get("keyword", ""),
            search_volume=float(data.get("search_volume", 0)),
            trend_velocity=float(data.get("trend_velocity", 0)),
            competition_level=float(data.get("competition_level", 50)),
            cpc_estimate=float(data.get("cpc_estimate", 0)),
        )

        product = ProductCandidate(
            name=data.get("name", "Unknown"),
            keyword=data.get("keyword", ""),
            niche=data.get("niche", "general"),
            trend_data=trend,
            estimated_cost=float(data.get("estimated_cost", 0)),
            estimated_sell_price=float(data.get("estimated_sell_price", 0)),
        )

        saturation = SaturationMetrics(
            competitor_count=int(data.get("competitor_count", 50)),
            avg_competitor_price=float(data.get("avg_competitor_price", 0)),
            market_saturation_index=float(data.get("saturation_index", 0.5)),
            ad_density=float(data.get("ad_density", 5)),
        )

        logistics = LogisticsMetrics(
            shipping_time_days=int(data.get("shipping_days", 14)),
            shipping_cost=float(data.get("shipping_cost", 5)),
            supplier_reliability_score=float(data.get("supplier_reliability", 70)),
            return_rate_estimate=float(data.get("return_rate", 3)),
        )

        result = engine.calculate_pas(product, saturation, logistics)

        return json.dumps({
            "product_name": result.product.name,
            "pas_score": result.pas_score,
            "tier": result.tier.value,
            "components": {
                "trend_velocity": result.trend_velocity_component,
                "search_volume": result.search_volume_component,
                "margin": result.margin_component,
                "saturation": result.saturation_component,
                "logistics_risk": result.logistics_risk_component,
            },
            "margin_potential": product.margin_potential,
        }, indent=2)

    except Exception as e:
        logger.error(f"Erro no cálculo PAS: {e}")
        return json.dumps({"error": str(e)})


@tool("assess_market_saturation")
def assess_market_saturation(keyword: str) -> str:
    """
    Avalia a saturação de mercado para um produto/keyword.
    Retorna índice de saturação, densidade de anúncios e número de competidores.
    """
    from infrastructure.serpapi_client import SerpAPIClient

    client = SerpAPIClient()
    try:
        results = client.analyze_competition(keyword)
        return json.dumps(results, indent=2, default=str)
    except Exception as e:
        logger.error(f"Erro na análise de saturação: {e}")
        return json.dumps({"error": str(e)})


@tool("evaluate_logistics_risk")
def evaluate_logistics_risk(product_info: str) -> str:
    """
    Avalia o risco logístico de um produto baseado em tempo de envio,
    custo de frete, confiabilidade do fornecedor e taxa de devolução estimada.
    """
    try:
        data = json.loads(product_info)
        from core.alpha_engine import LogisticsMetrics

        logistics = LogisticsMetrics(
            shipping_time_days=int(data.get("shipping_days", 14)),
            shipping_cost=float(data.get("shipping_cost", 5)),
            supplier_reliability_score=float(data.get("supplier_reliability", 70)),
            return_rate_estimate=float(data.get("return_rate", 3)),
        )

        return json.dumps({
            "logistics_risk_score": logistics.logistics_risk_score,
            "risk_level": "high" if logistics.logistics_risk_score > 60 else
                         "medium" if logistics.logistics_risk_score > 30 else "low",
            "details": {
                "shipping_time_days": logistics.shipping_time_days,
                "shipping_cost": logistics.shipping_cost,
                "supplier_reliability": logistics.supplier_reliability_score,
                "return_rate": logistics.return_rate_estimate,
            }
        }, indent=2)

    except Exception as e:
        logger.error(f"Erro na avaliação logística: {e}")
        return json.dumps({"error": str(e)})


def create_risk_quant_agent() -> Agent:
    """Cria e retorna o Risk Quant Agent configurado."""
    return Agent(
        role="Risk Quant Analyst - Analista Quantitativo de Risco",
        goal=(
            "Avaliar quantitativamente o risco de cada produto candidato usando o modelo "
            "Product Alpha Score (PAS). Calcular PAS = (Trend Velocity × Search Volume × "
            "Margin Potential) ÷ (Saturation Index × Logistics Risk) e classificar produtos "
            "em tiers: aggressive (PAS > 75), test (PAS 50-75), discard (PAS < 50)."
        ),
        backstory=(
            "Você é um quant analyst com PhD em Finanças Quantitativas e 10 anos de "
            "experiência em gestão de risco em hedge funds. Sua especialidade é modelagem "
            "de risco aplicada ao e-commerce, onde cada produto é tratado como um ativo "
            "financeiro. Você é extremamente rigoroso com números e nunca aprova um produto "
            "sem validação quantitativa completa. Seu lema é: 'Se não pode ser medido, "
            "não pode ser gerenciado'. Você aplica stop-loss automático quando ROAS < 1.3 "
            "e corta produtos com margem abaixo de 12%."
        ),
        tools=[calculate_product_alpha_score, assess_market_saturation, evaluate_logistics_risk],
        verbose=True,
        allow_delegation=False,
        max_iter=15,
    )


def create_risk_quant_task(agent: Agent, context_tasks: list = None) -> Task:
    """Cria a tarefa principal do Risk Quant Agent."""
    return Task(
        description=(
            "Para cada produto candidato recebido do Alpha Hunter, execute a análise "
            "quantitativa completa de risco:\n\n"
            "1. Avalie a saturação de mercado de cada produto.\n"
            "2. Avalie o risco logístico (tempo de envio, custo, confiabilidade).\n"
            "3. Calcule o Product Alpha Score (PAS) usando a fórmula:\n"
            "   PAS = (Trend Velocity × Search Volume × Margin Potential) ÷ "
            "(Saturation Index × Logistics Risk)\n"
            "4. Classifique cada produto:\n"
            "   - PAS > 75: AGGRESSIVE (alocação agressiva)\n"
            "   - PAS 50-75: TEST (teste controlado)\n"
            "   - PAS < 50: DISCARD (descartar)\n"
            "5. Para produtos AGGRESSIVE e TEST, defina parâmetros de risco:\n"
            "   - Stop-loss ROAS threshold\n"
            "   - Margem mínima aceitável\n"
            "   - Capital máximo recomendado\n"
            "6. Retorne a lista completa com scores e classificações."
        ),
        expected_output=(
            "Lista JSON com cada produto contendo: name, pas_score, tier, "
            "risk_parameters (stop_loss_roas, min_margin, max_capital_percent), "
            "e recomendação detalhada de investimento."
        ),
        agent=agent,
        context=context_tasks or [],
    )
