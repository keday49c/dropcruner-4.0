"""
DropCruner 4.0 - Pricing Arbitrage Agent
Agente responsável por ajustar preços dinamicamente baseado em concorrência,
demanda e margens target.
"""

from crewai import Agent, Task
from crewai.tools import tool
import json

from config.logging_config import get_agent_logger

logger = get_agent_logger("pricing_arbitrage")


@tool("analyze_competitor_prices")
def analyze_competitor_prices(product_keyword: str) -> str:
    """
    Analisa preços de concorrentes para um produto específico.
    Retorna preço médio, mínimo, máximo e distribuição de preços.
    """
    from infrastructure.serpapi_client import SerpAPIClient

    try:
        client = SerpAPIClient()
        results = client.search_shopping(product_keyword)

        prices = []
        for item in results.get("shopping_results", []):
            price = item.get("extracted_price", 0)
            if price > 0:
                prices.append(price)

        if not prices:
            return json.dumps({"error": "Nenhum preço encontrado"})

        return json.dumps({
            "keyword": product_keyword,
            "competitor_count": len(prices),
            "avg_price": round(sum(prices) / len(prices), 2),
            "min_price": min(prices),
            "max_price": max(prices),
            "median_price": sorted(prices)[len(prices) // 2],
            "price_distribution": {
                "below_avg": sum(1 for p in prices if p < sum(prices) / len(prices)),
                "above_avg": sum(1 for p in prices if p >= sum(prices) / len(prices)),
            }
        }, indent=2)

    except Exception as e:
        logger.error(f"Erro na análise de preços: {e}")
        return json.dumps({"error": str(e)})


@tool("calculate_optimal_price")
def calculate_optimal_price(pricing_data: str) -> str:
    """
    Calcula o preço ótimo para maximizar lucro considerando:
    - Custo do produto
    - Preços dos concorrentes
    - Margem mínima target (12%)
    - Elasticidade estimada de demanda
    """
    try:
        data = json.loads(pricing_data)
        cost = float(data.get("cost", 0))
        avg_competitor_price = float(data.get("avg_competitor_price", 0))
        min_margin = float(data.get("min_margin", 12)) / 100
        target_margin = float(data.get("target_margin", 35)) / 100

        # Preço mínimo (garante margem mínima)
        min_price = cost / (1 - min_margin)

        # Preço target (margem desejada)
        target_price = cost / (1 - target_margin)

        # Preço ótimo (entre target e competitivo)
        if avg_competitor_price > 0:
            # Posiciona ligeiramente abaixo da média para competitividade
            competitive_price = avg_competitor_price * 0.95
            optimal_price = max(min_price, min(target_price, competitive_price))
        else:
            optimal_price = target_price

        # Preço âncora (compare_at_price) — 30-50% acima do preço de venda
        anchor_price = optimal_price * 1.4

        actual_margin = ((optimal_price - cost) / optimal_price) * 100

        return json.dumps({
            "cost": cost,
            "min_price": round(min_price, 2),
            "target_price": round(target_price, 2),
            "optimal_price": round(optimal_price, 2),
            "anchor_price": round(anchor_price, 2),
            "actual_margin_percent": round(actual_margin, 1),
            "competitor_avg": avg_competitor_price,
            "pricing_strategy": "competitive" if optimal_price < target_price else "premium",
        }, indent=2)

    except Exception as e:
        logger.error(f"Erro no cálculo de preço: {e}")
        return json.dumps({"error": str(e)})


@tool("update_product_price")
def update_product_price(price_update: str) -> str:
    """
    Atualiza o preço de um produto no Shopify.
    Recebe JSON com: product_id, new_price, compare_at_price.
    """
    from infrastructure.shopify_api import ShopifyClient

    try:
        data = json.loads(price_update)
        client = ShopifyClient()

        result = client.update_product_price(
            product_id=data["product_id"],
            price=data["new_price"],
            compare_at_price=data.get("compare_at_price"),
        )

        return json.dumps({
            "success": True,
            "product_id": data["product_id"],
            "new_price": data["new_price"],
            "compare_at_price": data.get("compare_at_price"),
        }, indent=2)

    except Exception as e:
        logger.error(f"Erro ao atualizar preço: {e}")
        return json.dumps({"success": False, "error": str(e)})


def create_pricing_arbitrage_agent() -> Agent:
    """Cria e retorna o Pricing Arbitrage Agent configurado."""
    return Agent(
        role="Pricing Arbitrage Specialist - Especialista em Arbitragem de Preços",
        goal=(
            "Otimizar preços de todos os produtos ativos para maximizar lucro "
            "mantendo competitividade. Garantir margem mínima de 12% em todos os "
            "produtos e ajustar preços dinamicamente baseado em dados de mercado."
        ),
        backstory=(
            "Você é um especialista em pricing com experiência em algoritmos de "
            "precificação dinâmica usados por grandes varejistas. Você entende que "
            "o preço é a alavanca mais poderosa de lucro e que pequenos ajustes "
            "podem ter impacto massivo na margem. Sua abordagem combina análise "
            "competitiva, psicologia de preços (âncoras, preços terminados em 7 ou 9) "
            "e otimização matemática para encontrar o sweet spot que maximiza "
            "conversão × margem."
        ),
        tools=[analyze_competitor_prices, calculate_optimal_price, update_product_price],
        verbose=True,
        allow_delegation=False,
        max_iter=10,
    )


def create_pricing_arbitrage_task(agent: Agent, context_tasks: list = None) -> Task:
    """Cria a tarefa de arbitragem de preços."""
    return Task(
        description=(
            "Para cada produto ativo no portfólio, otimize o preço:\n\n"
            "1. Analise preços dos concorrentes para cada produto.\n"
            "2. Calcule o preço ótimo considerando custo, concorrência e margem.\n"
            "3. Defina preço âncora (compare_at_price) para aumentar percepção de valor.\n"
            "4. Atualize os preços no Shopify.\n"
            "5. Documente a estratégia de preço de cada produto."
        ),
        expected_output=(
            "Relatório JSON de pricing com: products (lista com product_id, old_price, "
            "new_price, anchor_price, margin_percent, strategy), "
            "avg_margin_portfolio, pricing_actions_taken."
        ),
        agent=agent,
        context=context_tasks or [],
    )
