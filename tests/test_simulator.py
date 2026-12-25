"""Simulador público aberto com limite, sem cadastro e sem gasto.

    python tests/test_simulator.py
"""

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_tmp = tempfile.mkdtemp(prefix="dropcruner-sim-test-")
os.environ["DROPCRUNER_APP_DB"] = os.path.join(_tmp, "app.db")
os.environ["DROPCRUNER_DB_PATH"] = os.path.join(_tmp, "core.db")
for var in ("DROPCRUNER_AZURE_OPENAI_ENDPOINT",
            "DROPCRUNER_AZURE_OPENAI_API_KEY"):
    os.environ.pop(var, None)

from fastapi.testclient import TestClient  # noqa: E402
from app import main as main_mod  # noqa: E402
from app.main import app  # noqa: E402
from app.simulator import EXAMPLES, run_simulation  # noqa: E402


def fresh_client():
    main_mod._sim_ip_hits.clear()
    return TestClient(app, raise_server_exceptions=False)


def test_exemplos_e_teto():
    bom = run_simulation(dict(EXAMPLES["bom"], name="bom"))
    assert bom["tier"] == "aggressive", bom
    assert bom["suggested"] <= EXAMPLES["bom"]["budget"]
    medio = run_simulation(dict(EXAMPLES["medio"], name="medio"))
    assert medio["tier"] == "test", medio
    sat = run_simulation(dict(EXAMPLES["saturado"], name="sat"))
    assert sat["tier"] == "discard" and sat["suggested"] == 0, sat
    # investimento nunca passa do máximo, mesmo com orçamento pequeno
    pouco = run_simulation(dict(EXAMPLES["bom"], name="x", budget=10))
    assert pouco["suggested"] <= 10, pouco
    # sem credencial do cérebro: fonte honesta é a nota calculada
    assert bom["source"] == "formula"
    print("PASS exemplos bom/médio/saturado + teto de investimento")


def test_pagina_aberta_limite_e_contador():
    client = fresh_client()
    page = client.get("/simulador")
    assert page.status_code == 200
    assert "Descubra se esse produto merece seu dinheiro" in page.text
    assert "3 de 3 simulações grátis restantes" in page.text
    assert "Sem cadastro" in page.text
    # home destaca o simulador no hero e na seção GPT-6.3
    home = client.get("/")
    assert home.text.count("Testar o simulador grátis") >= 2
    home_en = client.get("/?lang=en")
    assert home_en.text.count("Try the free simulator") >= 2
    sim_en = client.get("/simulator")
    assert "Find out if this product deserves your money" in sim_en.text
    assert "3 of 3 free simulations left" in sim_en.text

    # 1ª simulação completa: exemplo bom, nota grande e veredito
    r1 = client.post("/simulador", data={"example": "bom"})
    assert r1.status_code == 200
    assert "Aposta mais forte" in r1.text
    assert "nota calculada" in r1.text
    assert "Quanto investir sugerido" in r1.text
    assert "R$ 120,00" in r1.text  # 60% do máximo de 200, sem passar
    assert "2 de 3 simulações grátis restantes" in r1.text
    assert "Criar conta grátis pra salvar e acompanhar" in r1.text

    # 2ª: saturado descarta e sugere zero
    r2 = client.post("/simulador", data={"example": "saturado"})
    assert "Descarta" in r2.text and "R$ 0,00" in r2.text
    assert "1 de 3 simulações grátis restantes" in r2.text

    # 3ª: dados próprios respeitam o teto informado
    r3 = client.post("/simulador", data={
        "name": "Meu produto", "price": 99.90, "cost": 20,
        "search_volume": 120000, "trend_velocity": 95,
        "saturation": 15, "shipping_days": 7, "budget": 50})
    assert "R$ 30,00" in r3.text  # 60% de 50, nunca acima do máximo
    assert "0 de 3 simulações grátis restantes" in r3.text

    # 4ª: limite atingido pede conta grátis, sem mostrar resultado novo
    r4 = client.post("/simulador", data={"example": "bom"})
    assert "Você usou suas simulações grátis. Crie a conta grátis" \
        " pra continuar — sem cartão." in r4.text
    assert "20 análises por mês" in r4.text
    assert "<div class=\"sim-score\">" not in r4.text
    # página também mostra o limite, sem formulário
    page2 = client.get("/simulador")
    assert "Suas simulações grátis acabaram" in page2.text
    print("PASS página aberta, contador, limite de 3 e CTA de conta")


def test_anti_abuso_ip():
    client = fresh_client()
    main_mod.SIM_IP_HOURLY_CAP = 2
    try:
        # cookie limpo a cada vez não fura o teto por IP/hora
        for _ in range(2):
            c = TestClient(app, raise_server_exceptions=False)
            assert "<div class=\"sim-score\">" in c.post(
                "/simulador", data={"example": "medio"}).text
        c = TestClient(app, raise_server_exceptions=False)
        r = c.post("/simulador", data={"example": "medio"})
        assert "Muitas simulações seguidas" in r.text
        assert "<div class=\"sim-score\">" not in r.text
    finally:
        main_mod.SIM_IP_HOURLY_CAP = 20
    print("PASS anti-abuso por IP/hora")


if __name__ == "__main__":
    test_exemplos_e_teto()
    test_pagina_aberta_limite_e_contador()
    test_anti_abuso_ip()
    print("test_simulator: 3/3 PASS")
