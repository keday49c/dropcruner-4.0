"""Economia unitária, cenários simulados e decision ledger.

    python tests/test_economics.py
"""

import os
import sys
import tempfile
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_tmp = tempfile.mkdtemp(prefix="dropcruner-econ-test-")
os.environ["DROPCRUNER_SECURE_COOKIE"] = "0"
os.environ["DROPCRUNER_APP_DB"] = os.path.join(_tmp, "app.db")
os.environ["DROPCRUNER_DB_PATH"] = os.path.join(_tmp, "core.db")
for var in ("DROPCRUNER_AZURE_OPENAI_ENDPOINT",
            "DROPCRUNER_AZURE_OPENAI_API_KEY"):
    os.environ.pop(var, None)

from fastapi.testclient import TestClient  # noqa: E402
from app import db, main as main_mod  # noqa: E402
from app.economics import economics_for, unit_economics  # noqa: E402
from app.main import app  # noqa: E402
from app.simulation import monte_carlo  # noqa: E402
from app.simulator import EXAMPLES, run_simulation  # noqa: E402


def signup(email, lang="pt"):
    c = TestClient(app, raise_server_exceptions=False)
    r = c.post("/signup", data={"name": "Lojista", "email": email,
                                "password": "senha-forte-123",
                                "plan": "free", "lang": lang},
                   follow_redirects=False)
    assert r.status_code == 303, r.text
    return c


def test_caso_de_aceite_decimal():
    # preço 149.90, custo 54, frete 18, taxas 7.50, impostos 6,
    # reserva 6.40 -> sobra 58.00, CPA equilíbrio 58.00
    econ = unit_economics("149.90", "54", "18", "7.50", "6", "6.40",
                          cpc="1.45")
    assert econ["contribution"] == Decimal("58.00"), econ
    assert econ["break_even_cpa"] == Decimal("58.00")
    assert econ["viable"] is True
    # CPC 1.45 -> CVR equilíbrio 2,5%; ROAS equilíbrio ~2,58
    assert abs(float(econ["break_even_cvr"]) - 0.025) < 1e-9
    assert abs(float(econ["break_even_roas"]) - 2.5845) < 0.001
    print("PASS caso de aceite: sobra/CPA 58.00, CVR 2,5%, ROAS ~2,58")


def test_inviavel_sem_recomendacao():
    econ = unit_economics("50", "40", "10", "5", "3", "2", cpc="1.00")
    assert econ["contribution"] == Decimal("-10.00")
    assert econ["viable"] is False
    assert econ["break_even_cpa"] is None
    assert econ["break_even_cvr"] is None
    assert econ["break_even_roas"] is None
    sim = monte_carlo(100, 1.0, 0.02, float(econ["contribution"]))
    assert sim["viable"] is False and sim["trials"] == 0
    # no simulador: inviável zera o investimento sugerido
    r = run_simulation({"name": "x", "price": 50, "cost": 60,
                        "budget": 100, "search_volume": 120000,
                        "trend_velocity": 95, "saturation": 10,
                        "shipping_days": 7})
    assert r["economics"]["viable"] is False
    assert r["suggested"] == 0 and r["simulation"] is None
    print("PASS contribuição <= 0: inviável, sem recomendação")


def test_premissas_estimadas_e_ajustaveis():
    econ = economics_for(100, 30)
    origins = econ["assumptions"]["origins"]
    assert set(origins.values()) == {"estimado"}, origins
    assert econ["shipping"] == Decimal("12.00")  # 12% do preço
    econ2 = economics_for(100, 30, {"shipping": "20", "cpc": "2.50",
                                    "cvr": "0.03"})
    assert econ2["shipping"] == Decimal("20.00")
    assert econ2["assumptions"]["origins"]["shipping"] == "informado"
    assert econ2["assumptions"]["origins"]["fees"] == "estimado"
    assert float(econ2["cvr"]) == 0.03
    print("PASS premissas estimadas rotuladas e ajustáveis")


def test_monte_carlo_semente_fixa_e_rotulos():
    a = monte_carlo(120, 1.50, 0.02, 53.92)
    b = monte_carlo(120, 1.50, 0.02, 53.92)
    assert a == b, (a, b)  # semente fixa: reproduzível
    assert a["clicks"] == 80 and a["trials"] == 2000
    assert a["result_p5"] <= a["result_median"] <= a["result_p95"]
    assert 0 <= a["freq_non_negative"] <= 1
    # resultado no simulador traz economia + cenários resumidos
    r = run_simulation(dict(EXAMPLES["bom"], name="bom"))
    assert r["economics"]["viable"] is True
    assert r["simulation"]["viable"] is True
    main_mod._sim_ip_hits.clear()
    client = TestClient(app, raise_server_exceptions=False)
    page = client.post("/simulador", data={"example": "bom"})
    assert "Quanto sobra por venda" in page.text
    assert "pode pagar até" in page.text
    assert "Cenários simulados" in page.text
    assert "não é probabilidade de lucro" in page.text
    assert "não é porcentagem de chance de lucro" in page.text
    assert "Qualidade dos dados" in page.text
    assert "R$ 53,92" in page.text
    print("PASS Monte Carlo semente fixa, mediana/p5/p95, rótulos honestos")


