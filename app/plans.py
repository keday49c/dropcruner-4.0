"""Planos comerciais aprovados pelo David em 24/12/2026.

Mesma qualidade em todos os planos; muda a quantidade (quota).
PT-BR em R$ via Mercado Pago, EN em US$ via Stripe.
"""

PLANS = {
    "free": {
        "name": "Free",
        "price_brl": 0.0,
        "price_usd": 0.0,
        "stores": 1,
        "active_products": 10,
        "pas_analyses_month": 20,
        "brain_calls_month": 20,
        "agent_cycles": "manual",
        "supplier_orders_month": 10,
    },
    "starter": {
        "name": "Starter",
        "price_brl": 39.90,
        "price_usd": 9.90,
        "stores": 1,
        "active_products": 50,
        "pas_analyses_month": 200,
        "brain_calls_month": 200,
        "agent_cycles": "daily",
        "supplier_orders_month": 100,
    },
    "pro": {
        "name": "Pro",
        "price_brl": 79.90,
        "price_usd": 19.90,
        "stores": 1,
        "active_products": 300,
        "pas_analyses_month": 1000,
        "brain_calls_month": 1000,
        "agent_cycles": "6h",
        "supplier_orders_month": 500,
    },
    "studio": {
        "name": "Studio",
        "price_brl": 149.90,
        "price_usd": 39.90,
        "stores": 3,
        "active_products": 1000,
        "pas_analyses_month": 5000,
        "brain_calls_month": 5000,
        "agent_cycles": "continuous",
        "supplier_orders_month": 2000,
    },
}

# Admin tem benefícios do topo sem pagar (padrão dos produtos do David).
ADMIN_PLAN = "studio"


def plan_of(user: dict) -> dict:
    if user.get("is_admin"):
        return PLANS[ADMIN_PLAN]
    return PLANS.get(user.get("plan") or "free", PLANS["free"])
