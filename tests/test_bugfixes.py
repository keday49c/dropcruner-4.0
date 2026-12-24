"""
Testes de regressão dos bugs encontrados na auditoria de 2026-12-24.

Rodam sem nenhuma chave de API:
    python -m pytest tests/test_bugfixes.py -q
    # ou, sem pytest:
    python tests/test_bugfixes.py
"""

import asyncio
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Banco temporário isolado para os testes
_tmp = tempfile.mkdtemp(prefix="dropcruner-test-")
os.environ["DROPCRUNER_DB_PATH"] = os.path.join(_tmp, "test.db")


def _pas(vol, vel, cost, price, sat, ship, rel=85, ret=3, competitors=100, ad=30):
    from core.alpha_engine import (
        AlphaEngine, ProductCandidate, TrendData,
        SaturationMetrics, LogisticsMetrics,
    )
    engine = AlphaEngine()
    return engine.calculate_pas(
        ProductCandidate(
            name="produto", keyword="produto", niche="x",
            trend_data=TrendData(
                keyword="produto", search_volume=vol, trend_velocity=vel,
                competition_level=sat, cpc_estimate=1.0,
            ),
            estimated_cost=cost, estimated_sell_price=price,
        ),
        SaturationMetrics(
            competitor_count=competitors, avg_competitor_price=price,
            market_saturation_index=sat, ad_density=ad,
        ),
        LogisticsMetrics(
            shipping_time_days=ship, shipping_cost=5,
            supplier_reliability_score=rel, return_rate_estimate=ret,
        ),
    )


def test_saturation_score_nao_passa_de_100():
    from core.alpha_engine import SaturationMetrics
    score = SaturationMetrics(
        competitor_count=10000, avg_competitor_price=10,
        market_saturation_index=100, ad_density=100,
    ).saturation_score
    assert score <= 100, score


def test_produto_bom_nao_e_descartado():
    # Antes da correção este caso tirava PAS ~35 (discard).
    result = _pas(vol=90000, vel=85, cost=30, price=89.9, sat=35, ship=10)
    assert result.pas_score >= 50, result.pas_score
    assert result.tier.value in ("test", "aggressive")


def test_produto_saturado_e_descartado():
    result = _pas(vol=5000, vel=10, cost=5, price=9.9, sat=95, ship=25,
                  rel=60, ret=15, competitors=900, ad=95)
    assert result.tier.value == "discard", result.pas_score


def test_produto_excelente_e_agressivo():
    result = _pas(vol=200000, vel=90, cost=20, price=79.9, sat=25, ship=7,
                  rel=90, ret=2, competitors=40, ad=20)
    assert result.tier.value == "aggressive", result.pas_score


def test_tesouraria_persiste_e_pnl_nao_zera():
    from core.treasury_engine import TreasuryEngine, TransactionType

    t1 = TreasuryEngine()
    t1.record_revenue(100.0, "produto teste", stripe_payment_id="pi_test")
    t1.record_cost(40.0, TransactionType.COST_PRODUCT, "produto teste")

    # Nova instância = processo reiniciado: estado tem que voltar do banco
    t2 = TreasuryEngine()
    pnl = t2.generate_pnl()
    assert pnl.gross_revenue == 100.0, pnl
    assert pnl.cost_of_goods == 40.0, pnl
    assert pnl.net_profit == 60.0, pnl


def test_webhook_shopify_nao_da_500():
    from fastapi.testclient import TestClient
    import webhook_server

    client = TestClient(webhook_server.app, raise_server_exceptions=False)
    resp = client.post(
        "/webhooks/shopify",
        json={"id": 12345, "total_price": "89.90", "currency": "BRL"},
        headers={"X-Shopify-Topic": "orders/create"},
    )
    assert resp.status_code == 200, resp.status_code


def test_webhook_stripe_registra_receita():
    import webhook_server
    from core.treasury_engine import TreasuryEngine

    before = TreasuryEngine().generate_pnl().gross_revenue
    asyncio.run(webhook_server._handle_payment_succeeded(
        {"id": "pi_123", "amount": 5000, "currency": "usd",
         "description": "venda teste"}
    ))
    after = TreasuryEngine().generate_pnl().gross_revenue
    assert after == before + 50.0, (before, after)


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    for test in tests:
        try:
            test()
            print(f"PASS {test.__name__}")
        except Exception as e:
            failed += 1
            print(f"FAIL {test.__name__}: {e}")
    sys.exit(1 if failed else 0)
