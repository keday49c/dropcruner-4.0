"""Testes de conta: cadastro, login, logout e recuperação de senha.

    python tests/test_auth.py
"""

import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote_plus

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_tmp = tempfile.mkdtemp(prefix="dropcruner-auth-test-")
# dev local http: cookie Secure desligado só nos testes
os.environ["DROPCRUNER_SECURE_COOKIE"] = "0"
os.environ["DROPCRUNER_APP_DB"] = os.path.join(_tmp, "app.db")
os.environ["DROPCRUNER_DB_PATH"] = os.path.join(_tmp, "core.db")
os.environ.pop("DROPCRUNER_SMTP_HOST", None)

from fastapi.testclient import TestClient  # noqa: E402
from app import db, main  # noqa: E402
from app.security import token_hash  # noqa: E402

app = main.app


def signup(client, email, password="senha-forte-123"):
    return client.post("/signup", data={
        "name": "Teste", "email": email, "password": password,
        "plan": "free", "lang": "pt",
    }, follow_redirects=False)


def test_signup_duplicado_mensagem_certa():
    c = TestClient(app, raise_server_exceptions=False)
    assert signup(c, "dup@teste.com").status_code == 303
    r = signup(TestClient(app, raise_server_exceptions=False), "dup@teste.com")
    loc = unquote_plus(r.headers["location"])
    assert r.status_code == 303 and loc.startswith("/login?error=")
    assert "já existe" in loc and "Esqueci minha senha" in loc
    assert "email=dup@teste.com" in loc and "state=exists" in loc


def test_signup_senha_curta_e_email_invalido():
    c = TestClient(app, raise_server_exceptions=False)
    r = signup(c, "curta@teste.com", password="123")
    assert "pelo menos 8 caracteres" in unquote_plus(r.headers["location"])
    with db.conn() as conn:
        n = conn.execute(
            "SELECT COUNT(*) AS n FROM users WHERE email='curta@teste.com'"
        ).fetchone()["n"]
    assert n == 0
    r = signup(c, "sem-arroba", password="senha-forte-123")
    assert "e-mail válido" in unquote_plus(r.headers["location"])


def test_login_errado_e_logout_get():
    c = TestClient(app, raise_server_exceptions=False)
    assert signup(c, "logout@teste.com").status_code == 303
    assert c.get("/dashboard").status_code == 200
    # logout é só POST (GET não derruba sessão: anti-CSRF)
    r = c.get("/logout", follow_redirects=False)
    assert r.status_code == 405
    assert c.get("/dashboard").status_code == 200
    r = c.post("/logout", follow_redirects=False)
    assert r.status_code == 303
    r = c.get("/dashboard", follow_redirects=False)
    assert r.status_code == 303 and "/login" in r.headers["location"]
    # senha errada: mensagem clara, sem sessão
    r = c.post("/login", data={"email": "logout@teste.com",
                               "password": "errada-123"},
               follow_redirects=False)
    loc = unquote_plus(r.headers["location"])
    assert "Essa conta existe, mas a senha não confere" in loc
    assert "email=logout@teste.com" in loc
    assert "state=wrong_password" in loc
    # senha certa volta a entrar; logout POST continua funcionando
    r = c.post("/login", data={"email": "logout@teste.com",
                               "password": "senha-forte-123"},
               follow_redirects=False)
    assert r.status_code == 303
    assert c.post("/logout", follow_redirects=False).status_code == 303


