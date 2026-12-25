"""Cliente CJ Dropshipping (API 2.0) do DropCruner comercial.

Endpoints conferidos na documentação pública oficial em 2026-12-25:
- POST /authentication/getAccessToken  {"apiKey": ...} -> accessToken
  (validade padrão 180 dias; header CJ-Access-Token nas demais chamadas)
- POST /shopping/order/createOrder     (orderNumber único do parceiro,
  endereço completo, logisticName, fromCountryCode, products[{vid,quantity}];
  isSandbox=1 não gera cobrança/logística real)
- GET  /shopping/order/getOrderDetail?orderId=  (orderStatus, orderAmount
  em US$, trackNumber/trackingUrl quando existir)
Base: https://developers.cjdropshipping.com/api2.0/v1
Envelope de resposta: {code, result, message, data, requestId}.

Credencial própria do DropCruner, só por ambiente (nunca no repo/log):
DROPCRUNER_CJ_API_KEY (ou CJ_API_KEY). DROPCRUNER_CJ_EMAIL é aceito e
enviado junto se presente (a doc atual pede só apiKey; contas antigas
podem exigir o e-mail). Sem credencial, nada é enviado.

Criar o pedido NÃO paga: o pedido nasce aguardando confirmação/pagamento
na CJ (CREATED/UNPAID). Pagamento com saldo é passo separado e não é
feito automaticamente aqui.
"""

import json
import logging
import os
import urllib.error
import urllib.parse
import urllib.request

log = logging.getLogger("dropcruner.cj")

BASE_URL = os.getenv(
    "DROPCRUNER_CJ_BASE_URL",
    "https://developers.cjdropshipping.com/api2.0/v1").rstrip("/")


class CJNotConfigured(Exception):
    """Sem credencial CJ no ambiente: nada pode ser enviado."""


class CJError(Exception):
    """Erro da API CJ com mensagem simples para o lojista."""


def api_key() -> str:
    return (os.getenv("DROPCRUNER_CJ_API_KEY")
            or os.getenv("CJ_API_KEY") or "").strip()


def configured() -> bool:
    return bool(api_key())


def _default_transport(method, url, headers, payload):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310
            return resp.status, json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode("utf-8") or "{}")
        except Exception:
            body = {}
        return e.code, body


class CJClient:
    """transport injetável para testes: fn(method,url,headers,payload)
    -> (status_http, dict). Nenhum teste chama a rede de verdade."""

    def __init__(self, key=None, email=None, transport=None, base_url=None):
        self.key = (key if key is not None else api_key()).strip()
        self.email = (email if email is not None
                      else os.getenv("DROPCRUNER_CJ_EMAIL", "")).strip()
        self.transport = transport or _default_transport
        self.base_url = (base_url or BASE_URL).rstrip("/")
        self._token = ""

    def _call(self, method, path, payload=None, auth=True):
        headers = {"Content-Type": "application/json"}
        if auth:
            headers["CJ-Access-Token"] = self._access_token()
        status, body = self.transport(
            method, self.base_url + path, headers, payload)
        if not isinstance(body, dict):
            raise CJError("O fornecedor respondeu de um jeito inesperado. "
                          "Tente de novo em alguns minutos.")
        if status >= 400 or body.get("result") is False or \
                body.get("code") not in (0, 200, None):
            # Detalhe técnico só no log interno, sem credencial.
            log.warning("CJ %s %s -> http=%s code=%s msg=%s", method, path,
                        status, body.get("code"), body.get("message"))
            raise CJError(
                "O fornecedor recusou o pedido agora. Confira os dados "
                "do produto e do endereço e tente de novo.")
        return body.get("data") or {}

    def _access_token(self) -> str:
        if self._token:
            return self._token
        if not self.key:
            raise CJNotConfigured("CJ sem credencial configurada")
        payload = {"apiKey": self.key}
        if self.email:
            payload["email"] = self.email
        data = self._call("POST", "/authentication/getAccessToken",
                          payload, auth=False)
        token = str(data.get("accessToken") or "")
        if not token:
            raise CJError("Não conseguimos conectar com o fornecedor. "
                          "Confira a conexão e tente de novo.")
        self._token = token
        return token

    def create_order(self, order: dict) -> dict:
        """Cria o pedido na CJ (sem pagar). orderNumber é a nossa chave
        única: reenviar o mesmo número não cria pedido duplicado lá."""
        product = {"quantity": int(order["quantity"])}
        if order.get("variant_id"):
            product["vid"] = str(order["variant_id"])
        elif order.get("sku"):
            product["sku"] = str(order["sku"])
        payload = {
            "orderNumber": order["order_number"],
            "shippingCountryCode": order["country_code"],
            "shippingCountry": order["country"],
            "shippingProvince": order["province"],
            "shippingCity": order["city"],
            "shippingAddress": order["address"],
            "shippingAddress2": order.get("address2") or "-",
            "shippingCustomerName": order["customer_name"],
            "shippingZip": order["zip"],
            "shippingPhone": order["phone"],
            "logisticName": order["logistic_name"],
            "fromCountryCode": order["from_country_code"],
            "products": [product],
        }
        if order.get("customer_email"):
            payload["email"] = order["customer_email"]
        if os.getenv("DROPCRUNER_CJ_SANDBOX", "0") == "1":
            payload["isSandbox"] = 1
        return self._call("POST", "/shopping/order/createOrder", payload)

    def get_order(self, cj_order_id: str) -> dict:
        q = urllib.parse.urlencode({"orderId": cj_order_id})
        return self._call("GET", f"/shopping/order/getOrderDetail?{q}")


# Fábrica substituível nos testes (mock sem rede).
CLIENT_FACTORY = CJClient


def get_client() -> CJClient:
    return CLIENT_FACTORY()


def _parse_price(value):
    """sellPrice da CJ pode vir número ou faixa '1.20-3.40' (US$)."""
    if isinstance(value, (int, float)):
        return float(value)
    parts = str(value or "").replace(",", ".").split("-")
    for part in parts:
        try:
            price = float(part.strip())
        except ValueError:
            continue
        if price > 0:
            return price
    return None


# Busca de produto no catálogo CJ (doc oficial API 2.0, conferida
# 2026-12-25): GET /product/listV2?keyWord=&page=&size= ->
# data.content[].productList[] com id/nameEn/sku/sellPrice.
def _search_products(self, keyword: str, size: int = 5) -> list:
    q = urllib.parse.urlencode(
        {"keyWord": str(keyword)[:80], "page": 1, "size": size})
    data = self._call("GET", f"/product/listV2?{q}")
    items = []
    content = data.get("content") if isinstance(data, dict) else None
    if isinstance(content, list):
        for block in content:
            if isinstance(block, dict):
                items.extend(block.get("productList") or [])
    if not items and isinstance(data, dict):
        items = data.get("list") or data.get("productList") or []
    found = []
    for item in items[:size]:
        if not isinstance(item, dict):
            continue
        found.append({
            "id": item.get("id") or item.get("pid") or "",
            "name": item.get("nameEn") or item.get("productNameEn") or "",
            "sku": item.get("sku") or item.get("productSku") or "",
            "sell_price": _parse_price(item.get("sellPrice")),
        })
    return found


CJClient.search_products = _search_products
