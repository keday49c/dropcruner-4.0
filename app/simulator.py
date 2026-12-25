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


ECON_FIELDS = ("shipping", "fees", "taxes", "return_reserve", "cpc")
ECON_CAPS = {"shipping": 100000, "fees": 100000, "taxes": 100000,
             "return_reserve": 100000, "cpc": 10000}


def parse_number(value, low, high):
    """Número finito dentro do teto, ou None se inválido/fora.

    Aceita vírgula decimal (1.234,56 / 99,90). NaN, infinito,
    negativo fora do piso e valor acima do teto são recusados —
    nunca entram na conta em silêncio.
    """
    if value is None or str(value).strip() == "":
        return None
    text = str(value).strip().replace(" ", "")
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        v = float(text)
    except ValueError:
        return None
    if v != v or v in (float("inf"), float("-inf")):
        return None
    if v < low or v > high:
        return None
    return v


def clean_input(raw: dict) -> dict:
    """Limpa e limita os dados do visitante; nunca quebra a tela."""
    price = _clamp(raw.get("price"), 0, 100000, 0)
    cost = _clamp(raw.get("cost"), 0, 100000, 0)
    data = {
        "name": str(raw.get("name") or "").strip()[:80],
        "search_volume": _clamp(raw.get("search_volume"), 0, 100000000, 0),
        "trend_velocity": _clamp(raw.get("trend_velocity"), 0, 100, 50),
        "cost": cost,
        "price": price,
        "saturation": _clamp(raw.get("saturation"), 0, 100, 50),
        "shipping_days": int(_clamp(raw.get("shipping_days"), 1, 120, 10)),
        "budget": _clamp(raw.get("budget"), 0, 1000000, 0),
    }
    # Premissas econômicas ajustáveis (frete/taxas/impostos/reserva/
    # CPC/CVR): só entram se válidas; senão ficam estimadas.
    econ = {}
    for field in ECON_FIELDS:
        v = parse_number(raw.get(field), 0, ECON_CAPS[field])
        if v is not None:
            econ[field] = v
    cvr_pct = parse_number(raw.get("cvr_percent"), 0.01, 100)
    if cvr_pct is not None:
        econ["cvr"] = cvr_pct / 100.0
    elif raw.get("cvr") is not None:
        cvr = parse_number(raw.get("cvr"), 0.0001, 1)
        if cvr is not None:
            econ["cvr"] = cvr
    data["econ_overrides"] = econ
    return data


def economics_and_scenarios(data: dict, suggested: float) -> tuple:
    """Economia unitária + cenários simulados p/ o resultado.

    Contribuição <= 0 = inviável: sem recomendação de investimento
    e sem cenário. Cenário só com investimento sugerido > 0.
    """
    from app.economics import economics_for
    from app.simulation import monte_carlo
    if data["price"] <= 0:
        return None, None
    try:
        econ = economics_for(data["price"], data["cost"],
                             data.get("econ_overrides") or {})
    except ValueError:
        return None, None
    sim = None
    if econ["viable"] and suggested and suggested > 0:
        try:
            sim = monte_carlo(
                budget=suggested, cpc=float(econ["cpc"]),
                cvr=float(econ["cvr"]),
                contribution=float(econ["contribution"]))
        except ValueError:
            sim = None
    return econ, sim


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


def run_simulation(raw: dict, lang: str = "pt",
                   allow_brain: bool = True) -> dict:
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
    if allow_brain and brain_mod.configured():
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
    # Economia unitária manda no bolso: se não sobra nada por venda,
    # não recomendamos investir, mesmo com nota boa.
    econ, sim = economics_and_scenarios(data, result["suggested"])
    if econ is not None and not econ["viable"]:
        result["suggested"] = 0.0
        sim = None
    result["economics"] = econ
    result["simulation"] = sim
    return result


