"""
DropCruner 4.0 - Shopify API Client
Cliente completo para interação com a Shopify Admin REST API.

Gerencia produtos, pedidos, inventário e configurações de loja.
"""

import requests
import time
from typing import Optional
from tenacity import retry, stop_after_attempt, wait_exponential

from config.settings import settings
from config.constants import API_RATE_LIMIT_DELAY_SECONDS, MAX_RETRY_ATTEMPTS
from config.logging_config import get_agent_logger

logger = get_agent_logger("shopify_api")


class ShopifyClient:
    """
    Cliente para a Shopify Admin REST API.

    Implementa todas as operações CRUD necessárias para o ecossistema
    DropCruner, incluindo gestão de produtos, pedidos e loja.
    """

    def __init__(self):
        self.store_url = settings.shopify.store_url
        self.access_token = settings.shopify.access_token
        self.api_version = settings.shopify.api_version
        self.base_url = f"https://{self.store_url}/admin/api/{self.api_version}"
        self.headers = {
            "X-Shopify-Access-Token": self.access_token,
            "Content-Type": "application/json",
        }
        self._last_request_time = 0

    def _rate_limit(self):
        """Implementa rate limiting para respeitar limites da API Shopify."""
        elapsed = time.time() - self._last_request_time
        if elapsed < API_RATE_LIMIT_DELAY_SECONDS:
            time.sleep(API_RATE_LIMIT_DELAY_SECONDS - elapsed)
        self._last_request_time = time.time()

    @retry(
        stop=stop_after_attempt(MAX_RETRY_ATTEMPTS),
        wait=wait_exponential(multiplier=1, min=2, max=30),
    )
    def _request(self, method: str, endpoint: str, data: dict = None, params: dict = None) -> dict:
        """Executa uma requisição à API Shopify com retry e rate limiting."""
        self._rate_limit()
        url = f"{self.base_url}/{endpoint}"

        try:
            response = requests.request(
                method=method,
                url=url,
                headers=self.headers,
                json=data,
                params=params,
                timeout=30,
            )

            if response.status_code == 429:
                retry_after = int(response.headers.get("Retry-After", 5))
                logger.warning(f"Rate limit atingido. Aguardando {retry_after}s")
                time.sleep(retry_after)
                raise Exception("Rate limited")

            response.raise_for_status()
            return response.json() if response.content else {}

        except requests.exceptions.RequestException as e:
            logger.error(f"Erro na requisição Shopify [{method} {endpoint}]: {e}")
            raise

    # ==========================================
    # Produtos
    # ==========================================

    def create_product(
        self,
        title: str,
        body_html: str = "",
        vendor: str = "DropCruner",
        product_type: str = "",
        tags: list = None,
        variants: list = None,
        images: list = None,
        status: str = "active",
    ) -> dict:
        """Cria um novo produto na loja Shopify."""
        product_data = {
            "product": {
                "title": title,
                "body_html": body_html,
                "vendor": vendor,
                "product_type": product_type,
                "tags": ", ".join(tags) if tags else "",
                "status": status,
            }
        }

        if variants:
            product_data["product"]["variants"] = variants
        if images:
            product_data["product"]["images"] = images

        result = self._request("POST", "products.json", data=product_data)
        product = result.get("product", {})

        logger.info(
            f"Produto criado: {title} (ID: {product.get('id')}) | "
            f"Status: {product.get('status')}"
        )

        return product

    def update_product(self, product_id: int, updates: dict) -> dict:
        """Atualiza um produto existente."""
        product_data = {"product": {"id": product_id, **updates}}
        result = self._request("PUT", f"products/{product_id}.json", data=product_data)
        logger.info(f"Produto atualizado: ID {product_id}")
        return result.get("product", {})

    def get_product(self, product_id: int) -> dict:
        """Obtém detalhes de um produto."""
        result = self._request("GET", f"products/{product_id}.json")
        return result.get("product", {})

    def list_products(self, status: str = "active", limit: int = 50, **kwargs) -> list:
        """Lista produtos da loja com filtros."""
        params = {"status": status, "limit": min(limit, 250), **kwargs}
        result = self._request("GET", "products.json", params=params)
        return result.get("products", [])

    def delete_product(self, product_id: int) -> bool:
        """Remove um produto da loja."""
        try:
            self._request("DELETE", f"products/{product_id}.json")
            logger.info(f"Produto removido: ID {product_id}")
            return True
        except Exception as e:
            logger.error(f"Erro ao remover produto {product_id}: {e}")
            return False

    def update_product_price(
        self,
        product_id: int,
        price: float,
        compare_at_price: float = None,
    ) -> dict:
        """Atualiza o preço de um produto (primeira variante)."""
        product = self.get_product(product_id)
        variants = product.get("variants", [])

        if not variants:
            raise ValueError(f"Produto {product_id} não possui variantes")

        variant_id = variants[0]["id"]
        variant_data = {
            "variant": {
                "id": variant_id,
                "price": str(price),
            }
        }
        if compare_at_price:
            variant_data["variant"]["compare_at_price"] = str(compare_at_price)

        result = self._request("PUT", f"variants/{variant_id}.json", data=variant_data)
        logger.info(f"Preço atualizado: Produto {product_id} -> ${price}")
        return result.get("variant", {})

    def count_products(self, status: str = None) -> int:
        """Conta o número total de produtos."""
        params = {}
        if status:
            params["status"] = status
        result = self._request("GET", "products/count.json", params=params)
        return result.get("count", 0)

    # ==========================================
    # Pedidos
    # ==========================================

    def list_orders(self, status: str = "any", limit: int = 50, **kwargs) -> list:
        """Lista pedidos da loja."""
        params = {"status": status, "limit": min(limit, 250), **kwargs}
        result = self._request("GET", "orders.json", params=params)
        return result.get("orders", [])

    def get_order(self, order_id: int) -> dict:
        """Obtém detalhes de um pedido."""
        result = self._request("GET", f"orders/{order_id}.json")
        return result.get("order", {})

    def fulfill_order(self, order_id: int, tracking_number: str = "", tracking_company: str = "") -> dict:
        """Marca um pedido como fulfillado."""
        fulfillment_data = {
            "fulfillment": {
                "tracking_number": tracking_number,
                "tracking_company": tracking_company,
                "notify_customer": True,
            }
        }
        result = self._request(
            "POST",
            f"orders/{order_id}/fulfillments.json",
            data=fulfillment_data,
        )
        logger.info(f"Pedido fulfillado: ID {order_id}")
        return result.get("fulfillment", {})

    def count_orders(self, status: str = "any") -> int:
        """Conta o número total de pedidos."""
        params = {"status": status}
        result = self._request("GET", "orders/count.json", params=params)
        return result.get("count", 0)

    # ==========================================
    # Loja
    # ==========================================

    def get_shop_info(self) -> dict:
        """Obtém informações da loja."""
        result = self._request("GET", "shop.json")
        return result.get("shop", {})

    # ==========================================
    # Inventário
    # ==========================================

    def update_inventory(self, inventory_item_id: int, available: int, location_id: int) -> dict:
        """Atualiza o inventário de um item."""
        data = {
            "location_id": location_id,
            "inventory_item_id": inventory_item_id,
            "available": available,
        }
        result = self._request("POST", "inventory_levels/set.json", data=data)
        return result.get("inventory_level", {})

    def list_locations(self) -> list:
        """Lista localizações da loja."""
        result = self._request("GET", "locations.json")
        return result.get("locations", [])

    # ==========================================
    # Collections
    # ==========================================

    def create_collection(self, title: str, body_html: str = "", rules: list = None) -> dict:
        """Cria uma coleção de produtos."""
        if rules:
            # Smart collection (baseada em regras)
            data = {
                "smart_collection": {
                    "title": title,
                    "body_html": body_html,
                    "rules": rules,
                }
            }
            result = self._request("POST", "smart_collections.json", data=data)
            return result.get("smart_collection", {})
        else:
            # Custom collection (manual)
            data = {
                "custom_collection": {
                    "title": title,
                    "body_html": body_html,
                }
            }
            result = self._request("POST", "custom_collections.json", data=data)
            return result.get("custom_collection", {})

    # ==========================================
    # Webhooks
    # ==========================================

    def create_webhook(self, topic: str, address: str) -> dict:
        """Cria um webhook para receber notificações."""
        data = {
            "webhook": {
                "topic": topic,
                "address": address,
                "format": "json",
            }
        }
        result = self._request("POST", "webhooks.json", data=data)
        logger.info(f"Webhook criado: {topic} -> {address}")
        return result.get("webhook", {})

    def list_webhooks(self) -> list:
        """Lista webhooks configurados."""
        result = self._request("GET", "webhooks.json")
        return result.get("webhooks", [])
