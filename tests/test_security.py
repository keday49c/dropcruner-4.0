"""Correções da auditoria de segurança/UX do DropCruner.

    python tests/test_security.py
"""

import hashlib
import hmac
import json
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_tmp = tempfile.mkdtemp(prefix="dropcruner-sec-test-")
os.environ["DROPCRUNER_SECURE_COOKIE"] = "0"  # dev local http
os.environ["DROPCRUNER_APP_DB"] = os.path.join(_tmp, "app.db")
os.environ["DROPCRUNER_DB_PATH"] = os.path.join(_tmp, "core.db")
os.environ["DROPCRUNER_BILLING_WEBHOOK_SECRET"] = "test-shared-secret"
for var in ("DROPCRUNER_AZURE_OPENAI_ENDPOINT",
            "DROPCRUNER_AZURE_OPENAI_API_KEY",
            "DROPCRUNER_MP_ACCESS_TOKEN",
            "DROPCRUNER_MP_WEBHOOK_SECRET",
            "DROPCRUNER_ENCRYPTION_KEY"):
    os.environ.pop(var, None)

from fastapi.testclient import TestClient  # noqa: E402
from app import billing, db, main as main_mod  # noqa: E402
from app.main import app  # noqa: E402
from app.security import dummy_password_hash, verify_password  # noqa: E402

SHARED = {"X-DropCruner-Billing-Secret": "test-shared-secret"}


def signup(email, lang="pt", password="senha-forte-123"):
    c = TestClient(app, raise_server_exceptions=False)
    r = c.post("/signup", data={"name": "Teste", "email": email,
                                "password": password, "plan": "free",
                                "lang": lang}, follow_redirects=False)
    assert r.status_code == 303, r.text
    return c


def user_row(email):
    with db.conn() as c:
        row = c.execute("SELECT * FROM users WHERE email=?",
                        (email,)).fetchone()
        return dict(row) if row else None


def test_simulador_cookie_incrementa_e_bloqueia_quarta():
    main_mod._sim_ip_hits.clear()
    c = TestClient(app, raise_server_exceptions=False)
    for expected in ("1", "2", "3"):
        r = c.post("/simulador", data={"example": "bom"})
        assert '<div class="sim-score">' in r.text
        # simula reinício do servidor / poda: some a contagem por
        # IP, o cookie sozinho precisa continuar incrementando
        main_mod._sim_ip_hits.clear()
        assert c.cookies.get("dc_sim_used") == expected, c.cookies
    r = c.post("/simulador", data={"example": "bom"})
    assert '<div class="sim-score">' not in r.text
    assert "simulações grátis acabaram" in r.text or \
        "Você usou suas simulações grátis" in r.text
    print("PASS cookie incrementa sem servidor e bloqueia a 4ª")


def test_simulador_ip_atras_do_caddy_sem_forjar_xff():
    main_mod._sim_ip_hits.clear()
    # primeiro XFF forjado muda a cada vez; o último (acrescentado
    # pelo Caddy) é o IP real e é ele que conta
    for i in range(3):
        c = TestClient(app, raise_server_exceptions=False)
        r = c.post("/simulador", data={"example": "medio"},
                   headers={"x-forwarded-for":
                            f"1.2.3.{i}, 9.9.9.9"})
        assert '<div class="sim-score">' in r.text
    c = TestClient(app, raise_server_exceptions=False)
    r = c.post("/simulador", data={"example": "medio"},
               headers={"x-forwarded-for": "5.5.5.5, 9.9.9.9"})
    assert '<div class="sim-score">' not in r.text
    # poda: hits velhos somem do dict
    main_mod._sim_ip_hits["8.8.8.8"] = [time.time() - 25 * 3600]
    main_mod._sim_prune(time.time())
    assert "8.8.8.8" not in main_mod._sim_ip_hits
    print("PASS IP real é o último XFF; dict podado")


def test_simulador_logado_conta_quota():
    c = signup("sim-logado@teste.com")
    uid = user_row("sim-logado@teste.com")["id"]
    before = db.usage_count(uid, "pas_analysis")
    r = c.post("/simulador", data={"example": "bom"})
    assert '<div class="sim-score">' in r.text
    assert db.usage_count(uid, "pas_analysis") == before + 1
    # sem cérebro configurado: nota calculada, sem custo externo
    assert "nota calculada" in r.text
    assert db.usage_count(uid, "brain_call") == 0
    # nav logado mostra Painel/Sair
    assert ">Painel<" in r.text and ">Sair<" in r.text
    print("PASS simulador logado conta quota, sem custo externo")


