"""Simulador público aberto com limite, sem cadastro e sem gasto.

    python tests/test_simulator.py
"""

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_tmp = tempfile.mkdtemp(prefix="dropcruner-sim-test-")
# dev local http: cookie Secure desligado só nos testes
os.environ["DROPCRUNER_SECURE_COOKIE"] = "0"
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




def test_so_nome_e_orcamento():
    from app.simulator import estimate_and_run, name_from_link
    # estimativa honesta pelo nome, com faixa, nunca dado real
    r = estimate_and_run("Massageador elétrico portátil", budget=100)
    assert r["data_source"] == "estimate", r
    assert r["estimate"]["ranges"]["cost"][0] < \
        r["estimate"]["ranges"]["cost"][1]
    assert r["suggested"] <= 100
    # link colado vira nome do produto
    name, from_link = name_from_link(
        "https://shopee.com.br/massageador-eletrico-portatil-i.123.456")
    assert from_link and name == "massageador eletrico portatil", name
    # ajuste manual só entra se preencher
    r2 = estimate_and_run("fone bluetooth", budget=300,
                          overrides={"price": "199.90", "cost": ""})
    assert r2["data_source"] == "user_adjusted"
    assert r2["data"]["price"] == 199.90

    client = fresh_client()
    page = client.get("/simulador")
    # tela principal: só nome/link + quanto investir; técnico fechado
    assert "Nome do produto ou cole o link" in page.text
    assert "Quanto você pode investir, no máximo?" in page.text
    assert "Quero ajustar os números" in page.text
    assert "<details" in page.text
    # campos técnicos só dentro do details (depois dele no HTML)
    assert page.text.index("Buscas por mês") > \
        page.text.index("Quero ajustar os números")
    # simular só com nome + chip de orçamento
    r3 = client.post("/simulador", data={
        "name": "Massageador elétrico portátil", "budget_chip": "100"})
    assert '<div class="sim-score">' in r3.text
    assert "estimativa pra você testar" in r3.text
    assert "O que a gente estimou pra você" in r3.text
    assert "não é dado real de mercado" in r3.text
    print("PASS só nome/link + orçamento, estimativa honesta com faixa")


def test_dashboard_so_nome():
    client = fresh_client()
    client.post("/signup", data={
        "name": "Lojista", "email": "lojista-sim@teste.com",
        "password": "senha-teste-123", "plan": "free", "lang": "pt"})
    dash = client.get("/dashboard")
    assert dash.status_code == 200
    assert "Nome do produto ou cole o link" in dash.text
    assert "Quero ajustar os números" in dash.text
    assert dash.text.index("Buscas por mês") > \
        dash.text.index("Quero ajustar os números")
    r = client.post("/analyze", data={
        "name": "coleira para cachorro", "budget_chip": "50"},
        follow_redirects=True)
    assert "Nota do produto" in r.text
    assert "estimativa pra você testar" in r.text
    assert "coleira para cachorro" in r.text
    print("PASS dashboard só nome + orçamento, estimativa marcada")


if __name__ == "__main__":
    test_exemplos_e_teto()
    test_pagina_aberta_limite_e_contador()
    test_anti_abuso_ip()
    test_so_nome_e_orcamento()
    test_dashboard_so_nome()
    print("test_simulator: 5/5 PASS")
