"""Cérebro GPT-6.3 de decisão, com API mockada (sem rede/gasto).

    python tests/test_brain.py
"""

import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_tmp = tempfile.mkdtemp(prefix="dropcruner-brain-test-")
# dev local http: cookie Secure desligado só nos testes
os.environ["DROPCRUNER_SECURE_COOKIE"] = "0"
os.environ["DROPCRUNER_APP_DB"] = os.path.join(_tmp, "app.db")
for var in ("DROPCRUNER_AZURE_OPENAI_ENDPOINT",
            "DROPCRUNER_AZURE_OPENAI_API_KEY",
            "DROPCRUNER_AZURE_OPENAI_DEPLOYMENT",
            "DROPCRUNER_AZURE_OPENAI_API_VERSION",
            "DROPCRUNER_BRAIN_COST_PER_1K_TOKENS"):
    os.environ.pop(var, None)

from fastapi.testclient import TestClient  # noqa: E402
from app import brain, db  # noqa: E402
from app.main import app  # noqa: E402

CALLS = []
MODE = {"kind": "ok"}


def responses_body(decision):
    return {
        "id": "resp-teste", "model": "gpt-6.3",
        "output": [{"type": "message", "content": [
            {"type": "output_text", "text": json.dumps(decision)}]}],
        "usage": {"input_tokens": 120, "output_tokens": 80,
                  "total_tokens": 200},
    }


def fake_transport(method, url, headers, payload):
    CALLS.append((method, url, dict(headers), payload))
    assert url == ("https://recurso-teste.openai.azure.com"
                   "/openai/v1/responses"), url
    assert headers.get("api-key") == "chave-de-teste"
    assert payload["model"] == "gpt-6.3"
    assert payload["text"]["format"]["type"] == "json_schema"
    if MODE["kind"] == "invalid_json":
        return 200, {"output": [{"type": "message", "content": [
            {"type": "output_text", "text": "não é json"}]}],
            "usage": {"total_tokens": 10}}
    if MODE["kind"] == "invalid_schema":
        return 200, responses_body({
            "nota": 140, "veredito": "aposta",
            "investimento_sugerido": 50, "motivo": "x", "riscos": []})
    if MODE["kind"] == "over_budget":
        return 200, responses_body({
            "nota": 88, "veredito": "aposta",
            "investimento_sugerido": 99999,
            "motivo": "Muita procura e margem boa.",
            "riscos": ["Entrega demorada"]})
    return 200, responses_body({
        "nota": 82, "veredito": "aposta",
        "investimento_sugerido": 60,
        "motivo": "Muita gente procurando e margem boa.",
        "riscos": ["Entrega demorada", "Muita concorrência"]})


def configure():
    os.environ["DROPCRUNER_AZURE_OPENAI_ENDPOINT"] = \
        "https://recurso-teste.openai.azure.com"
    os.environ["DROPCRUNER_AZURE_OPENAI_API_KEY"] = "chave-de-teste"
    brain.CLIENT_FACTORY = lambda: brain.BrainClient(
        transport=fake_transport, sleep=lambda s: None)


def unconfigure():
    os.environ.pop("DROPCRUNER_AZURE_OPENAI_ENDPOINT", None)
    os.environ.pop("DROPCRUNER_AZURE_OPENAI_API_KEY", None)
    brain.CLIENT_FACTORY = brain.BrainClient


def make_user(email):
    c = TestClient(app, raise_server_exceptions=False)
    c.post("/signup", data={"name": "Lojista", "email": email,
                            "password": "senha-forte-123",
                            "plan": "free", "lang": "pt"})
    with db.conn() as conn:
        uid = conn.execute("SELECT id FROM users WHERE email=?",
                           (email,)).fetchone()["id"]
    return c, uid


def analyze(c, budget=100):
    return c.post("/analyze", data={
        "name": "Produto Cérebro", "search_volume": 90000,
        "trend_velocity": 85, "cost": 30, "price": 89.9,
        "saturation": 35, "shipping_days": 10, "budget": budget},
        follow_redirects=True)