def test_moeda_e_nav_por_idioma():
    pt = signup("moeda-pt@teste.com")
    pt.post("/analyze", data={"name": "Produto moeda",
                              "budget_chip": "100"})
    with db.conn() as c:
        cid = c.execute(
            "SELECT id FROM candidates WHERE user_id=?",
            (user_row("moeda-pt@teste.com")["id"],)).fetchone()["id"]
    pt.post("/money/record", data={"candidate_id": cid, "kind": "sale",
                                   "amount": "1234.56"})
    dash = pt.get("/dashboard").text
    assert "Entrou <b>R$ 1.234,56</b>" in dash
    assert "$1234" not in dash and "<b>$" not in dash
    en = signup("moeda-en@teste.com", lang="en")
    home_en = en.get("/?lang=en").text
    assert "Free simulator" in home_en and "Simulador grátis" not in home_en
    assert "No profit promises" in home_en
    assert ">Dashboard<" in home_en and ">Log out<" in home_en
    dash_en = en.get("/dashboard").text
    assert "Profit and loss" in dash_en
    # pricing logado: Assinar vai direto pro checkout
    pricing = pt.get("/pricing").text
    assert 'href="/billing/checkout?plan=pro"' in pricing
    anon = TestClient(app, raise_server_exceptions=False)
    assert 'href="/signup?plan=pro&lang=pt"' in anon.get("/pricing").text
    print("PASS moeda/nav/rodapé por idioma; Assinar logado = checkout")


def test_headers_e_docs_desligados():
    c = TestClient(app, raise_server_exceptions=False)
    r = c.get("/")
    assert r.headers["strict-transport-security"].startswith("max-age=")
    csp = r.headers["content-security-policy"]
    assert "default-src 'self'" in csp
    assert "frame-ancestors 'none'" in csp
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["x-content-type-options"] == "nosniff"
    assert "referrer-policy" in r.headers
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert c.get(path).status_code == 404, path
    # título sem duplicar, favicon e robots
    assert "DropCruner — DropCruner" not in r.text
    assert 'rel="icon"' in r.text
    assert c.get("/favicon.svg").status_code == 200
    robots = c.get("/robots.txt")
    assert robots.status_code == 200 and "Disallow: /dashboard" in robots.text
    print("PASS headers, docs desligados, favicon/robots/título")


def test_signup_nunca_admin_e_criptografia_fail_closed():
    os.environ["DROPCRUNER_ADMIN_EMAIL"] = "pre-cadastro@teste.com"
    try:
        signup("pre-cadastro@teste.com")
    finally:
        os.environ.pop("DROPCRUNER_ADMIN_EMAIL", None)
    assert user_row("pre-cadastro@teste.com")["is_admin"] == 0
    # conta admin existente permanece
    with db.conn() as c:
        c.execute("UPDATE users SET is_admin=1 WHERE email=?",
                  ("pre-cadastro@teste.com",))
    signup("outro-cadastro@teste.com")
    assert user_row("pre-cadastro@teste.com")["is_admin"] == 1
    assert user_row("outro-cadastro@teste.com")["is_admin"] == 0
    # sem chave: token Shopify recusado, nada gravado
    c = signup("loja-sem-chave@teste.com")
    r = c.post("/stores/connect", data={
        "domain": "minhaloja.myshopify.com",
        "access_token": "shpat_segredo"}, follow_redirects=True)
    assert "não guardamos sua chave" in r.text
    with db.conn() as conn:
        assert conn.execute(
            "SELECT COUNT(*) AS n FROM stores WHERE user_id=?",
            (user_row("loja-sem-chave@teste.com")["id"],)
        ).fetchone()["n"] == 0
    # domínio fora de *.myshopify.com recusado
    for bad in ("evil.com", "loja.myshopify.com.evil.com",
                "https://loja.myshopify.com@evil.com"):
        r = c.post("/stores/connect", data={"domain": bad},
                   follow_redirects=True)
        assert "Endereço de loja inválido" in r.text, bad
    # com chave: conecta e o token não fica em claro no banco
    from cryptography.fernet import Fernet
    os.environ["DROPCRUNER_ENCRYPTION_KEY"] = Fernet.generate_key().decode()
    try:
        r = c.post("/stores/connect", data={
            "domain": "minhaloja.myshopify.com",
            "access_token": "shpat_segredo"}, follow_redirects=True)
        assert "minhaloja.myshopify.com" in r.text
        assert "shpat_segredo" not in r.text
        with db.conn() as conn:
            stored = conn.execute(
                "SELECT access_token_enc FROM stores WHERE user_id=?",
                (user_row("loja-sem-chave@teste.com")["id"],)
            ).fetchone()["access_token_enc"]
        assert stored and "shpat_segredo" not in stored
    finally:
        os.environ.pop("DROPCRUNER_ENCRYPTION_KEY", None)
    print("PASS signup sem admin; token só com criptografia; domínio validado")