def test_forgot_neutro_e_reset_valido():
    c = TestClient(app, raise_server_exceptions=False)
    assert signup(c, "reset@teste.com").status_code == 303
    sent = {}
    original = main.send_password_reset_email
    main.send_password_reset_email = (
        lambda email, token: sent.update(email=email, token=token) or True)
    try:
        r = c.post("/forgot", data={"email": "reset@teste.com"},
                   follow_redirects=False)
        assert r.status_code == 303
        assert "Enviamos um link" in unquote_plus(r.headers["location"])
        # e-mail sem conta: mensagem específica, nenhum envio
        sent.clear()
        r = c.post("/forgot", data={"email": "ninguem@teste.com"},
                   follow_redirects=False)
        assert "Não achamos conta com esse e-mail" in unquote_plus(
            r.headers["location"])
        assert sent == {}
        c.post("/forgot", data={"email": "reset@teste.com"})
    finally:
        main.send_password_reset_email = original
    token = sent["token"]
    # token guardado só como hash
    with db.conn() as conn:
        rows = [r["token_hash"] for r in conn.execute(
            "SELECT token_hash FROM password_resets")]
    assert token_hash(token) in rows and token not in rows
    # senha curta no reset não consome o token
    r = c.post("/reset", data={"token": token, "password": "123"},
               follow_redirects=False)
    assert "pelo menos 8" in unquote_plus(r.headers["location"])
    # reset válido troca a senha e derruba a sessão antiga
    r = c.post("/reset", data={"token": token,
                               "password": "nova-senha-456"},
               follow_redirects=False)
    assert "/login?msg=" in r.headers["location"]
    r = c.get("/dashboard", follow_redirects=False)
    assert r.status_code == 303  # sessão antiga caiu
    r = c.post("/login", data={"email": "reset@teste.com",
                               "password": "senha-forte-123"},
               follow_redirects=False)
    assert "senha não confere" in unquote_plus(r.headers["location"])
    r = c.post("/login", data={"email": "reset@teste.com",
                               "password": "nova-senha-456"},
               follow_redirects=False)
    assert r.status_code == 303
    # token usado não serve de novo
    r = c.post("/reset", data={"token": token,
                               "password": "outra-senha-789"},
               follow_redirects=False)
    assert "inválido ou vencido" in unquote_plus(r.headers["location"])


def test_reset_expirado():
    c = TestClient(app, raise_server_exceptions=False)
    assert signup(c, "expira@teste.com").status_code == 303
    with db.conn() as conn:
        uid = conn.execute(
            "SELECT id FROM users WHERE email='expira@teste.com'"
        ).fetchone()["id"]
        past = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat()
        conn.execute(
            "INSERT INTO password_resets"
            " (token_hash, user_id, created_at, expires_at) VALUES (?,?,?,?)",
            (token_hash("token-vencido"), uid, past, past))
    r = c.post("/reset", data={"token": "token-vencido",
                               "password": "nova-senha-456"},
               follow_redirects=False)
    assert "inválido ou vencido" in unquote_plus(r.headers["location"])
    # senha original continua valendo
    r = c.post("/login", data={"email": "expira@teste.com",
                               "password": "senha-forte-123"},
               follow_redirects=False)
    assert r.status_code == 303


def test_paginas_auth_mobile_e_mostrar_senha():
    c = TestClient(app, raise_server_exceptions=False)
    for path in ("/", "/login", "/signup", "/forgot", "/reset?token=x"):
        text = c.get(path).text
        assert "nav-links" in text and "@media (max-width:640px)" in text
        assert "min-height:44px" in text
    for path in ("/login", "/signup", "/reset?token=x"):
        text = c.get(path).text
        assert "pw-toggle" in text and "Mostrar" in text
        assert "auth-card" in text
    assert "/forgot" in c.get("/login").text


def test_login_email_inexistente_e_tela_premium():
    c = TestClient(app, raise_server_exceptions=False)
    r = c.post("/login", data={"email": "ninguem2@teste.com",
                               "password": "qualquer-123"},
               follow_redirects=False)
    loc = unquote_plus(r.headers["location"])
    assert "Não achamos conta com esse e-mail" in loc
    assert "state=no_account" in loc
    page = c.get(r.headers["location"]).text
    assert "ninguem2@teste.com" in page  # e-mail preservado
    assert "Criar conta grátis" in page
    assert "Powered by GPT-6.3" in page and "auth-wrap" in page
    assert 'autocomplete="username"' in page
    assert 'autocomplete="current-password"' in page
    # senha errada: tela oferece esqueci minha senha com e-mail preenchido
    assert signup(c, "tela@teste.com").status_code == 303
    r = TestClient(app, raise_server_exceptions=False).post(
        "/login", data={"email": "tela@teste.com", "password": "errada-123"},
        follow_redirects=False)
    page = c.get(r.headers["location"]).text
    assert "Essa conta existe, mas a senha não confere" in page
    assert "/forgot?email=tela" in page
    assert "não a senha de outro site" in page
    # cadastro preserva e-mail/nome após erro
    r = c.post("/signup", data={"name": "Maria", "email": "maria@teste.com",
                                "password": "123", "plan": "free",
                                "lang": "pt"}, follow_redirects=False)
    page = c.get(r.headers["location"]).text
    assert "maria@teste.com" in page and "Maria" in page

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


