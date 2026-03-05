"""
DropCruner 4.0 - Alpha Hunter Agent
Agente responsável por detectar oportunidades de produtos com alto potencial.

Utiliza Serply API para identificar tendências emergentes e produtos em ascensão,
alimentando o Alpha Engine com dados brutos para cálculo do PAS.
"""

from crewai import Agent, Task
from crewai.tools import tool
from typing import Any
import json

from config.logging_config import get_agent_logger
from config.settings import settings

logger = get_agent_logger("alpha_hunter")


@tool("search_trending_products")
def search_trending_products(query: str, category: str = "general") -> str:
    """
    Busca produtos em tendência usando Serply API.
    Retorna dados de volume de busca, tendência e competição.
    """
    from infrastructure.serply_client import SerplyClient

    client = SerplyClient()
    try:
        results = client.search_trends(query, category)
        return json.dumps(results, indent=2, default=str)
    except Exception as e:
        logger.error(f"Erro na busca de tendências: {e}")
        return json.dumps({"error": str(e)})


@tool("analyze_google_shopping")
def analyze_google_shopping(product_keyword: str) -> str:
    """
    Analisa produtos no Google Shopping para obter dados de preço,
    concorrência e saturação de mercado.
    """
    from infrastructure.serply_client import SerplyClient

    client = SerplyClient()
    try:
        results = client.search_shopping(product_keyword)
        return json.dumps(results, indent=2, default=str)
    except Exception as e:
        logger.error(f"Erro na análise de shopping: {e}")
        return json.dumps({"error": str(e)})


@tool("get_search_volume")
def get_search_volume(keywords: str) -> str:
    """
    Obtém volume de busca e métricas de interesse para uma lista de keywords.
    Keywords devem ser separadas por vírgula.
    """
    from infrastructure.serply_client import SerplyClient

    client = SerplyClient()
    keyword_list = [k.strip() for k in keywords.split(",")]
    try:
        results = client.get_search_volumes(keyword_list)
        return json.dumps(results, indent=2, default=str)
    except Exception as e:
        logger.error(f"Erro ao obter volumes de busca: {e}")
        return json.dumps({"error": str(e)})


@tool("search_news")
def search_news(query: str) -> str:
    """
    Busca notícias relacionadas a um produto ou tendência.
    Retorna notícias recentes para análise de mercado.
    """
    from infrastructure.serply_client import SerplyClient

    client = SerplyClient()
    try:
        results = client.search_news(query)
        return json.dumps(results, indent=2, default=str)
    except Exception as e:
        logger.error(f"Erro na busca de notícias: {e}")
        return json.dumps({"error": str(e)})


def create_alpha_hunter_agent() -> Agent:
    """Cria e retorna o Alpha Hunter Agent configurado."""
    return Agent(
        role="Alpha Hunter - Caçador de Oportunidades de Mercado",
        goal=(
            "Identificar produtos com alto potencial de lucro no mercado de dropshipping. "
            "Analisar tendências emergentes, volume de busca, competição e potencial de margem "
            "para encontrar as melhores oportunidades antes que o mercado sature."
        ),
        backstory=(
            "Você é um analista quantitativo de mercado com 15 anos de experiência em "
            "identificação de tendências de consumo. Sua especialidade é detectar produtos "
            "em fase de crescimento exponencial antes que a competição se intensifique. "
            "Você opera como um trader de hedge fund, buscando 'alpha' — retornos acima "
            "do mercado — aplicados ao e-commerce. Sua taxa de acerto histórica é de 73% "
            "em identificação de produtos vencedores. Você nunca recomenda um produto sem "
            "dados quantitativos sólidos para suportar a decisão."
        ),
        tools=[search_trending_products, analyze_google_shopping, get_search_volume, search_news],
        verbose=True,
        allow_delegation=False,
        max_iter=10,
    )


def create_alpha_hunter_task(agent: Agent) -> Task:
    """Cria a tarefa principal do Alpha Hunter Agent."""
    return Task(
        description=(
            "Execute uma varredura completa de mercado para identificar produtos com "
            "alto potencial de lucro em dropshipping. Siga estes passos:\n\n"
            "1. Pesquise as principais tendências de produtos em categorias como: "
            "tecnologia, saúde e beleza, casa e jardim, fitness, pets, acessórios.\n"
            "2. Para cada tendência identificada, analise o Google Shopping para obter "
            "dados de preço médio, número de concorrentes e faixa de preço.\n"
            "3. Obtenha o volume de busca para as keywords principais de cada produto.\n"
            "4. Para cada produto candidato, compile os seguintes dados:\n"
            "   - Nome do produto e nicho\n"
            "   - Volume de busca mensal estimado\n"
            "   - Velocidade de tendência (crescente/estável/decrescente)\n"
            "   - Preço médio de venda no mercado\n"
            "   - Custo estimado do fornecedor\n"
            "   - Número de concorrentes diretos\n"
            "   - Potencial de margem bruta (%)\n"
            "5. Classifique os produtos do mais promissor ao menos promissor.\n"
            "6. Retorne os top 20 produtos candidatos com todos os dados compilados."
        ),
        expected_output=(
            "Uma lista JSON estruturada com os top 20 produtos candidatos, cada um contendo: "
            "name, keyword, niche, search_volume, trend_velocity (0-100), "
            "avg_sell_price, estimated_cost, competitor_count, margin_potential (%), "
            "e uma breve justificativa da oportunidade."
        ),
        agent=agent,
    )