def test_rate_limit_auth_e_dummy_hash():
    main_mod._rate_hits.clear()
    # dummy hash: verificação custa igual e sempre falha
    assert verify_password("qualquer", dummy_password_hash()) is False
    c = TestClient(app, raise_server_exceptions=False)
    # mensagens específicas mantidas (UX do David) sob rate limit
    r = c.post("/login", data={"email": "ninguem-rl@teste.com",
                               "password": "senha-123456"},
               follow_redirects=False)
    assert "no_account" in r.headers["location"]
    for _ in range(14):
        c.post("/login", data={"email": "ninguem-rl@teste.com",
                               "password": "senha-123456"},
               follow_redirects=False)
    r = c.post("/login", data={"email": "ninguem-rl@teste.com",
                               "password": "senha-123456"},
               follow_redirects=False)
    from urllib.parse import unquote_plus
    assert "Muitas tentativas" in unquote_plus(r.headers["location"])
    # poda do dict de rate limit
    main_mod._rate_hits[("login", "1.1.1.1", "velho@teste.com")] = \
        [time.time() - 7200]
    main_mod._prune_rate(time.time())
    assert ("login", "1.1.1.1", "velho@teste.com") not in \
        main_mod._rate_hits
    # limites de signup/forgot/reset existem e podam
    for action in ("signup", "forgot", "reset"):
        assert action in main_mod.RATE_LIMITS
    print("PASS rate limit login IP+e-mail com poda; dummy hash")


def test_csrf_e_logout_so_post():
    c = signup("csrf@teste.com")
    r = c.post("/analyze", data={"name": "Produto CSRF",
                                 "budget_chip": "100"},
               headers={"Origin": "https://site-malicioso.example"},
               follow_redirects=False)
    assert r.status_code == 403
    r = c.post("/analyze", data={"name": "Produto CSRF",
                                 "budget_chip": "100"},
               headers={"Sec-Fetch-Site": "cross-site"},
               follow_redirects=False)
    assert r.status_code == 403
    r = c.post("/analyze", data={"name": "Produto CSRF",
                                 "budget_chip": "100"},
               headers={"Origin": "http://testserver",
                        "Sec-Fetch-Site": "same-origin"},
               follow_redirects=False)
    assert r.status_code == 303
    # webhook sem sessão não é bloqueado pelo CSRF (401 do billing)
    anon = TestClient(app, raise_server_exceptions=False)
    r = anon.post("/billing/webhook", json={"email": "x@teste.com"},
                  headers={"Origin": "https://mercadopago.example"})
    assert r.status_code == 401
    # logout GET não derruba; POST derruba
    assert c.get("/logout", follow_redirects=False).status_code == 405
    assert c.get("/dashboard").status_code == 200
    assert c.post("/logout", follow_redirects=False).status_code == 303
    assert c.get("/dashboard", follow_redirects=False).status_code == 303
    print("PASS CSRF Origin/Sec-Fetch-Site; logout só POST")


def _mp_signed(payload, secret, ts=None, request_id="req-1"):
    ts = str(ts or int(time.time()))
    data_id = str(payload["data"]["id"])
    manifest = f"id:{data_id};request-id:{request_id};ts:{ts};"
    sig = hmac.new(secret.encode(), manifest.encode(),
                   hashlib.sha256).hexdigest()
    return {"x-signature": f"ts={ts},v1={sig}",
            "x-request-id": request_id}


