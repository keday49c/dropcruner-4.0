"""Fluxo prático em 4 passos: acha, aposta, divide, avisa.

    python tests/test_flow.py
"""

import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_tmp = tempfile.mkdtemp(prefix="dropcruner-flow-test-")
# dev local http: cookie Secure desligado só nos testes
os.environ["DROPCRUNER_SECURE_COOKIE"] = "0"
os.environ["DROPCRUNER_APP_DB"] = os.path.join(_tmp, "app.db")
os.environ["DROPCRUNER_DB_PATH"] = os.path.join(_tmp, "core.db")
for var in ("DROPCRUNER_AZURE_OPENAI_ENDPOINT",
            "DROPCRUNER_AZURE_OPENAI_API_KEY"):
    os.environ.pop(var, None)

from fastapi.testclient import TestClient  # noqa: E402
from app.flow import build_alerts, split_budget  # noqa: E402
from app.main import app  # noqa: E402

CANDS = [
    {"id": 1, "name": "Bom", "pas_score": 82.0, "tier": "aggressive"},
    {"id": 2, "name": "Médio", "pas_score": 65.0, "tier": "test"},
    {"id": 3, "name": "Saturado", "pas_score": 35.0, "tier": "discard"},
]


def test_divisao_orcamento_fecha_soma():
    rows = split_budget(CANDS, 300)
    assert abs(sum(r["amount"] for r in rows) - 300) < 0.001, rows
    by_name = {r["name"]: r["amount"] for r in rows}
    assert by_name["Saturado"] == 0, rows
    assert by_name["Bom"] > by_name["Médio"] > 0, rows
    # só descartado: não inventa aposta, tudo zero
    rows = split_budget([CANDS[2]], 300)
    assert rows[0]["amount"] == 0, rows
    # orçamento quebrado não quebra
    assert split_budget(CANDS, "abc")[0]["amount"] == 0
    print("PASS divisão de R$ 300 fecha a soma, descarta recebe zero")


def test_avisos_regras_claras():
    now = datetime.now(timezone.utc)
    movements = [
        # Bom: gastou sem vender
        {"candidate_id": 1, "amount": -50.0,
         "created_at": now.isoformat()},
        # Médio: prejuízo
        {"candidate_id": 2, "amount": 30.0,
         "created_at": now.isoformat()},
        {"candidate_id": 2, "amount": -80.0,
         "created_at": now.isoformat()},
        # Saturado: vendeu, mas parou há 10 dias
        {"candidate_id": 3, "amount": 100.0,
         "created_at": (now - timedelta(days=10)).isoformat()},
        {"candidate_id": 3, "amount": -40.0,
         "created_at": (now - timedelta(days=11)).isoformat()},
    ]
    alerts = build_alerts(CANDS, movements, now=now)
    kinds = {a["name"]: a["kind"] for a in alerts}
    assert kinds == {"Bom": "spent_no_sale", "Médio": "loss",
                     "Saturado": "stale_sale"}, alerts
    # produto saudável vendendo agora: nenhum aviso
    ok = build_alerts([CANDS[0]], [
        {"candidate_id": 1, "amount": 120.0,
         "created_at": now.isoformat()},
        {"candidate_id": 1, "amount": -50.0,
         "created_at": now.isoformat()}], now=now)
    assert ok == [], ok
    print("PASS avisos: gastou sem vender, prejuízo, parou de vender")


def test_fluxo_completo_na_tela():
    client = TestClient(app, raise_server_exceptions=False)
    r = client.post("/signup", data={
        "name": "Teste Fluxo", "email": "fluxo@exemplo.com",
        "password": "Teste123456", "plan": "free", "lang": "pt"},
        follow_redirects=False)
    assert r.status_code == 303, r.status_code
    # 1) ideias prontas -> 2) nota/veredito na tela
    for key in ("bom", "medio", "saturado"):
        r = client.post("/candidates/example", data={"example": key},
                        follow_redirects=False)
        assert r.status_code == 303, (key, r.status_code)
    dash = client.get("/dashboard", params={"budget_total": 300})
    assert dash.status_code == 200
    for text in ("1. Acha produto pra você",
                 "3. Diz quanto investir em cada produto",
                 "4. Vigia e avisa pra parar",
                 "Aposta mais forte", "Descarta"):
        assert text in dash.text, text
    # 3) divisão soma 300: extrai valores da seção (R$ x,xx)
    import re
    section = dash.text.split("3. Diz quanto investir")[1] \
        .split("4. Vigia")[0]
    amounts = [float(v.replace(".", "").replace(",", "."))
               for v in re.findall(r"R\$ ([\d.]+,\d{2})", section)]
    assert abs(sum(amounts) - 300) < 0.01, amounts
    assert 0.0 in amounts, amounts  # saturado recebe zero
    # 4) registra custo sem venda -> aviso aparece
    from app import db
    with db.conn() as c:
        cid = c.execute(
            "SELECT id FROM candidates WHERE name LIKE 'Produto em alta%'"
        ).fetchone()["id"]
    r = client.post("/money/record", data={
        "candidate_id": cid, "kind": "cost", "amount": "50"},
        follow_redirects=False)
    assert r.status_code == 303, r.status_code
    dash = client.get("/dashboard")
    assert "ainda não registrou venda" in dash.text
    # venda menor que o custo -> aviso de prejuízo
    client.post("/money/record", data={
        "candidate_id": cid, "kind": "sale", "amount": "30"},
        follow_redirects=False)
    dash = client.get("/dashboard")
    assert "está no prejuízo" in dash.text
    # isolamento: outro usuário não registra no produto alheio
    other = TestClient(app, raise_server_exceptions=False)
    other.post("/signup", data={
        "name": "Outro", "email": "outro@exemplo.com",
        "password": "Teste123456", "plan": "free", "lang": "pt"},
        follow_redirects=False)
    other.post("/money/record", data={
        "candidate_id": cid, "kind": "sale", "amount": "999"},
        follow_redirects=False)
    with db.conn() as c:
        n = c.execute(
            "SELECT COUNT(*) AS n FROM money_movements "
            "WHERE candidate_id=? AND amount=999", (cid,)).fetchone()["n"]
    assert n == 0
    print("PASS fluxo completo na tela + isolamento entre contas")


if __name__ == "__main__":
    test_divisao_orcamento_fecha_soma()
    test_avisos_regras_claras()
    test_fluxo_completo_na_tela()
    print("test_flow: 3/3 PASS")
