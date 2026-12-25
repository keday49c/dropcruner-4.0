"""Fluxo prático em 4 passos do DropCruner (linguagem simples).

1. Acha produto (exemplos prontos + análise por nome, em app/main.py)
2. Diz onde apostar (nota + veredito + motivo, app/simulator.py)
3. Diz quanto investir: divide o orçamento do lojista entre os
   produtos analisados, pela nota. "Descarta" recebe zero e a soma
   fecha exatamente o orçamento informado.
4. Vigia e avisa pra parar: a partir das vendas e custos que o
   lojista registra, gera avisos claros (prejuízo, gastou e ainda
   não vendeu, parou de vender).

Regras determinísticas e testáveis; nenhuma promessa de lucro.
"""

import math
from datetime import datetime, timedelta, timezone


def money(lang: str, value: float) -> str:
    """Moeda pelo idioma: PT em R$ (1.234,56), EN em US$ (1,234.56)."""
    if lang == "en":
        return f"US$ {value:,.2f}"
    text = f"{value:,.2f}".replace(",", "X").replace(".", ",") \
        .replace("X", ".")
    return f"R$ {text}"

# Peso por veredito: aposta mais forte pesa mais que testa.
TIER_WEIGHT = {"aggressive": 1.5, "test": 1.0, "discard": 0.0}

# Dias sem venda (depois de já ter vendido) pra avisar que parou.
STALE_SALE_DAYS = 7


def split_budget(candidates: list, total: float) -> list:
    """Divide `total` entre candidatos pela nota; soma fecha o total.

    candidates: dicts com id, name, pas_score, tier.
    Devolve lista com candidate_id, name, tier, score, amount.
    Sem produto aproveitável, tudo zero (não inventa aposta).
    """
    try:
        total = float(total)
    except (TypeError, ValueError):
        total = 0.0
    if not math.isfinite(total) or total < 0:
        total = 0.0
    total = min(total, 1_000_000.0)
    rows = []
    for c in candidates:
        score = float(c.get("pas_score") or 0)
        weight = TIER_WEIGHT.get(c.get("tier") or "", 0.0) * max(score, 0.0)
        rows.append({
            "candidate_id": c.get("id"), "name": c.get("name") or "",
            "tier": c.get("tier") or "", "score": score,
            "weight": weight, "amount": 0.0,
        })
    total_weight = sum(r["weight"] for r in rows)
    if total > 0 and total_weight > 0:
        # Centavos exatos: arredonda e joga a diferença no maior peso,
        # pra soma fechar o orçamento que o lojista informou.
        cents = int(round(total * 100))
        allocated = 0
        for r in rows:
            share = int(round(cents * r["weight"] / total_weight)) \
                if r["weight"] > 0 else 0
            r["amount"] = share / 100.0
            allocated += share
        diff = cents - allocated
        if diff:
            best = max(rows, key=lambda r: r["weight"])
            best["amount"] = round(best["amount"] + diff / 100.0, 2)
    for r in rows:
        r.pop("weight", None)
    rows.sort(key=lambda r: (-r["amount"], -r["score"]))
    return rows


def _parse_dt(value):
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def build_alerts(candidates: list, movements: list,
                 now: datetime | None = None, lang: str = "pt") -> list:
    """Avisos do passo 4 a partir de vendas/custos registrados.

    movements: dicts com candidate_id, amount (positivo=venda,
    negativo=custo), created_at. Regras claras, sem promessa:
    - prejuízo: gastou mais do que entrou nesse produto;
    - gastou e ainda não vendeu: custo registrado, nenhuma venda;
    - parou de vender: já vendeu, mas a última venda foi há
      STALE_SALE_DAYS dias ou mais.
    """
    now = now or datetime.now(timezone.utc)
    by_candidate: dict = {}
    for m in movements:
        cid = m.get("candidate_id")
        if cid is None:
            continue
        agg = by_candidate.setdefault(
            cid, {"in": 0.0, "out": 0.0, "last_sale": None})
        amount = float(m.get("amount") or 0)
        if amount > 0:
            agg["in"] += amount
            when = _parse_dt(m.get("created_at"))
            if when and (agg["last_sale"] is None
                         or when > agg["last_sale"]):
                agg["last_sale"] = when
        elif amount < 0:
            agg["out"] += -amount

    alerts = []
    for c in candidates:
        agg = by_candidate.get(c.get("id"))
        if not agg or (agg["in"] == 0 and agg["out"] == 0):
            continue
        name = c.get("name") or ""
        result = agg["in"] - agg["out"]
        if agg["out"] > 0 and agg["in"] == 0:
            alerts.append({
                "candidate_id": c.get("id"), "name": name,
                "kind": "spent_no_sale",
                "message": (
                    f"Você já gastou {money(lang, agg['out'])} em "
                    f"“{name}” e "
                    "ainda não registrou venda. Segure novos gastos "
                    "até vender a primeira."
                    if lang == "pt" else
                    f"You already spent {money(lang, agg['out'])} on "
                    f"“{name}” "
                    "with no sale recorded yet. Hold new spending "
                    "until the first sale."),
            })
        elif result < 0:
            alerts.append({
                "candidate_id": c.get("id"), "name": name,
                "kind": "loss",
                "message": (
                    f"“{name}” está no prejuízo: entrou "
                    f"{money(lang, agg['in'])} e saiu "
                    f"{money(lang, agg['out'])} "
                    f"(resultado {money(lang, result)}). "
                    "Considere parar de "
                    "investir nesse produto."
                    if lang == "pt" else
                    f"“{name}” is losing money: "
                    f"{money(lang, agg['in'])} in, "
                    f"{money(lang, agg['out'])} out "
                    f"(result {money(lang, result)}). "
                    "Consider stopping investment in this product."),
            })
        elif agg["last_sale"] and \
                agg["last_sale"] <= now - timedelta(days=STALE_SALE_DAYS):
            alerts.append({
                "candidate_id": c.get("id"), "name": name,
                "kind": "stale_sale",
                "message": (
                    f"“{name}” parou de vender: a última venda "
                    f"registrada foi há {STALE_SALE_DAYS} dias ou "
                    "mais. Revise preço e anúncio ou pare de investir."
                    if lang == "pt" else
                    f"“{name}” stopped selling: the last recorded "
                    f"sale was {STALE_SALE_DAYS} days ago or more. "
                    "Review price and listing or stop investing."),
            })
    return alerts
