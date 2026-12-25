"""Checkout ligado à conta: criação por usuário via API (mockada, sem
rede nem chave real), fallback para link estático e webhook ativando a
conta certa mesmo com e-mail pagador diferente.

    python tests/test_checkout.py
"""

import hashlib
import hmac
import json
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_tmp = tempfile.mkdtemp(prefix="dropcruner-checkout-test-")
# dev local http: cookie Secure desligado só nos testes
os.environ["DROPCRUNER_SECURE_COOKIE"] = "0"
os.environ["DROPCRUNER_APP_DB"] = os.path.join(_tmp, "app.db")
os.environ["DROPCRUNER_DB_PATH"] = os.path.join(_tmp, "core.db")
os.environ["DROPCRUNER_BILLING_WEBHOOK_SECRET"] = "test-shared-secret"
os.environ["STRIPE_WEBHOOK_SECRET"] = "whsec_test_secret"
os.environ["DROPCRUNER_BASE_URL"] = "https://dropcruner.lamayoai.com"
for var in ("DROPCRUNER_MP_ACCESS_TOKEN", "DROPCRUNER_MP_WEBHOOK_SECRET",
            "DROPCRUNER_STRIPE_SECRET_KEY", "STRIPE_SECRET_KEY",
            "CHECKOUT_MP_STARTER", "CHECKOUT_MP_PRO", "CHECKOUT_MP_STUDIO",
            "CHECKOUT_STRIPE_STARTER", "CHECKOUT_STRIPE_PRO",
            "CHECKOUT_STRIPE_STUDIO"):
    os.environ.pop(var, None)

from fastapi.testclient import TestClient  # noqa: E402
from app import billing, db  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app, raise_server_exceptions=False)
SHARED = {"X-DropCruner-Billing-Secret": "test-shared-secret"}


def signup(email, lang="pt"):
    c = TestClient(app, raise_server_exceptions=False)
    c.post("/signup", data={"name": "Teste", "email": email,
                            "password": "senha-forte-123",
                            "plan": "free", "lang": lang})
    return c


def user_row(email):
    with db.conn() as c:
        return dict(c.execute("SELECT id, plan FROM users WHERE email=?",
                              (email,)).fetchone())


def stripe_post(payload):
    body = json.dumps(payload).encode()
    ts = int(time.time())
    sig = hmac.new(b"whsec_test_secret", f"{ts}.".encode() + body,
                   hashlib.sha256).hexdigest()
    return client.post("/billing/webhook", content=body, headers={
        "Content-Type": "application/json",
        "Stripe-Signature": f"t={ts},v1={sig}"})


def test_checkout_pt_cria_preapproval_com_referencia_da_conta():
    c = signup("conta-pt@teste.com")
    uid = user_row("conta-pt@teste.com")["id"]
    calls = []
    real = billing._mp_api_post

    def fake_mp(path, token, payload):
        calls.append((path, token, payload))
        return {"id": "pre-novo-1",
                "init_point": "https://mp.exemplo/checkout/pre-novo-1"}

    billing._mp_api_post = fake_mp
    os.environ["DROPCRUNER_MP_ACCESS_TOKEN"] = "token-de-teste"
    try:
        r = c.get("/billing/checkout?plan=pro", follow_redirects=False)
    finally:
        billing._mp_api_post = real
        os.environ.pop("DROPCRUNER_MP_ACCESS_TOKEN", None)
    assert r.status_code == 303
    assert r.headers["location"] == "https://mp.exemplo/checkout/pre-novo-1"
    assert len(calls) == 1
    path, _token, payload = calls[0]
    assert path == "/preapproval"
    assert payload["external_reference"] == f"dc:{uid}:pro"
    assert payload["payer_email"] == "conta-pt@teste.com"
    assert payload["preapproval_plan_id"] == \
        "e0f860db23ff43a68fa73d2a7ff3c8fd"
    assert payload["back_url"].endswith("/billing/return")
    # checkout criado não ativa nada: plano só após confirmação
    assert user_row("conta-pt@teste.com")["plan"] == "free"
    with db.conn() as conn:
        sub = conn.execute(
            "SELECT external_id, status FROM subscriptions"
            " WHERE user_id=? ORDER BY id DESC LIMIT 1", (uid,)).fetchone()
    assert sub["external_id"] == "pre-novo-1" and sub["status"] == "pending"


def test_checkout_en_cria_session_com_client_reference():
    c = signup("conta-en@teste.com", lang="en")
    uid = user_row("conta-en@teste.com")["id"]
    calls = []
    real = billing._stripe_api_post

    def fake_stripe(path, secret, form):
        calls.append((path, secret, form))
        return {"id": "cs_novo_1", "url": "https://stripe.exemplo/cs_1"}

    billing._stripe_api_post = fake_stripe
    os.environ["DROPCRUNER_STRIPE_SECRET_KEY"] = "sk_test_fake"
    try:
        r = c.get("/billing/checkout?plan=starter",
                  follow_redirects=False)
    finally:
        billing._stripe_api_post = real
        os.environ.pop("DROPCRUNER_STRIPE_SECRET_KEY", None)
    assert r.status_code == 303
    assert r.headers["location"] == "https://stripe.exemplo/cs_1"
    assert len(calls) == 1
    path, _secret, form = calls[0]
    assert path == "/v1/checkout/sessions"
    assert form["mode"] == "subscription"
    assert form["client_reference_id"] == str(uid)
    assert form["metadata[user_id]"] == str(uid)
    assert form["metadata[plan]"] == "starter"
    assert form["subscription_data[metadata][user_id]"] == str(uid)
    assert form["customer_email"] == "conta-en@teste.com"
    assert form["success_url"].endswith("/billing/return?lang=en")
    assert form["cancel_url"].endswith("/pricing?lang=en")
    assert form["line_items[0][price_data][unit_amount]"] == "990"
    assert form["line_items[0][price_data][currency]"] == "usd"
    assert user_row("conta-en@teste.com")["plan"] == "free"


