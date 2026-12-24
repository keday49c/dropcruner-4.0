"""
DropCruner 4.0 - Webhook Server
Servidor FastAPI para receber webhooks do Stripe e Shopify.

Processa eventos de pagamento, pedidos e atualizações em tempo real.
"""

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
import json
import hmac
import hashlib
import base64

from config.settings import settings
from config.logging_config import get_agent_logger

logger = get_agent_logger("webhook_server")

app = FastAPI(
    title="DropCruner 4.0 Webhook Server",
    description="Recebe e processa webhooks do Stripe e Shopify",
    version="4.0.0",
)


# ==========================================
# Health Check
# ==========================================

@app.get("/health")
async def health_check():
    """Endpoint de health check."""
    return {"status": "healthy", "service": "dropcruner-4.0-webhooks"}


# ==========================================
# Stripe Webhooks
# ==========================================

@app.post("/webhooks/stripe")
async def stripe_webhook(request: Request):
    """
    Processa webhooks do Stripe.

    Eventos suportados:
    - payment_intent.succeeded: Pagamento confirmado
    - payment_intent.payment_failed: Pagamento falhou
    - charge.refunded: Reembolso processado
    - charge.dispute.created: Disputa aberta
    """
    payload = await request.body()
    sig_header = request.headers.get("stripe-signature", "")

    try:
        from infrastructure.stripe_api import StripeClient
        client = StripeClient()
        event = client.verify_webhook(payload, sig_header)
    except Exception as e:
        logger.error(f"Webhook Stripe inválido: {e}")
        raise HTTPException(status_code=400, detail="Invalid signature")

    event_type = event.get("type", "")
    # O objeto do evento Stripe fica em data.object (bug corrigido:
    # os handlers liam amount/id de data e sempre viam zero/ausente).
    event_data = event.get("data", {}).get("object", {})

    logger.info(f"Webhook Stripe recebido: {event_type}")

    # Processar evento
    handlers = {
        "payment_intent.succeeded": _handle_payment_succeeded,
        "payment_intent.payment_failed": _handle_payment_failed,
        "charge.refunded": _handle_charge_refunded,
        "charge.dispute.created": _handle_dispute_created,
    }

    handler = handlers.get(event_type)
    if handler:
        await handler(event_data)
    else:
        logger.info(f"Evento Stripe não tratado: {event_type}")

    return JSONResponse({"received": True})


async def _handle_payment_succeeded(data: dict):
    """Processa pagamento bem-sucedido."""
    amount = data.get("amount", 0) / 100
    currency = data.get("currency", "usd").upper()
    logger.info(f"Pagamento confirmado: ${amount:.2f} {currency}")

    # Registra receita persistida no Treasury Engine
    # (bug corrigido: record_transaction/TransactionType.SALE não existiam
    # e o erro era engolido em silêncio — venda entrava e ninguém sabia).
    from core.treasury_engine import TreasuryEngine
    treasury = TreasuryEngine()
    treasury.record_revenue(
        amount=amount,
        product_name=data.get("description") or "Stripe payment",
        stripe_payment_id=data.get("id", ""),
    )


async def _handle_payment_failed(data: dict):
    """Processa falha de pagamento."""
    logger.warning(f"Pagamento falhou: {data.get('id', 'N/A')}")


async def _handle_charge_refunded(data: dict):
    """Processa reembolso."""
    amount = data.get("amount_refunded", 0) / 100
    logger.warning(f"Reembolso processado: ${amount:.2f}")

    from core.treasury_engine import TreasuryEngine
    treasury = TreasuryEngine()
    treasury.record_refund(
        amount=amount,
        product_name=data.get("description") or "Stripe refund",
        stripe_payment_id=data.get("id", ""),
    )


async def _handle_dispute_created(data: dict):
    """Processa abertura de disputa."""
    logger.error(f"DISPUTA ABERTA: {data.get('id', 'N/A')}")
    from core.alerts import notify_alert
    notify_alert(
        "payment_dispute",
        f"Disputa de pagamento aberta: {data.get('id', 'N/A')}",
        severity="critical",
    )


# ==========================================
# Shopify Webhooks
# ==========================================

@app.post("/webhooks/shopify")
async def shopify_webhook(request: Request):
    """
    Processa webhooks do Shopify.

    Eventos suportados:
    - orders/create: Novo pedido
    - orders/fulfilled: Pedido fulfillado
    - orders/cancelled: Pedido cancelado
    - products/update: Produto atualizado
    """
    payload = await request.body()
    hmac_header = request.headers.get("X-Shopify-Hmac-Sha256", "")
    topic = request.headers.get("X-Shopify-Topic", "")

    # Verificar HMAC
    if settings.shopify.webhook_secret:
        computed_hmac = base64.b64encode(
            hmac.new(
                settings.shopify.webhook_secret.encode("utf-8"),
                payload,
                hashlib.sha256,
            ).digest()
        ).decode("utf-8")

        if not hmac.compare_digest(computed_hmac, hmac_header):
            logger.error("Webhook Shopify com HMAC inválido")
            raise HTTPException(status_code=401, detail="Invalid HMAC")

    data = json.loads(payload)
    logger.info(f"Webhook Shopify recebido: {topic}")

    # Processar evento
    shopify_handlers = {
        "orders/create": _handle_order_created,
        "orders/fulfilled": _handle_order_fulfilled,
        "orders/cancelled": _handle_order_cancelled,
        "products/update": _handle_product_updated,
    }

    handler = shopify_handlers.get(topic)
    if handler:
        await handler(data)
    else:
        logger.info(f"Evento Shopify não tratado: {topic}")

    return JSONResponse({"received": True})


async def _handle_order_created(data: dict):
    """Processa novo pedido e persiste para fulfillment/pós-venda."""
    order_id = data.get("id")
    total = data.get("total_price", "0")
    logger.info(f"Novo pedido: #{order_id} | Total: ${total}")
    from core.persistence import Persistence
    Persistence().upsert_order(
        order_id,
        total_price=float(total or 0),
        currency=data.get("currency", "USD"),
        status="created",
        topic="orders/create",
    )


async def _handle_order_fulfilled(data: dict):
    """Processa pedido fulfillado."""
    order_id = data.get("id")
    logger.info(f"Pedido fulfillado: #{order_id}")
    from core.persistence import Persistence
    Persistence().upsert_order(
        order_id, status="fulfilled", topic="orders/fulfilled"
    )


async def _handle_order_cancelled(data: dict):
    """Processa pedido cancelado."""
    order_id = data.get("id")
    logger.warning(f"Pedido cancelado: #{order_id}")
    from core.persistence import Persistence
    Persistence().upsert_order(
        order_id, status="cancelled", topic="orders/cancelled"
    )


async def _handle_product_updated(data: dict):
    """Processa atualização de produto."""
    product_id = data.get("id")
    title = data.get("title", "")
    logger.info(f"Produto atualizado: {title} (ID: {product_id})")


# ==========================================
# API Endpoints
# ==========================================

@app.get("/api/status")
async def get_system_status():
    """Retorna o status atual do sistema."""
    return {
        "system": "DropCruner 4.0",
        "status": "operational",
        "version": "4.0.0",
    }


@app.get("/api/portfolio")
async def get_portfolio_status():
    """Retorna o status atual do portfólio."""
    try:
        from infrastructure.shopify_api import ShopifyClient
        client = ShopifyClient()
        products = client.list_products(status="active")
        return {
            "active_products": len(products),
            "products": [
                {"id": p.get("id"), "title": p.get("title")}
                for p in products[:20]
            ],
        }
    except Exception as e:
        return {"error": str(e)}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