def test_ledger_historico_isolamento_e_onboarding():
    c = signup("ledger@teste.com")
    dash = c.get("/dashboard")
    # estado vazio acolhedor + CTA primeiro produto
    assert "Vamos analisar seu primeiro produto?" in dash.text
    assert "Analisar meu primeiro produto" in dash.text
    assert "Histórico das suas análises" in dash.text
    r = c.post("/analyze", data={
        "name": "Massageador elétrico", "budget_chip": "100",
        "price": "149.90", "cost": "54", "shipping": "18",
        "fees": "7.50", "taxes": "6", "return_reserve": "6.40",
        "cpc": "1.45", "cvr_percent": "2.5"}, follow_redirects=True)
    assert "sobram R$ 58,00 por venda" in r.text, r.text[-2000:]
    assert "pode pagar até R$ 58,00" in r.text
    with db.conn() as conn:
        rows = [dict(x) for x in conn.execute(
            "SELECT * FROM decision_ledger"
            " WHERE product_name='Massageador elétrico'")]
    assert len(rows) == 1, rows
    row = rows[0]
    assert row["product_name"] == "Massageador elétrico"
    assert row["verdict"] in ("aggressive", "test", "discard")
    assert row["budget"] == 100
    assert row["source"] == "formula"
    assert row["data_quality"] == "informado"
    assert "economics-1" in row["engine_version"]
    assert '"contribution": "58.00"' in row["economics_json"]
    assert "premissas" in row["assumptions_json"]
    # histórico aparece no dashboard; outro usuário não vê
    dash = c.get("/dashboard")
    assert "Massageador elétrico" in dash.text
    assert "informado por você" in dash.text
    other = signup("outro-ledger@teste.com")
    assert "Massageador elétrico" not in other.get("/dashboard").text
    with db.conn() as conn:
        assert conn.execute(
            "SELECT COUNT(*) AS n FROM decision_ledger"
            " WHERE product_name='Massageador elétrico'"
            " AND user_id != ?", (row["user_id"],)
        ).fetchone()["n"] == 0
    print("PASS decision ledger snapshot, histórico e isolamento")


def test_arquivar_libera_quota_sem_apagar_historico():
    c = signup("arquiva@teste.com")
    with db.conn() as conn:
        uid = conn.execute(
            "SELECT id FROM users WHERE email='arquiva@teste.com'"
        ).fetchone()["id"]
        # enche os 10 produtos ativos do Free
        for i in range(10):
            conn.execute(
                "INSERT INTO candidates (user_id, name, cost, price,"
                " pas_score, tier, status, created_at)"
                " VALUES (?,?,10,50,60,'test','candidate',?)",
                (uid, f"Produto {i}", db.now_iso()))
        first_id = conn.execute(
            "SELECT MIN(id) AS id FROM candidates WHERE user_id=?",
            (uid,)).fetchone()["id"]
    r = c.post("/analyze", data={"name": "Novo produto",
                                 "budget_chip": "100"},
               follow_redirects=True)
    assert "Arquive um produto pra liberar espaço" in r.text
    r = c.post(f"/candidates/{first_id}/archive",
               follow_redirects=True)
    assert "Produto arquivado" in r.text
    assert "Produto 0" in r.text  # histórico continua visível
    assert "Arquivado" in r.text
    r = c.post("/analyze", data={"name": "Novo produto",
                                 "budget_chip": "100"},
               follow_redirects=True)
    assert "Nota do produto" in r.text
    # reativar com quota cheia é recusado com mensagem simples
    r = c.post(f"/candidates/{first_id}/unarchive",
               follow_redirects=True)
    assert "Limite de produtos ativos" in r.text
    # arquivar produto de outro usuário não mexe em nada
    other = signup("arquiva-outro@teste.com")
    other.post(f"/candidates/{first_id}/archive")
    with db.conn() as conn:
        status = conn.execute(
            "SELECT status FROM candidates WHERE id=?",
            (first_id,)).fetchone()["status"]
    assert status == "archived"
    print("PASS arquivar libera quota, mantém histórico, isolado")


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