def test_sem_credencial_cai_no_link_estatico():
    c = signup("estatico@teste.com")
    os.environ["CHECKOUT_MP_PRO"] = "https://mp.exemplo/plano-pro"
    try:
        r = c.get("/billing/checkout?plan=pro", follow_redirects=False)
    finally:
        os.environ.pop("CHECKOUT_MP_PRO", None)
    assert r.status_code == 303
    assert r.headers["location"] == "https://mp.exemplo/plano-pro"
    # sem credencial e sem link: página simples, sem cobrança inventada
    r = c.get("/billing/checkout?plan=pro")
    assert r.status_code == 200
    assert "nenhum valor foi cobrado" in r.text


def test_erro_de_api_mensagem_simples_sem_vazar_detalhe():
    c = signup("erro-api@teste.com")
    real = billing._mp_api_post

    def boom(path, token, payload):
        raise RuntimeError("detalhe interno com token secreto")

    billing._mp_api_post = boom
    os.environ["DROPCRUNER_MP_ACCESS_TOKEN"] = "token-de-teste"
    try:
        r = c.get("/billing/checkout?plan=starter")
    finally:
        billing._mp_api_post = real
        os.environ.pop("DROPCRUNER_MP_ACCESS_TOKEN", None)
    assert r.status_code == 200
    assert "Não conseguimos abrir a página de pagamento" in r.text
    assert "nenhum valor foi cobrado" in r.text
    assert "detalhe interno" not in r.text
    assert "token-de-teste" not in r.text
    assert user_row("erro-api@teste.com")["plan"] == "free"


def test_webhook_mp_referencia_ativa_conta_certa_email_diferente():
    signup("dona-da-conta@teste.com")
    signup("outra-pessoa@teste.com")
    uid = user_row("dona-da-conta@teste.com")["id"]
    payload = {
        "id": 9201, "type": "subscription_preapproval",
        "data": {"id": "pre-ref-1", "status": "authorized",
                 "preapproval_plan_id": "e0f860db23ff43a68fa73d2a7ff3c8fd",
                 "payer_email": "outra-pessoa@teste.com",
                 "external_reference": f"dc:{uid}:pro",
                 "transaction_amount": 79.90, "currency_id": "BRL"}}
    r = client.post("/billing/webhook", json=payload, headers=SHARED)
    assert r.status_code == 200 and r.json()["activated"] is True
    # ativa a conta da referência, não a do e-mail pagador
    assert user_row("dona-da-conta@teste.com")["plan"] == "pro"
    assert user_row("outra-pessoa@teste.com")["plan"] == "free"
    with db.conn() as conn:
        row = conn.execute(
            "SELECT user_id FROM billing_ledger WHERE event_id='mp-pre-ref-1-authorized'"
        ).fetchone()
    assert row["user_id"] == uid


def test_webhook_stripe_referencia_ativa_conta_certa_email_diferente():
    signup("dona-en@teste.com", lang="en")
    signup("pagador-en@teste.com", lang="en")
    uid = user_row("dona-en@teste.com")["id"]
    payload = {
        "id": "evt_ref_1", "type": "checkout.session.completed",
        "data": {"object": {
            "id": "cs_ref_1", "subscription": "sub_ref_1",
            "payment_status": "paid", "amount_total": 3990,
            "currency": "usd",
            "customer_email": "pagador-en@teste.com",
            "client_reference_id": str(uid),
            "metadata": {"user_id": str(uid), "plan": "studio"}}}}
    r = stripe_post(payload)
    assert r.status_code == 200 and r.json()["activated"] is True
    assert user_row("dona-en@teste.com")["plan"] == "studio"
    assert user_row("pagador-en@teste.com")["plan"] == "free"


def test_referencia_de_conta_inexistente_nao_ativa_outra_conta():
    signup("vitima@teste.com")
    payload = {
        "id": 9202, "type": "subscription_preapproval",
        "data": {"id": "pre-ref-x", "status": "authorized",
                 "preapproval_plan_id": "cbc5db9a1d634891bf51c24ad3c6eab1",
                 "payer_email": "vitima@teste.com",
                 "external_reference": "dc:999999:starter"}}
    r = client.post("/billing/webhook", json=payload, headers=SHARED)
    # referência aponta para conta que não existe: não ativa pelo e-mail
    assert r.status_code == 404
    assert user_row("vitima@teste.com")["plan"] == "free"
    # Stripe idem: client_reference_id desconhecido não ativa o pagador
    payload = {
        "id": "evt_ref_x", "type": "checkout.session.completed",
        "data": {"object": {
            "id": "cs_ref_x", "subscription": "sub_ref_x",
            "payment_status": "paid", "amount_total": 990,
            "currency": "usd", "customer_email": "vitima@teste.com",
            "client_reference_id": "999999",
            "metadata": {"user_id": "999999", "plan": "starter"}}}}
    r = stripe_post(payload)
    assert r.status_code == 404
    assert user_row("vitima@teste.com")["plan"] == "free"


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
