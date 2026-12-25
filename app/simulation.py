"""Simulação de cenários (Monte Carlo) com semente fixa.

Pergunta que responde, em linguagem simples: "se eu investir esse
valor em anúncio, com essas premissas, como o resultado costuma se
distribuir?" Cliques = orçamento / CPC; pedidos seguem uma binomial
(cliques, conversão); resultado = pedidos x quanto sobra por venda
menos o gasto com anúncio.

Honestidade obrigatória:
- Semente fixa: mesma premissa, mesmo resultado (reprodutível).
- A frequência de resultado >= 0 é frequência NA SIMULAÇÃO, sob as
  premissas informadas/estimadas — nunca é "probabilidade de
  lucro" nem promessa. A tela rotula assim.
- Premissa estimada continua rotulada como estimada.
"""

import math
import random
from decimal import Decimal

ENGINE_VERSION = "montecarlo-1"
FIXED_SEED = 20261225
DEFAULT_TRIALS = 2000
MAX_CLICKS = 100_000


def _finite(value, field):
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field} inválido") from None
    if not math.isfinite(v):
        raise ValueError(f"{field} inválido")
    return v


def _binomial(rng: random.Random, n: int, p: float) -> int:
    if n <= 0 or p <= 0:
        return 0
    if p >= 1:
        return n
    if n <= 2000:
        return sum(1 for _ in range(n) if rng.random() < p)
    # n grande: aproximação normal (média np, desvio sqrt(np(1-p))),
    # arredondada e limitada a [0, n]. Determinística com a semente.
    mu = n * p
    sigma = math.sqrt(n * p * (1 - p))
    return min(n, max(0, round(rng.gauss(mu, sigma))))


def _percentile(sorted_values, pct: float) -> float:
    if not sorted_values:
        return 0.0
    idx = min(len(sorted_values) - 1,
              max(0, round(pct / 100 * (len(sorted_values) - 1))))
    return sorted_values[idx]


def monte_carlo(budget, cpc, cvr, contribution,
                trials: int = DEFAULT_TRIALS,
                seed: int = FIXED_SEED) -> dict:
    """Distribuição simulada do resultado do investimento.

    budget/cpc/contribution na mesma moeda; cvr é fração (0.02=2%).
    Devolve mediana, faixa p5-p95 e frequência simulada de
    resultado >= 0. Contribuição <= 0 não simula recomendação:
    devolve viable=False e nenhum cenário de investimento.
    """
    budget = _finite(budget, "orçamento")
    cpc = _finite(cpc, "cpc")
    cvr = _finite(cvr, "cvr")
    contribution = _finite(contribution, "contribuição")
    if budget <= 0 or cpc <= 0 or not (0 < cvr <= 1):
        raise ValueError("premissas inválidas")
    trials = int(trials)
    if trials < 100 or trials > 20000:
        raise ValueError("trials inválido")
    if contribution <= 0:
        return {"viable": False, "trials": 0, "seed": seed}

    clicks = min(int(budget // cpc), MAX_CLICKS)
    spend = clicks * cpc
    rng = random.Random(seed)
    results = []
    orders_list = []
    for _ in range(trials):
        orders = _binomial(rng, clicks, cvr)
        orders_list.append(orders)
        results.append(orders * contribution - spend)
    results.sort()
    orders_list.sort()
    non_negative = sum(1 for r in results if r >= 0)
    return {
        "viable": True,
        "seed": seed,
        "trials": trials,
        "clicks": clicks,
        "spend": round(spend, 2),
        "orders_median": _percentile(orders_list, 50),
        "result_median": round(_percentile(results, 50), 2),
        "result_p5": round(_percentile(results, 5), 2),
        "result_p95": round(_percentile(results, 95), 2),
        # Frequência dentro da simulação, sob as premissas.
        # NÃO é probabilidade de lucro.
        "freq_non_negative": round(non_negative / trials, 4),
    }


def jsonable(sim: dict) -> dict:
    return {k: (str(v) if isinstance(v, Decimal) else v)
            for k, v in sim.items()}
