"""Simulador público aberto do DropCruner (sem cadastro, com limite).

Primeiro "uau" em poucos cliques: o visitante escolhe um exemplo pronto
ou preenche os dados do produto dele e vê na hora nota, veredito,
quanto investir, motivo e riscos — linguagem simples, sem promessa de
lucro. A simulação pública não grava dado pessoal nem pede e-mail; o
limite de simulações grátis e o anti-abuso ficam na rota (app/main.py).

A nota usa a mesma fórmula do produto e, se houver credencial do
cérebro no ambiente, a camada GPT-6.3 (app/brain.py) recomenda por
cima — com a fonte indicada com honestidade ("análise GPT-6.3" x
"nota calculada"). Acompanhamento contínuo, alertas, vários produtos
e histórico são da conta (Free tem 20 análises/mês).
"""

import logging

log = logging.getLogger("dropcruner.simulator")

# Exemplos prontos: um bom (aposta mais forte), um médio (testa) e um
# saturado (descarta) pela fórmula atual — conferidos em teste.
EXAMPLES = {
    "bom": {
        "name_pt": "Produto em alta, pouca concorrência",
        "name_en": "Trending product, little competition",
        "search_volume": 120000, "trend_velocity": 95,
        "cost": 20.0, "price": 99.90, "saturation": 15,
        "shipping_days": 7, "budget": 200.0,
    },
    "medio": {
        "name_pt": "Produto comum, concorrência média",
        "name_en": "Ordinary product, medium competition",
        "search_volume": 30000, "trend_velocity": 55,
        "cost": 28.0, "price": 59.90, "saturation": 55,
        "shipping_days": 12, "budget": 150.0,
    },
    "saturado": {
        "name_pt": "Produto saturado, todo mundo já vende",
        "name_en": "Crowded product, everyone already sells it",
        "search_volume": 20000, "trend_velocity": 30,
        "cost": 25.0, "price": 39.90, "saturation": 90,
        "shipping_days": 20, "budget": 100.0,
    },
}

VERDICTS = {
    "pt": {"aggressive": "Aposta mais forte", "test": "Testa",
           "discard": "Descarta"},
    "en": {"aggressive": "Go stronger", "test": "Test it",
           "discard": "Skip it"},
}


def _clamp(value, low, high, default):
    try:
        v = float(value)
    except (TypeError, ValueError):
        return default
    if v != v or v in (float("inf"), float("-inf")):
        return default
    return min(max(v, low), high)


def clean_input(raw: dict) -> dict:
    """Limpa e limita os dados do visitante; nunca quebra a tela."""
    price = _clamp(raw.get("price"), 0, 100000, 0)
    cost = _clamp(raw.get("cost"), 0, 100000, 0)
    return {
        "name": str(raw.get("name") or "").strip()[:80],
        "search_volume": _clamp(raw.get("search_volume"), 0, 100000000, 0),
        "trend_velocity": _clamp(raw.get("trend_velocity"), 0, 100, 50),
        "cost": cost,
        "price": price,
        "saturation": _clamp(raw.get("saturation"), 0, 100, 50),
        "shipping_days": int(_clamp(raw.get("shipping_days"), 1, 120, 10)),
        "budget": _clamp(raw.get("budget"), 0, 1000000, 0),
    }


def formula_score(data: dict):
    """Mesma fórmula de nota do produto (core.alpha_engine)."""
    from core.alpha_engine import (
        AlphaEngine, LogisticsMetrics, ProductCandidate,
        SaturationMetrics, TrendData,
    )
    name = data["name"] or "produto"
    result = AlphaEngine().calculate_pas(
        ProductCandidate(
            name=name, keyword=name, niche="",
            trend_data=TrendData(
                keyword=name, search_volume=data["search_volume"],
                trend_velocity=data["trend_velocity"],
                competition_level=data["saturation"], cpc_estimate=0,
            ),
            estimated_cost=data["cost"],
            estimated_sell_price=data["price"],
        ),
        SaturationMetrics(
            competitor_count=100, avg_competitor_price=data["price"],
            market_saturation_index=data["saturation"], ad_density=30,
        ),
        LogisticsMetrics(
            shipping_time_days=data["shipping_days"], shipping_cost=5,
            supplier_reliability_score=85, return_rate_estimate=3,
        ),
    )
    return round(float(result.pas_score), 1), result.tier.value


def suggested_investment(tier: str, score: float, budget: float) -> float:
    """Quanto investir sugerido: nunca acima do máximo informado.
    Produto melhor recebe mais; descartado recebe zero."""
    budget = max(float(budget or 0), 0.0)
    if tier == "discard" or budget <= 0:
        return 0.0
    share = 0.6 if tier == "aggressive" else 0.25
    return round(min(budget * share, budget), 2)


