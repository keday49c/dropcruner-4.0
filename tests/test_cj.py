"""Envio real ao fornecedor CJ, com API mockada (nenhuma rede/chave real).

    python tests/test_cj.py
"""

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_tmp = tempfile.mkdtemp(prefix="dropcruner-cj-test-")
# dev local http: cookie Secure desligado só nos testes
os.environ["DROPCRUNER_SECURE_COOKIE"] = "0"
os.environ["DROPCRUNER_APP_DB"] = os.path.join(_tmp, "app.db")
os.environ.pop("DROPCRUNER_CJ_API_KEY", None)
os.environ.pop("CJ_API_KEY", None)

from fastapi.testclient import TestClient  # noqa: E402
from app import cj, db  # noqa: E402
from app.main import app  # noqa: E402

CALLS = []
MODE = {"fail": False}


def fake_transport(method, url, headers, payload):
    CALLS.append((method, url, dict(headers), payload))
    if url.endswith("/authentication/getAccessToken"):
        assert payload["apiKey"] == "chave-de-teste"
        return 200, {"code": 0, "result": True, "message": "ok",
                     "data": {"openId": 1, "accessToken": "token-teste"}}
    assert headers.get("CJ-Access-Token") == "token-teste"
    if url.endswith("/shopping/order/createOrder"):
        if MODE["fail"]:
            return 200, {"code": 1600005, "result": False,
                         "message": "api key wrong", "data": None}
        assert payload["orderNumber"].startswith("dc-")
        assert payload["products"][0]["vid"] == "vid-123"
        assert payload["shippingCountryCode"] == "BR"
        return 200, {"code": 0, "result": True, "message": "ok", "data": {
            "orderId": "CJ-999", "orderStatus": "UNPAID",
            "orderAmount": 42.50, "productAmount": 30.0,
            "postageAmount": 12.50}}
    if "/shopping/order/getOrderDetail" in url:
        return 200, {"code": 0, "result": True, "message": "ok", "data": {
            "orderId": "CJ-999", "orderStatus": "SHIPPED",
            "orderAmount": 42.50, "trackNumber": "TRACK123",
            "trackingUrl": "https://rastreio.exemplo/TRACK123"}}
    raise AssertionError(url)


def make_client(email):
    c = TestClient(app, raise_server_exceptions=False)
    c.post("/signup", data={"name": "Lojista", "email": email,
                            "password": "senha-forte-123",
                            "plan": "free", "lang": "pt"})
    c.post("/analyze", data={"name": "Produto CJ", "search_volume": 90000,
                             "trend_velocity": 85, "cost": 30, "price": 89.9,
                             "saturation": 35, "shipping_days": 10})
    with db.conn() as conn:
        cand = conn.execute(
            "SELECT c.id FROM candidates c JOIN users u ON u.id=c.user_id"
            " WHERE u.email=?", (email,)).fetchone()["id"]
    c.post("/orders/cj/draft", data={"candidate_id": cand, "quantity": 1})
    with db.conn() as conn:
        oid = conn.execute(
            "SELECT p.id FROM purchase_orders p JOIN users u ON u.id=p.user_id"
            " WHERE u.email=? ORDER BY p.id DESC", (email,)).fetchone()["id"]
    return c, oid


FORM = {"variant_id": "vid-123", "customer_name": "Maria Cliente",
        "customer_email": "maria@exemplo.com", "phone": "21999990000",
        "country_code": "BR", "country": "Brazil", "province": "RJ",
        "city": "São Gonçalo", "address": "Rua Exemplo, 100",
        "zip": "24400000", "logistic_name": "CJPacket Ordinary",
        "from_country_code": "CN"}


def order_row(oid):
    with db.conn() as conn:
        return dict(conn.execute(
            "SELECT * FROM purchase_orders WHERE id=?", (oid,)).fetchone())


def test_sem_credencial_nao_envia():
    before = len(CALLS)
    c, oid = make_client("semcj@teste.com")
    r = c.post(f"/orders/{oid}/confirm", data=FORM, follow_redirects=True)
    assert "ainda não conectado" in r.text
    assert order_row(oid)["status"] == "draft"
    assert len(CALLS) == before


def test_envio_ok_idempotente_e_rastreio():
    os.environ["DROPCRUNER_CJ_API_KEY"] = "chave-de-teste"
    cj.CLIENT_FACTORY = lambda: cj.CJClient(transport=fake_transport)
    try:
        c, oid = make_client("comcj@teste.com")
        r = c.post(f"/orders/{oid}/confirm", data=FORM, follow_redirects=True)
        assert "Pedido enviado ao fornecedor" in r.text
        row = order_row(oid)
        assert row["status"] == "confirmed" and row["external_id"] == "CJ-999"
        assert row["actual_cost"] == 42.50 and row["attempts"] == 1
        # custo real entrou no lucro e prejuízo uma vez só
        with db.conn() as conn:
            mv = conn.execute(
                "SELECT amount FROM money_movements WHERE external_ref=?",
                (f"cj-order-{oid}",)).fetchall()
        assert len(mv) == 1 and mv[0]["amount"] == -42.50
        assert "Saiu <b>R$ 42,50</b>" in c.get("/dashboard").text
        # confirmar de novo não duplica
        creates = [x for x in CALLS if x[1].endswith("createOrder")]
        r = c.post(f"/orders/{oid}/confirm", data=FORM, follow_redirects=True)
        assert "já foi enviado" in r.text
        assert len([x for x in CALLS if x[1].endswith("createOrder")]) == len(creates)
        # atualizar traz rastreio, sem duplicar custo
        c.post(f"/orders/{oid}/refresh")
        row = order_row(oid)
        assert row["status"] == "shipped"
        assert row["tracking_number"] == "TRACK123"
        with db.conn() as conn:
            n = conn.execute(
                "SELECT COUNT(*) n FROM money_movements WHERE external_ref=?",
                (f"cj-order-{oid}",)).fetchone()["n"]
        assert n == 1
    finally:
        cj.CLIENT_FACTORY = cj.CJClient
        os.environ.pop("DROPCRUNER_CJ_API_KEY", None)


def test_erro_mantem_rascunho_e_permite_retry():
    os.environ["DROPCRUNER_CJ_API_KEY"] = "chave-de-teste"
    cj.CLIENT_FACTORY = lambda: cj.CJClient(transport=fake_transport)
    MODE["fail"] = True
    try:
        c, oid = make_client("errocj@teste.com")
        r = c.post(f"/orders/{oid}/confirm", data=FORM, follow_redirects=True)
        assert "recusou o pedido" in r.text
        row = order_row(oid)
        assert row["status"] == "error" and row["customer_name"] == "Maria Cliente"
        MODE["fail"] = False
        r = c.post(f"/orders/{oid}/confirm", data={}, follow_redirects=True)
        assert "Pedido enviado ao fornecedor" in r.text
        assert order_row(oid)["attempts"] == 2
    finally:
        MODE["fail"] = False
        cj.CLIENT_FACTORY = cj.CJClient
        os.environ.pop("DROPCRUNER_CJ_API_KEY", None)


if __name__ == "__main__":
    failed = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            try:
                fn()
                print(f"PASS {name}")
            except Exception as e:
                failed += 1
                import traceback
                traceback.print_exc()
                print(f"FAIL {name}: {e}")
    sys.exit(1 if failed else 0)