def last_candidate(uid):
    with db.conn() as conn:
        return dict(conn.execute(
            "SELECT * FROM candidates WHERE user_id=? ORDER BY id DESC",
            (uid,)).fetchone())


def test_sem_credencial_usa_formula_e_diz_a_fonte():
    unconfigure()
    c, uid = make_user("sem-chave@exemplo.com")
    r = analyze(c)
    assert r.status_code == 200, r.text[:300]
    assert "nota calculada" in r.text
    cand = last_candidate(uid)
    assert cand["score_source"] == "formula"
    assert db.usage_count(uid, "brain_call") == 0
    print("PASS sem credencial -> fórmula, fonte honesta")


def test_json_valido_vira_decisao_com_ledger():
    configure()
    MODE["kind"] = "ok"
    c, uid = make_user("com-chave@exemplo.com")
    r = analyze(c)
    assert r.status_code == 200, r.text[:300]
    assert "análise GPT-6.3" in r.text
    assert "Muita gente procurando" in r.text
    cand = last_candidate(uid)
    assert cand["score_source"] == "gpt63"
    assert cand["pas_score"] == 82
    assert cand["tier"] == "aggressive"
    assert cand["suggested_investment"] == 60
    assert db.usage_count(uid, "brain_call") == 1
    with db.conn() as conn:
        row = dict(conn.execute(
            "SELECT * FROM brain_ledger WHERE user_id=?", (uid,)
        ).fetchone())
    assert row["status"] == "ok" and row["total_tokens"] == 200
    assert row["estimated_cost"] is None  # sem preço, custo não inventado
    print("PASS JSON válido -> decisão GPT-6.3 + ledger/quota")


def test_json_invalido_cai_pra_formula():
    configure()
    c, uid = make_user("invalido@exemplo.com")
    for kind in ("invalid_json", "invalid_schema"):
        MODE["kind"] = kind
        r = analyze(c)
        assert r.status_code == 200, r.text[:300]
        assert "nota calculada" in r.text
        assert last_candidate(uid)["score_source"] == "formula"
    MODE["kind"] = "ok"
    print("PASS JSON inválido/fora do padrão -> fórmula, tela intacta")


def test_teto_de_investimento_respeitado():
    configure()
    MODE["kind"] = "over_budget"
    c, uid = make_user("teto@exemplo.com")
    r = analyze(c, budget=150)
    assert r.status_code == 200
    cand = last_candidate(uid)
    assert cand["score_source"] == "gpt63"
    assert cand["suggested_investment"] == 150  # nunca passa do orçamento
    MODE["kind"] = "ok"
    # Validação direta: descarta sugere zero.
    d = brain.validate_decision(
        {"nota": 20, "veredito": "descarta",
         "investimento_sugerido": 500, "motivo": "Fraco.",
         "riscos": []}, budget=1000)
    assert d["investimento_sugerido"] == 0 and d["tier"] == "discard"
    print("PASS teto do orçamento respeitado; descarta = zero")


def test_quota_estourada_bloqueia_sem_chamar_api():
    configure()
    MODE["kind"] = "ok"
    c, uid = make_user("quota@exemplo.com")
    # Free: 20 chamadas/mês. Esgota a quota no ledger.
    for _ in range(20):
        db.record_usage(uid, "brain_call")
    before = len(CALLS)
    r = analyze(c)
    assert r.status_code == 200
    assert len(CALLS) == before  # API não foi chamada
    assert "Limite de análises GPT-6.3" in r.text
    assert last_candidate(uid)["score_source"] == "formula"
    print("PASS quota estourada -> bloqueia cérebro, fórmula assume")


if __name__ == "__main__":
    test_sem_credencial_usa_formula_e_diz_a_fonte()
    test_json_valido_vira_decisao_com_ledger()
    test_json_invalido_cai_pra_formula()
    test_teto_de_investimento_respeitado()
    test_quota_estourada_bloqueia_sem_chamar_api()
    unconfigure()
    print("5/5 PASS")
