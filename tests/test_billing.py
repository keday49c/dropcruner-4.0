"""Billing DropCruner: webhook MP/Stripe, idempotência, cancelamento,
retorno de checkout e dashboard em linguagem simples. Sem cobrança real,
só payloads simulados assinados.

    python tests/test_billing.py
"""

import hashlib
import hmac
import json
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_tmp = tempfile.mkdtemp(prefix="dropcruner-billing-test-")
# dev local http: cookie Secure desligado só nos testes
os.environ["DROPCRUNER_SECURE_COOKIE"] = "0"
os.environ["DROPCRUNER_APP_DB"] = os.path.join(_tmp, "app.db")
os.environ["DROPCRUNER_DB_PATH"] = os.path.join(_tmp, "core.db")
os.environ["DROPCRUNER_BILLING_WEBHOOK_SECRET"] = "test-shared-secret"
os.environ["STRIPE_WEBHOOK_SECRET"] = "whsec_test_secret"
os.environ.pop("DROPCRUNER_MP_ACCESS_TOKEN", None)
os.environ.pop("DROPCRUNER_MP_WEBHOOK_SECRET", None)

from fastapi.testclient import TestClient  # noqa: E402
from app import db  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app, raise_server_exceptions=False)
SHARED = {"X-DropCruner-Billing-Secret": "test-shared-secret"}


def signup(email, lang="pt"):
    c = TestClient(app, raise_server_exceptions=False)
    c.post("/signup", data={"name": "Teste", "email": email,
                            "password": "senha-forte-123",
                            "plan": "free", "lang": lang})
    return c


def plan_of_email(email):
    with db.conn() as c:
        return c.execute("SELECT plan FROM users WHERE email=?",
                         (email,)).fetchone()["plan"]


def ledger_rows(provider=None):
    with db.conn() as c:
        q = "SELECT * FROM billing_ledger"
        args = ()
        if provider:
            q += " WHERE provider=?"
            args = (provider,)
        return [dict(r) for r in c.execute(q, args)]


def stripe_post(payload, secret="whsec_test_secret", ts=None):
    body = json.dumps(payload).encode()
    ts = ts or int(time.time())
    sig = hmac.new(secret.encode(), f"{ts}.".encode() + body,
                   hashlib.sha256).hexdigest()
    return client.post("/billing/webhook", content=body, headers={
        "Content-Type": "application/json",
        "Stripe-Signature": f"t={ts},v1={sig}"})


def test_mp_aprovado_ativa_e_repetido_e_idempotente():
    signup("mp@teste.com")
    payload = {
        "id": 9001, "type": "subscription_preapproval",
        "data": {"id": "pre-123", "status": "authorized",
                 "preapproval_plan_id": "e0f860db23ff43a68fa73d2a7ff3c8fd",
                 "payer_email": "mp@teste.com",
                 "transaction_amount": 79.90, "currency_id": "BRL"}}
    # sem segredo compartilhado não ativa
    bad = client.post("/billing/webhook", json=payload)
    assert bad.status_code == 401 and plan_of_email("mp@teste.com") == "free"
    ok = client.post("/billing/webhook", json=payload, headers=SHARED)
    assert ok.status_code == 200 and ok.json()["activated"] is True
    assert plan_of_email("mp@teste.com") == "pro"
    # mesmo evento de novo: duplicado, sem reaplicar nem duplicar ledger
    again = client.post("/billing/webhook", json=payload, headers=SHARED)
    assert again.json().get("duplicate") is True
    # event_id vem de campos assinados (data.id+status), não do
    # id solto do corpo (9001)
    rows = [r for r in ledger_rows("mercadopago")
            if r["event_id"] == "mp-pre-123-authorized"]
    assert len(rows) == 1 and rows[0]["action"] == "activate"
    assert rows[0]["plan"] == "pro" and rows[0]["amount_cents"] == 7990


def test_mp_assinatura_x_signature():
    signup("mpsig@teste.com")
    os.environ["DROPCRUNER_MP_WEBHOOK_SECRET"] = "mp-webhook-secret"
    try:
        payload = {"id": 9002, "type": "subscription_preapproval",
                   "data": {"id": "pre-456", "status": "authorized",
                            "preapproval_plan_id":
                                "cbc5db9a1d634891bf51c24ad3c6eab1",
                            "payer_email": "mpsig@teste.com"}}
        ts = str(int(time.time()))  # frescor de 5 min exigido
        manifest = f"id:pre-456;request-id:req-1;ts:{ts};"
        sig = hmac.new(b"mp-webhook-secret", manifest.encode(),
                       hashlib.sha256).hexdigest()
        headers = {"x-signature": f"ts={ts},v1={sig}",
                   "x-request-id": "req-1"}
        ok = client.post("/billing/webhook", json=payload, headers=headers)
        assert ok.json()["activated"] is True
        assert plan_of_email("mpsig@teste.com") == "starter"
        # assinatura errada rejeita
        payload["id"] = 9003
        payload["data"]["id"] = "pre-789"
        bad = client.post("/billing/webhook", json=payload, headers={
            "x-signature": f"ts={ts},v1={'0' * 64}",
            "x-request-id": "req-1"})
        assert bad.status_code == 401
    finally:
        os.environ.pop("DROPCRUNER_MP_WEBHOOK_SECRET", None)


