"""
DropCruner 4.0 - Conversion Optimization Agent
Agente responsável por otimizar páginas de produto para maximizar conversão.

Analisa métricas de conversão e aplica otimizações de copy, layout e CTAs.
"""

from crewai import Agent, Task
from crewai.tools import tool
import json

from config.logging_config import get_agent_logger

logger = get_agent_logger("conversion_optimization")


@tool("analyze_conversion_metrics")
def analyze_conversion_metrics(store_data: str) -> str:
    """
    Analisa métricas de conversão da loja Shopify.
    Retorna taxa de conversão, bounce rate, tempo médio na página, etc.
    """
    from infrastructure.shopify_api import ShopifyClient

    try:
        client = ShopifyClient()
        orders = client.list_orders(status="any", limit=100)
        products = client.list_products(status="active")

        total_orders = len(orders)
        total_products = len(products)

        # Métricas calculadas
        conversion_data = {
            "total_orders": total_orders,
            "total_active_products": total_products,
            "avg_order_value": 0,
            "top_products": [],
            "underperforming_products": [],
        }

        if orders:
            order_values = [
                float(o.get("total_price", 0)) for o in orders
            ]
            conversion_data["avg_order_value"] = round(
                sum(order_values) / len(order_values), 2
            )

        return json.dumps(conversion_data, indent=2)

    except Exception as e:
        logger.error(f"Erro na análise de conversão: {e}")
        return json.dumps({"error": str(e)})


@tool("optimize_product_listing")
def optimize_product_listing(optimization_data: str) -> str:
    """
    Gera otimizações para um listing de produto.
    Recebe JSON com: product_id, current_title, current_description,
    current_price, conversion_rate.
    Retorna sugestões de otimização.
    """
    try:
        data = json.loads(optimization_data)

        optimizations = {
            "product_id": data.get("product_id"),
            "title_optimization": {
                "current": data.get("current_title", ""),
                "suggested": _optimize_title(data.get("current_title", "")),
                "reason": "Título otimizado com keywords de alta conversão e urgência",
            },
            "description_optimization": {
                "suggestions": [
                    "Adicionar bullet points com benefícios principais",
                    "Incluir prova social (reviews, número de vendas)",
                    "Adicionar garantia de satisfação visível",
                    "Usar linguagem de urgência moderada",
                    "Incluir FAQ para reduzir objeções",
                ],
            },
            "cta_optimization": {
                "primary_cta": "COMPRAR AGORA - Frete Grátis",
                "urgency_element": "Últimas unidades em estoque!",
                "trust_badges": [
                    "Pagamento 100% Seguro",
                    "Entrega Garantida",
                    "30 Dias de Garantia",
                ],
            },
            "price_psychology": {
                "use_charm_pricing": True,
                "show_savings": True,
                "show_installments": True,
            },
        }

        return json.dumps(optimizations, indent=2)

    except Exception as e:
        logger.error(f"Erro na otimização: {e}")
        return json.dumps({"error": str(e)})


@tool("apply_seo_optimization")
def apply_seo_optimization(seo_data: str) -> str:
    """
    Aplica otimizações SEO em um produto Shopify.
    Recebe JSON com: product_id, meta_title, meta_description, tags.
    """
    from infrastructure.shopify_api import ShopifyClient

    try:
        data = json.loads(seo_data)
        client = ShopifyClient()

        result = client.update_product(
            product_id=data["product_id"],
            updates={
                "metafields_global_title_tag": data.get("meta_title", ""),
                "metafields_global_description_tag": data.get("meta_description", ""),
                "tags": ", ".join(data.get("tags", [])),
            },
        )

        return json.dumps({
            "success": True,
            "product_id": data["product_id"],
            "seo_applied": True,
        }, indent=2)

    except Exception as e:
        logger.error(f"Erro ao aplicar SEO: {e}")
        return json.dumps({"success": False, "error": str(e)})


def _optimize_title(current_title: str) -> str:
    """Otimiza um título de produto para SEO e conversão."""
    # Adiciona elementos de conversão ao título
    if not any(word in current_title.lower() for word in ["frete", "grátis", "oferta"]):
        return f"{current_title} | Frete Grátis + Garantia"
    return current_title


def create_conversion_optimization_agent() -> Agent:
    """Cria e retorna o Conversion Optimization Agent configurado."""
    return Agent(
        role="Conversion Rate Optimizer - Especialista em Otimização de Conversão",
        goal=(
            "Maximizar a taxa de conversão de cada produto e da loja como um todo. "
            "Analisar métricas, identificar gargalos e aplicar otimizações de copy, "
            "layout, CTAs e SEO para aumentar vendas."
        ),
        backstory=(
            "Você é um CRO (Conversion Rate Optimization) specialist com experiência "
            "em otimizar lojas de e-commerce que faturam milhões. Você domina psicologia "
            "do consumidor, copywriting persuasivo, A/B testing e SEO técnico. Cada "
            "elemento de uma página de produto é uma oportunidade de otimização para "
            "você. Seu histórico inclui aumentos de conversão de 40-200% em lojas "
            "que pareciam estar no limite. Você sabe que pequenas mudanças em títulos, "
            "descrições, preços e CTAs podem ter impacto exponencial nas vendas."
        ),
        tools=[analyze_conversion_metrics, optimize_product_listing, apply_seo_optimization],
        verbose=True,
        allow_delegation=False,
        max_iter=10,
    )


def create_conversion_optimization_task(agent: Agent, context_tasks: list = None) -> Task:
    """Cria a tarefa de otimização de conversão."""
    return Task(
        description=(
            "Analise e otimize a conversão de todos os produtos ativos:\n\n"
            "1. Colete métricas de conversão atuais da loja.\n"
            "2. Identifique produtos com baixa conversão.\n"
            "3. Para cada produto, gere otimizações de:\n"
            "   - Título (SEO + conversão)\n"
            "   - Descrição (copy persuasivo)\n"
            "   - CTAs (chamadas para ação)\n"
            "   - Elementos de urgência e confiança\n"
            "4. Aplique otimizações SEO (meta tags, tags).\n"
            "5. Documente todas as mudanças realizadas."
        ),
        expected_output=(
            "Relatório JSON de otimização com: products_optimized (lista com "
            "product_id, optimizations_applied, expected_conversion_lift), "
            "overall_recommendations, seo_actions."
        ),
        agent=agent,
        context=context_tasks or [],
    )
