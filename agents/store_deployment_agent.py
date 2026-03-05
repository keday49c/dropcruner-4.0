"""
DropCruner 4.0 - Store Deployment Agent
Agente responsável por publicar produtos nas lojas Shopify automaticamente.

Cria produtos, configura variantes, define preços, adiciona imagens
e gerencia o catálogo de forma autônoma.
"""

from crewai import Agent, Task
from crewai.tools import tool
import json

from config.logging_config import get_agent_logger

logger = get_agent_logger("store_deployment")


@tool("create_shopify_product")
def create_shopify_product(product_data: str) -> str:
    """
    Cria um novo produto na loja Shopify.
    Recebe JSON com: title, description, price, compare_at_price,
    vendor, product_type, tags, images (lista de URLs).
    """
    from infrastructure.shopify_api import ShopifyClient

    try:
        data = json.loads(product_data)
        client = ShopifyClient()

        result = client.create_product(
            title=data["title"],
            body_html=data.get("description", ""),
            vendor=data.get("vendor", "DropCruner"),
            product_type=data.get("product_type", ""),
            tags=data.get("tags", []),
            variants=[{
                "price": str(data.get("price", "0")),
                "compare_at_price": str(data.get("compare_at_price", "")),
                "sku": data.get("sku", ""),
                "inventory_management": "shopify",
                "inventory_quantity": int(data.get("inventory_quantity", 999)),
            }],
            images=[{"src": url} for url in data.get("images", [])],
        )

        return json.dumps({
            "success": True,
            "product_id": result.get("id"),
            "handle": result.get("handle"),
            "status": result.get("status"),
            "url": result.get("url", ""),
        }, indent=2)

    except Exception as e:
        logger.error(f"Erro ao criar produto: {e}")
        return json.dumps({"success": False, "error": str(e)})


@tool("update_shopify_product")
def update_shopify_product(update_data: str) -> str:
    """
    Atualiza um produto existente na loja Shopify.
    Recebe JSON com: product_id e campos a atualizar.
    """
    from infrastructure.shopify_api import ShopifyClient

    try:
        data = json.loads(update_data)
        client = ShopifyClient()

        product_id = data.pop("product_id")
        result = client.update_product(product_id, data)

        return json.dumps({
            "success": True,
            "product_id": product_id,
            "updated_fields": list(data.keys()),
        }, indent=2)

    except Exception as e:
        logger.error(f"Erro ao atualizar produto: {e}")
        return json.dumps({"success": False, "error": str(e)})


@tool("list_shopify_products")
def list_shopify_products(filters: str = "{}") -> str:
    """
    Lista produtos da loja Shopify com filtros opcionais.
    Filtros: status, product_type, vendor, limit.
    """
    from infrastructure.shopify_api import ShopifyClient

    try:
        data = json.loads(filters) if filters else {}
        client = ShopifyClient()

        products = client.list_products(
            status=data.get("status", "active"),
            limit=int(data.get("limit", 50)),
        )

        return json.dumps({
            "count": len(products),
            "products": [{
                "id": p.get("id"),
                "title": p.get("title"),
                "status": p.get("status"),
                "price": p.get("variants", [{}])[0].get("price", "0") if p.get("variants") else "0",
            } for p in products],
        }, indent=2)

    except Exception as e:
        logger.error(f"Erro ao listar produtos: {e}")
        return json.dumps({"error": str(e)})


@tool("generate_product_description")
def generate_product_description(product_info: str) -> str:
    """
    Gera uma descrição otimizada para conversão de um produto.
    Recebe JSON com: name, features, benefits, target_audience.
    """
    try:
        data = json.loads(product_info)
        name = data.get("name", "Produto")
        features = data.get("features", [])
        benefits = data.get("benefits", [])

        # Template de descrição otimizada para conversão
        features_html = "".join(f"<li>{f}</li>" for f in features)
        benefits_html = "".join(f"<li>{b}</li>" for b in benefits)

        description = f"""
        <div class="product-description">
            <h2>{name}</h2>
            <p>{data.get('intro', 'Descubra a qualidade e inovação deste produto excepcional.')}</p>

            <h3>Características Principais</h3>
            <ul>{features_html}</ul>

            <h3>Benefícios</h3>
            <ul>{benefits_html}</ul>

            <div class="guarantee">
                <p><strong>Garantia de Satisfação:</strong> Se não ficar satisfeito,
                devolvemos seu dinheiro em até 30 dias.</p>
            </div>
        </div>
        """

        return json.dumps({
            "description_html": description.strip(),
            "seo_title": f"{name} - Compre Agora com Frete Grátis",
            "seo_description": f"Compre {name} com o melhor preço. {benefits[0] if benefits else 'Qualidade garantida'}. Entrega rápida e segura.",
        }, indent=2)

    except Exception as e:
        logger.error(f"Erro ao gerar descrição: {e}")
        return json.dumps({"error": str(e)})


def create_store_deployment_agent() -> Agent:
    """Cria e retorna o Store Deployment Agent configurado."""
    return Agent(
        role="Store Deployment Manager - Gestor de Deploy em Lojas",
        goal=(
            "Publicar produtos aprovados nas lojas Shopify de forma automatizada e "
            "otimizada para conversão. Criar listings profissionais com títulos SEO, "
            "descrições persuasivas, preços competitivos e imagens de alta qualidade."
        ),
        backstory=(
            "Você é um especialista em e-commerce com 12 anos de experiência em "
            "gestão de catálogos de grandes marketplaces. Você domina as melhores "
            "práticas de SEO para e-commerce, copywriting persuasivo e otimização "
            "de listings. Cada produto que você publica é tratado como uma campanha "
            "de lançamento, com atenção meticulosa a cada detalhe: título otimizado, "
            "descrição que converte, preço estratégico e imagens que vendem. Sua taxa "
            "de conversão média é 2x superior à média do mercado."
        ),
        tools=[
            create_shopify_product,
            update_shopify_product,
            list_shopify_products,
            generate_product_description,
        ],
        verbose=True,
        allow_delegation=False,
        max_iter=15,
    )


def create_store_deployment_task(agent: Agent, context_tasks: list = None) -> Task:
    """Cria a tarefa principal do Store Deployment Agent."""
    return Task(
        description=(
            "Para cada produto no portfólio aprovado, execute o deploy completo:\n\n"
            "1. Gere uma descrição HTML otimizada para conversão.\n"
            "2. Defina o preço de venda e preço comparativo (âncora).\n"
            "3. Configure tags SEO e metadados.\n"
            "4. Crie o produto na loja Shopify com todos os dados.\n"
            "5. Verifique que o produto foi publicado corretamente.\n"
            "6. Retorne o status de deploy de cada produto."
        ),
        expected_output=(
            "Relatório JSON de deploy com: products_deployed (lista com product_id, "
            "title, price, status, shopify_url), total_deployed, errors (se houver)."
        ),
        agent=agent,
        context=context_tasks or [],
    )