def test_mp_webhook_assinatura_frescor_quote_e_replay():
    signup("mp-sec@teste.com")
    os.environ["DROPCRUNER_MP_WEBHOOK_SECRET"] = "mp-secret-teste"
    os.environ["DROPCRUNER_MP_ACCESS_TOKEN"] = "token-teste"
    fetched_paths = []
    real_fetch = billing._mp_fetch

    def fake_fetch(path, token):
        fetched_paths.append(path)
        return {"id": "pre-sec-1", "status": "authorized",
                "preapproval_plan_id":
                    "cbc5db9a1d634891bf51c24ad3c6eab1",
                "payer_email": "mp-sec@teste.com"}
    billing._mp_fetch = fake_fetch
    client = TestClient(app, raise_server_exceptions=False)
    try:
        payload = {"id": 1, "type": "subscription_preapproval",
                   "data": {"id": "pre/sec?x=1"}}
        # assinatura errada: 401 mesmo com token, sem consultar API
        bad = client.post("/billing/webhook", json=payload, headers={
            "x-signature": f"ts={int(time.time())},v1={'0' * 64}",
            "x-request-id": "req-1"})
        assert bad.status_code == 401 and fetched_paths == []
        # ts velho: assinatura certa mas fora dos 5 min -> 401
        stale = _mp_signed(payload, "mp-secret-teste",
                           ts=int(time.time()) - 3600)
        assert client.post("/billing/webhook", json=payload,
                           headers=stale).status_code == 401
        # válida: data_id quoted no caminho da API
        headers = _mp_signed(payload, "mp-secret-teste")
        ok = client.post("/billing/webhook", json=payload,
                         headers=headers)
        assert ok.json()["activated"] is True, ok.text
        assert fetched_paths == ["/preapproval/pre%2Fsec%3Fx%3D1"], \
            fetched_paths
        assert user_row("mp-sec@teste.com")["plan"] == "starter"
        # replay com id do corpo trocado: event_id é de campos
        # assinados, continua duplicado
        payload2 = dict(payload, id=999999)
        again = client.post("/billing/webhook", json=payload2,
                            headers=headers)
        assert again.json().get("duplicate") is True
    finally:
        billing._mp_fetch = real_fetch
        os.environ.pop("DROPCRUNER_MP_WEBHOOK_SECRET", None)
        os.environ.pop("DROPCRUNER_MP_ACCESS_TOKEN", None)
    print("PASS MP: assinatura sempre, frescor 5min, quote, replay duplicado")


def test_cancel_so_com_external_id_da_assinatura_ativa():
    signup("cancel-sec@teste.com")
    client = TestClient(app, raise_server_exceptions=False)
    ok = client.post("/billing/webhook", json={
        "email": "cancel-sec@teste.com", "plan": "pro",
        "provider": "mercadopago", "external_id": "pre-ativa-1",
        "status": "approved"}, headers=SHARED)
    assert ok.json()["activated"] is True
    # e-mail sozinho (sem external_id) não cancela
    r = client.post("/billing/webhook", json={
        "email": "cancel-sec@teste.com", "plan": "pro",
        "provider": "mercadopago", "status": "cancelled",
        "event_id": "cancel-email-sozinho"}, headers=SHARED)
    assert r.json().get("cancelled") is False
    assert user_row("cancel-sec@teste.com")["plan"] == "pro"
    # external_id de outra assinatura também não
    r = client.post("/billing/webhook", json={
        "email": "cancel-sec@teste.com", "plan": "pro",
        "provider": "mercadopago", "external_id": "pre-de-outro",
        "status": "cancelled", "event_id": "cancel-outro"},
        headers=SHARED)
    assert r.json().get("cancelled") is False
    assert user_row("cancel-sec@teste.com")["plan"] == "pro"
    # external_id que casa com a assinatura ativa cancela
    r = client.post("/billing/webhook", json={
        "email": "cancel-sec@teste.com", "plan": "pro",
        "provider": "mercadopago", "external_id": "pre-ativa-1",
        "status": "cancelled", "event_id": "cancel-certo"},
        headers=SHARED)
    assert r.json().get("cancelled") is True
    assert user_row("cancel-sec@teste.com")["plan"] == "free"
    print("PASS cancel só com external_id da assinatura ativa")