def test_stripe_pago_ativa_assinatura_errada_rejeita():
    signup("stripe@teste.com", lang="en")
    payload = {
        "id": "evt_1", "type": "checkout.session.completed",
        "data": {"object": {
            "id": "cs_1", "subscription": "sub_1",
            "payment_status": "paid", "amount_total": 1990,
            "currency": "usd", "customer_email": "stripe@teste.com"}}}
    bad = stripe_post(payload, secret="whsec_errado")
    assert bad.status_code == 401
    assert plan_of_email("stripe@teste.com") == "free"
    ok = stripe_post(payload)
    assert ok.json()["activated"] is True
    assert plan_of_email("stripe@teste.com") == "pro"
    again = stripe_post(payload)
    assert again.json().get("duplicate") is True
    # checkout sem pagamento confirmado não ativa
    signup("stripe2@teste.com", lang="en")
    unpaid = {
        "id": "evt_2", "type": "checkout.session.completed",
        "data": {"object": {
            "id": "cs_2", "subscription": "sub_2",
            "payment_status": "unpaid", "amount_total": 3990,
            "currency": "usd", "customer_email": "stripe2@teste.com"}}}
    r = stripe_post(unpaid)
    assert r.json()["activated"] is False
    assert plan_of_email("stripe2@teste.com") == "free"


def test_cancelamento_volta_free():
    # Stripe: ativa via invoice.paid e cancela via subscription.deleted
    signup("cancel-stripe@teste.com", lang="en")
    paid = {"id": "evt_cancel_1", "type": "invoice.paid",
            "data": {"object": {"id": "in_1", "subscription": "sub_c1",
                                "amount_paid": 990, "currency": "usd",
                                "customer_email":
                                    "cancel-stripe@teste.com"}}}
    assert stripe_post(paid).json()["activated"] is True
    assert plan_of_email("cancel-stripe@teste.com") == "starter"
    payload = {"id": "evt_cancel_2",
               "type": "customer.subscription.deleted",
               "data": {"object": {"id": "sub_c1", "status": "canceled"}}}
    r = stripe_post(payload)
    assert r.json().get("cancelled") is True
    assert plan_of_email("cancel-stripe@teste.com") == "free"
    # MP: ativa e depois preapproval cancelado volta Free
    signup("cancel-mp@teste.com")
    payload = {"id": 9101, "type": "subscription_preapproval",
               "data": {"id": "pre-c1", "status": "authorized",
                        "preapproval_plan_id":
                            "78815360d1284fadb89d045e3d707561",
                        "payer_email": "cancel-mp@teste.com"}}
    r = client.post("/billing/webhook", json=payload, headers=SHARED)
    assert r.json()["activated"] is True
    assert plan_of_email("cancel-mp@teste.com") == "studio"
    payload = {"id": 9102, "type": "subscription_preapproval",
               "data": {"id": "pre-c1", "status": "cancelled",
                        "payer_email": "cancel-mp@teste.com"}}
    r = client.post("/billing/webhook", json=payload, headers=SHARED)
    assert r.json().get("cancelled") is True
    assert plan_of_email("cancel-mp@teste.com") == "free"
    cancels = [row for row in ledger_rows() if row["action"] == "cancel"]
    assert len(cancels) == 2


def test_retorno_checkout_nao_ativa():
    c = signup("retorno@teste.com")
    page = c.get("/billing/return")
    assert page.status_code == 200
    assert "Pagamento em confirmação" in page.text
    assert "libera automaticamente" in page.text
    assert plan_of_email("retorno@teste.com") == "free"
    en = client.get("/billing/return?lang=en")
    assert "Payment being confirmed" in en.text


def test_dashboard_linguagem_simples_pt_en():
    pt = signup("dash-pt@teste.com")
    pt.post("/analyze", data={
        "name": "Mini projetor", "search_volume": 90000,
        "trend_velocity": 85, "cost": 30, "price": 89.90,
        "saturation": 35, "shipping_days": 10})
    text = pt.get("/dashboard").text
    for label in ("Nota do produto", "Lucro e prejuízo",
                  "Verificações automáticas", "Analisar produto"):
        assert label in text, label
    for jargon in ("PAS", "P&L", "P&amp;L", "Tier", "agentes"):
        assert jargon not in text, jargon
    en = signup("dash-en@teste.com", lang="en")
    text = en.get("/dashboard").text
    for label in ("Product score", "Profit and loss", "Automatic checks"):
        assert label in text, label
    assert "PAS" not in text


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
