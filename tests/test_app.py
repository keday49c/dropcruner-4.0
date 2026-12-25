"""Teste ponta a ponta da Fase 1 comercial, sem chave externa.

    python tests/test_app.py
"""

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_tmp = tempfile.mkdtemp(prefix="dropcruner-app-test-")
# dev local http: cookie Secure desligado só nos testes
os.environ["DROPCRUNER_SECURE_COOKIE"] = "0"
os.environ["DROPCRUNER_APP_DB"] = os.path.join(_tmp, "app.db")
os.environ["DROPCRUNER_DB_PATH"] = os.path.join(_tmp, "core.db")
os.environ["DROPCRUNER_BILLING_WEBHOOK_SECRET"] = "test-secret"
# chave Fernet de teste gerada na hora (não é segredo real)
from cryptography.fernet import Fernet as _Fernet
os.environ["DROPCRUNER_ENCRYPTION_KEY"] = _Fernet.generate_key().decode()

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402

client = TestClient(app, raise_server_exceptions=False)


def test_fluxo_comercial_completo():
    # landing + preços aprovados
    home = client.get("/")
    assert home.status_code == 200 and "R$ 39,90" in home.text
    # GPT-6.3 em destaque logo após o hero, linguagem simples, sem promessa
    assert "Powered by GPT-6.3" in home.text
    assert "cérebro do DropCruner" in home.text and "Sem promessa" in home.text
    assert home.text.index("GPT-6.3") < home.text.index("Como o DropCruner ajuda")
    home_en = client.get("/?lang=en")
    assert "US$ 19.90" in home_en.text
    assert "Powered by GPT-6.3" in home_en.text
    assert "brain behind DropCruner" in home_en.text
    assert "No profit" in home_en.text
    assert home_en.text.index("GPT-6.3") < home_en.text.index("How DropCruner helps")

    # cadastro nasce Free mesmo pedindo Pro
    r = client.post("/signup", data={
        "name": "Cliente Teste", "email": "cliente@teste.com",
        "password": "senha-forte-123", "plan": "pro", "lang": "pt",
    }, follow_redirects=False)
    assert r.status_code == 303
    dash = client.get("/dashboard")
    assert dash.status_code == 200 and "Free" in dash.text

    # análise PAS consome quota e cria candidato
    r = client.post("/analyze", data={
        "name": "Mini projetor", "search_volume": 90000,
        "trend_velocity": 85, "cost": 30, "price": 89.90,
        "saturation": 35, "shipping_days": 10,
    }, follow_redirects=True)
    assert "72" in r.text and "Mini projetor" in r.text

    # conectar loja (token criptografado, nunca exibido)
    r = client.post("/stores/connect", data={
        "domain": "minhaloja.myshopify.com", "access_token": "shpat_segredo",
    }, follow_redirects=True)
    assert "minhaloja.myshopify.com" in r.text
    assert "shpat_segredo" not in r.text

    # pedido CJ: rascunho -> confirmação de 1 clique
    from app import db
    with db.conn() as c:
        cand_id = c.execute("SELECT id FROM candidates LIMIT 1").fetchone()["id"]
    client.post("/orders/cj/draft", data={"candidate_id": cand_id})
    with db.conn() as c:
        order = dict(c.execute("SELECT * FROM purchase_orders LIMIT 1").fetchone())
    assert order["status"] == "draft" and order["supplier"] == "cj"
    # sem credencial CJ configurada, confirmar NÃO envia nem finge envio:
    # o pedido fica guardado como rascunho (envio real em tests/test_cj.py)
    r = client.post(f"/orders/{order['id']}/confirm", follow_redirects=True)
    assert "ainda não conectado" in r.text or "Faltam dados" in r.text
    with db.conn() as c:
        status = c.execute(
            "SELECT status FROM purchase_orders WHERE id=?",
            (order["id"],)).fetchone()["status"]
    assert status == "draft"

    # billing: sem segredo não ativa; com confirmação ativa o Pro
    bad = client.post("/billing/webhook", json={
        "email": "cliente@teste.com", "plan": "pro", "status": "approved"})
    assert bad.status_code == 401
    ok = client.post("/billing/webhook", json={
        "email": "cliente@teste.com", "plan": "pro",
        "provider": "mercadopago", "external_id": "mp-123",
        "status": "approved",
    }, headers={"X-DropCruner-Billing-Secret": "test-secret"})
    assert ok.json()["activated"] is True
    assert "Pro" in client.get("/dashboard").text

    # isolamento: outro cliente não vê candidato alheio
    other = TestClient(app, raise_server_exceptions=False)
    other.post("/signup", data={
        "name": "Outro", "email": "outro@teste.com",
        "password": "senha-forte-456", "plan": "free", "lang": "pt",
    })
    assert "Mini projetor" not in other.get("/dashboard").text


def test_admin():
    admin = TestClient(app, raise_server_exceptions=False)
    admin.post("/signup", data={
        "name": "Admin", "email": "admin@teste.com",
        "password": "senha-admin-123", "plan": "free", "lang": "pt",
    })
    # cadastro nunca concede admin; a conta admin existente é
    # promovida direto no banco (como a do David em produção)
    assert "Pagantes" not in admin.get("/admin").text
    from app import db
    with db.conn() as c:
        c.execute("UPDATE users SET is_admin=1 WHERE email=?",
                  ("admin@teste.com",))
    page = admin.get("/admin")
    assert page.status_code == 200 and "Pagantes" in page.text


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