def simple_reason(data: dict, tier: str, lang: str) -> tuple:
    """Motivo resumido e riscos em linguagem de lojista."""
    price, cost = data["price"], data["cost"]
    margin = ((price - cost) / price * 100) if price > 0 else 0
    pt = lang != "en"
    good, risks = [], []
    if data["trend_velocity"] >= 70:
        good.append("muita gente procurando agora" if pt
                    else "lots of people looking for it now")
    elif data["trend_velocity"] <= 40:
        risks.append("pouca procura no momento" if pt
                     else "low demand right now")
    if margin >= 50:
        good.append("margem boa entre custo e preço de venda" if pt
                    else "good margin between cost and selling price")
    elif margin < 30:
        risks.append("margem apertada: sobra pouco depois dos custos"
                     if pt else
                     "tight margin: little left after costs")
    if data["saturation"] >= 70:
        risks.append("muita gente já vende a mesma coisa" if pt
                     else "many sellers already offer the same thing")
    elif data["saturation"] <= 35:
        good.append("pouca concorrência por enquanto" if pt
                    else "little competition for now")
    if data["shipping_days"] >= 18:
        risks.append("entrega demorada pode gerar reclamação e "
                     "cancelamento" if pt else
                     "slow delivery can bring complaints and refunds")
    if tier == "aggressive":
        head = ("Os sinais estão a favor: vale apostar mais forte, "
                "com o valor sugerido e acompanhando de perto." if pt
                else "The signs are in your favor: worth going "
                     "stronger, with the suggested amount and close "
                     "watching.")
    elif tier == "test":
        head = ("Tem potencial, mas não é certeza: testa com pouco "
                "antes de colocar mais dinheiro." if pt
                else "It has potential, but it is not a sure thing: "
                     "test with a small amount first.")
    else:
        head = ("Do jeito que está, esse produto não merece seu "
                "orçamento agora. Melhor guardar o dinheiro pra um "
                "produto com nota melhor." if pt
                else "As it stands, this product does not deserve "
                     "your budget right now. Save the money for a "
                     "product with a better score.")
    parts = [head]
    if good:
        parts.append(("A favor: " if pt else "In favor: ")
                     + "; ".join(good) + ".")
    if not risks:
        risks.append("resultado depende de tráfego, preço final e "
                     "operação — sem promessa de lucro" if pt else
                     "results depend on traffic, final price and "
                     "operation — no profit promise")
    return " ".join(parts), risks[:4]


def run_simulation(raw: dict, lang: str = "pt") -> dict:
    """Roda a simulação e devolve o resultado pronto pra tela.

    Com credencial do cérebro no ambiente, o GPT-6.3 recomenda por
    cima da fórmula; sem credencial, erro ou resposta fora do padrão,
    fica a nota calculada — e a fonte é indicada com honestidade.
    Nada é gravado: simulação pública não guarda dado pessoal.
    """
    data = clean_input(raw)
    score, tier = formula_score(data)
    result = {
        "data": data,
        "score": score,
        "tier": tier,
        "verdict": VERDICTS["en" if lang == "en" else "pt"][tier],
        "suggested": suggested_investment(tier, score, data["budget"]),
        "source": "formula",
    }
    reason, risks = simple_reason(data, tier, lang)
    result["reason"], result["risks"] = reason, risks

    from app import brain as brain_mod
    if brain_mod.configured():
        margin = ((data["price"] - data["cost"]) / data["price"] * 100) \
            if data["price"] > 0 else 0
        try:
            decision = brain_mod.get_client().decide_product(
                {"nome": data["name"] or "produto",
                 "buscas_por_mes": data["search_volume"],
                 "interesse_0_100": data["trend_velocity"],
                 "custo": data["cost"],
                 "preco_de_venda": data["price"],
                 "margem_percentual": round(margin, 1),
                 "concorrencia_0_100": data["saturation"],
                 "prazo_entrega_dias": data["shipping_days"]},
                formula_score=score, formula_tier=tier,
                budget=data["budget"], lang=lang)
        except Exception:  # sem cérebro: fórmula, sem quebrar a tela
            log.info("simulador: cérebro indisponível, nota calculada")
        else:
            result.update({
                "score": decision["nota"],
                "tier": decision["tier"],
                "verdict": VERDICTS["en" if lang == "en" else "pt"][
                    decision["tier"]],
                # Teto rígido de novo aqui: nunca acima do máximo.
                "suggested": round(min(
                    decision["investimento_sugerido"],
                    max(data["budget"], 0.0)), 2),
                "reason": decision["motivo"],
                "risks": decision["riscos"],
                "source": "gpt63",
            })
            if result["tier"] == "discard":
                result["suggested"] = 0.0
    return result