# ------------------------------------------------- estimativa pelo nome
# O usuário NÃO sabe buscas/interesse/concorrência — quem estima é o
# sistema. Sem fonte real configurada, tudo aqui é estimativa marcada
# com honestidade ("estimativa pra você testar", com faixa), nunca
# dado real. Com CJ configurada, o custo vem do fornecedor de verdade
# e a tela diz a fonte; o resto continua estimativa.
import hashlib
import re
import unicodedata
from urllib.parse import unquote, urlparse

# categoria -> (palavras, custo faixa, preço faixa, interesse,
#               concorrência, prazo dias, buscas/mês)
_CATEGORIES = [
    ("pet", ("pet", "cachorro", "gato", "dog", "cat", "coleira",
             "comedouro", "areia"),
     (15, 45), (49.9, 119.9), (55, 85), (35, 65), (8, 16), (20000, 90000)),
    ("beleza", ("beleza", "skincare", "pele", "cabelo", "maquiagem",
                "massageador", "facial", "unha", "beauty", "hair",
                "massager"),
     (12, 40), (49.9, 129.9), (60, 90), (45, 75), (8, 15), (30000, 120000)),
    ("cozinha", ("cozinha", "kitchen", "panela", "faca", "copo",
                 "garrafa", "air fryer", "organizador"),
     (18, 55), (59.9, 149.9), (50, 80), (40, 70), (9, 17), (25000, 100000)),
    ("fitness", ("fitness", "treino", "academia", "yoga", "halter",
                 "faixa elastica", "workout", "gym"),
     (15, 50), (49.9, 139.9), (55, 85), (40, 70), (9, 16), (20000, 90000)),
    ("casa", ("casa", "home", "luminaria", "led", "decoracao",
              "almofada", "cortina", "limpeza", "aspirador"),
     (20, 60), (59.9, 159.9), (45, 75), (40, 65), (10, 18), (20000, 80000)),
    ("eletronico", ("eletronico", "gadget", "fone", "carregador",
                    "usb", "bluetooth", "smart", "relogio", "camera",
                    "phone", "celular"),
     (25, 80), (79.9, 199.9), (60, 92), (55, 85), (10, 20), (40000, 150000)),
    ("moda", ("moda", "roupa", "camiseta", "vestido", "tenis",
              "bolsa", "oculos", "fashion", "shoes", "bag"),
     (20, 60), (59.9, 159.9), (50, 85), (55, 85), (10, 20), (30000, 120000)),
    ("bebe", ("bebe", "baby", "fralda", "mamadeira", "crianca"),
     (15, 45), (49.9, 119.9), (45, 75), (35, 60), (9, 16), (15000, 60000)),
    ("carro", ("carro", "car", "automotivo", "veiculo"),
     (20, 65), (59.9, 169.9), (45, 75), (40, 65), (10, 18), (15000, 70000)),
]
_DEFAULT_CATEGORY = ("geral", (), (18, 50), (59.9, 139.9), (45, 80),
                     (40, 70), (9, 18), (15000, 80000))


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text or "").lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def name_from_link(text: str) -> tuple:
    """Aceita nome ou link colado. Devolve (nome, veio_de_link)."""
    raw = str(text or "").strip()
    if re.match(r"https?://", raw, re.I) or re.match(
            r"^(www\.)?[\w-]+\.(com|com\.br|net|shop|store)(/|$)",
            raw, re.I):
        parsed = urlparse(raw if "://" in raw else "https://" + raw)
        slug = unquote(parsed.path or "").strip("/")
        slug = re.sub(r"\.(html?|php)$", "", slug, flags=re.I)
        words = [w for w in re.split(r"[-_/]+", slug)
                 if w and not w.isdigit() and len(w) > 2
                 and not re.search(r"\d", w)]
        name = " ".join(words[:8]).strip()
        return (name or parsed.netloc, True)
    return raw[:120], False


def _pick(seed: str, key: str, low: float, high: float) -> float:
    digest = hashlib.sha256(f"{seed}:{key}".encode()).hexdigest()
    frac = int(digest[:8], 16) / 0xFFFFFFFF
    return low + frac * (high - low)