def test_cookie_secure_padrao_e_urls_https():
    os.environ.pop("DROPCRUNER_SECURE_COOKIE", None)
    try:
        c = TestClient(app, raise_server_exceptions=False)
        r = c.post("/signup", data={
            "name": "Secure", "email": "secure-cookie@teste.com",
            "password": "senha-forte-123", "plan": "free",
            "lang": "pt"}, follow_redirects=False)
        assert "Secure" in r.headers.get("set-cookie", "")
        assert main_mod.secure_cookie() is True
        os.environ["DROPCRUNER_SECURE_COOKIE"] = "0"
        assert main_mod.secure_cookie() is False
    finally:
        os.environ["DROPCRUNER_SECURE_COOKIE"] = "0"
    # checkout estático http não vira redirect
    os.environ["CHECKOUT_MP_PRO"] = "http://inseguro.example/pro"
    try:
        assert main_mod.checkout_url("pro", "pt") == ""
        os.environ["CHECKOUT_MP_PRO"] = "https://seguro.example/pro"
        assert main_mod.checkout_url("pro", "pt").startswith("https://")
    finally:
        os.environ.pop("CHECKOUT_MP_PRO", None)
    # rastreio http não vira link no dashboard
    c = signup("tracking@teste.com")
    uid = user_row("tracking@teste.com")["id"]
    with db.conn() as conn:
        conn.execute(
            "INSERT INTO purchase_orders (user_id, supplier, quantity,"
            " unit_cost, status, tracking_number, tracking_url,"
            " created_at, updated_at) VALUES (?, 'cj', 1, 10, 'shipped',"
            " 'BR123', 'http://inseguro.example/rastreio', ?, ?)",
            (uid, db.now_iso(), db.now_iso()))
    dash = c.get("/dashboard").text
    assert "BR123" in dash
    assert 'href=\'http://inseguro.example' not in dash
    assert 'href="http://inseguro.example' not in dash
    print("PASS cookie Secure padrão; checkout/rastreio só https")


def test_validacao_numerica_e_senha_maxima():
    c = signup("numeros@teste.com")
    uid = user_row("numeros@teste.com")["id"]
    with db.conn() as conn:
        before = conn.execute(
            "SELECT COUNT(*) AS n FROM candidates WHERE user_id=?",
            (uid,)).fetchone()["n"]
    for data in ({"name": "X", "budget": "inf"},
                 {"name": "X", "budget": "nan"},
                 {"name": "X", "budget": "-50"},
                 {"name": "X", "budget": "999999999"},
                 {"name": "X", "budget_chip": "100", "price": "-1"},
                 {"name": "X", "budget_chip": "100",
                  "trend_velocity": "101"}):
        r = c.post("/analyze", data=data, follow_redirects=True)
        assert "não vale" in r.text, data
    with db.conn() as conn:
        after = conn.execute(
            "SELECT COUNT(*) AS n FROM candidates WHERE user_id=?",
            (uid,)).fetchone()["n"]
    assert after == before
    # simulador: número inválido não conta simulação
    main_mod._sim_ip_hits.clear()
    anon = TestClient(app, raise_server_exceptions=False)
    r = anon.post("/simulador", data={"name": "X", "budget": "inf"})
    assert "não vale" in r.text
    assert anon.cookies.get("dc_sim_used") is None
    # quantidade do pedido com teto
    c.post("/analyze", data={"name": "Produto qtd",
                             "budget_chip": "100"})
    with db.conn() as conn:
        cid = conn.execute(
            "SELECT id FROM candidates WHERE user_id=? ORDER BY id DESC",
            (uid,)).fetchone()["id"]
    for qty in ("0", "1001"):
        r = c.post("/orders/cj/draft",
                   data={"candidate_id": cid, "quantity": qty},
                   follow_redirects=True)
        assert "Quantidade inválida" in r.text
    # senha acima de 128 recusada no cadastro e no reset
    anon2 = TestClient(app, raise_server_exceptions=False)
    r = anon2.post("/signup", data={
        "name": "Longa", "email": "senha-longa@teste.com",
        "password": "a" * 129, "plan": "free", "lang": "pt"},
        follow_redirects=False)
    assert "no máximo 128" in r.headers["location"] or \
        "m%C3%A1ximo+128" in r.headers["location"]
    assert user_row("senha-longa@teste.com") is None
    print("PASS validação numérica finita/tetos; senha máx 128")


def test_sqlite_wal_e_arquivos_do_repo():
    with db.conn() as c:
        mode = c.execute("PRAGMA journal_mode").fetchone()[0]
        busy = c.execute("PRAGMA busy_timeout").fetchone()[0]
    assert mode.lower() == "wal", mode
    assert busy == 5000, busy
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    dockerignore = open(os.path.join(root, ".dockerignore")).read()
    gitignore = open(os.path.join(root, ".gitignore")).read()
    for needle in ("data/", "*.db", ".env"):
        assert needle in dockerignore, needle
        assert needle in gitignore, needle
    print("PASS SQLite WAL+busy_timeout; .dockerignore/.gitignore")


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