def estimate_product(name: str) -> dict:
    """Estimativa determinística pelo nome, com faixas honestas."""
    norm = _normalize(name)
    cat = _DEFAULT_CATEGORY
    for candidate in _CATEGORIES:
        if any(word in norm for word in candidate[1]):
            cat = candidate
            break
    _, _, cost_r, price_r, trend_r, sat_r, ship_r, search_r = cat
    seed = norm or "produto"
    cost = round(_pick(seed, "cost", *cost_r), 2)
    price = round(_pick(seed, "price", *price_r), 2)
    if price < cost * 1.8:  # margem mínima plausível pra testar
        price = round(cost * 2.4, 2)
    return {
        "category": cat[0],
        "data": {
            "name": name,
            "search_volume": int(_pick(seed, "search", *search_r)),
            "trend_velocity": round(_pick(seed, "trend", *trend_r)),
            "cost": cost, "price": price,
            "saturation": round(_pick(seed, "sat", *sat_r)),
            "shipping_days": int(round(_pick(seed, "ship", *ship_r))),
        },
        "ranges": {
            "cost": cost_r, "price": price_r, "trend": trend_r,
            "saturation": sat_r, "shipping_days": ship_r,
            "search_volume": search_r,
        },
        "data_source": "estimate",
    }


def _cj_cost(name: str):
    """Custo real do fornecedor CJ, se configurado e achar produto.
    Devolve (custo, nome_cj) ou None. Nunca inventa."""
    try:
        from app import cj as cj_mod
        if not cj_mod.configured():
            return None
        found = cj_mod.get_client().search_products(name)
    except Exception:
        log.info("simulador: CJ indisponível, usando estimativa")
        return None
    if not found:
        return None
    first = found[0]
    cost = first.get("sell_price")
    if not cost or float(cost) <= 0:
        return None
    return float(cost), str(first.get("name") or name)


OVERRIDE_RANGES = {
    "price": (0.01, 100000), "cost": (0, 100000),
    "search_volume": (0, 100000000), "trend_velocity": (0, 100),
    "saturation": (0, 100), "shipping_days": (1, 120),
    "shipping": (0, 100000), "fees": (0, 100000),
    "taxes": (0, 100000), "return_reserve": (0, 100000),
    "cpc": (0.01, 10000), "cvr_percent": (0.01, 100),
}


def estimate_and_run(name_or_link: str, budget: float = 100,
                     lang: str = "pt", overrides: dict | None = None,
                     allow_brain: bool = True) -> dict:
    """Nome (ou link) + quanto pode investir -> resultado completo.

    O sistema busca/estima o resto. Ajustes manuais opcionais
    (overrides) só entram se o usuário abrir "Quero ajustar os
    números" e preencher — campo vazio não sobrescreve a estimativa.
    """
    name, from_link = name_from_link(name_or_link)
    est = estimate_product(name)
    data = dict(est["data"])
    data_source = "estimate"
    cj_name = ""
    cj = _cj_cost(name)
    if cj:
        data["cost"] = round(cj[0], 2)
        cj_name = cj[1]
        if data["price"] < data["cost"] * 1.8:
            data["price"] = round(data["cost"] * 2.6, 2)
        data_source = "cj_cost_estimate"
    adjusted = False
    for key, value in (overrides or {}).items():
        if value is None or str(value).strip() == "":
            continue
        if key not in OVERRIDE_RANGES:
            continue
        low, high = OVERRIDE_RANGES[key]
        parsed = parse_number(value, low, high)
        if parsed is None:
            # Número inválido/fora do teto: avisa, não ignora calado.
            raise ValueError(key)
        data[key] = parsed
        adjusted = True
    if adjusted:
        data_source = "user_adjusted"
    budget_value = parse_number(budget, 0, 1000000)
    data["budget"] = budget_value if budget_value is not None else 0.0
    result = run_simulation(data, lang=lang, allow_brain=allow_brain)
    result["estimate"] = est
    result["data_source"] = data_source
    result["from_link"] = from_link
    result["cj_name"] = cj_name
    return result
