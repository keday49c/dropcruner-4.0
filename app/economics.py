"""Economia unitária do produto, em linguagem simples.

Conta de uma venda: preço menos custo do produto, frete, taxas,
impostos e reserva pra devolução = quanto sobra por venda
(contribuição). É esse valor que diz quanto dá pra pagar pra
conseguir um cliente sem perder dinheiro (CPA de equilíbrio).

Regras honestas:
- Tudo em Decimal, sem erro de ponto flutuante na conta do lojista.
- Se não sobra nada (contribuição <= 0), o produto é inviável do
  jeito que está e NÃO geramos recomendação de investimento.
- Premissa estimada é rotulada como estimada; o lojista pode
  ajustar frete/taxas/impostos/reserva/CPC na tela.
- Nota do produto nunca é porcentagem de chance de lucro.
"""

from decimal import Decimal, InvalidOperation

ENGINE_VERSION = "economics-1"

# Premissas padrão quando o lojista não ajusta (rotuladas como
# estimativa na tela): frete 12% do preço, taxas 5% (pagamento +
# plataforma), impostos 6%, reserva de devolução 3%, clique (CPC)
# estimado em 1,5% do preço e conversão (CVR) estimada de 2%.
DEFAULT_RATES = {
    "shipping": Decimal("0.12"),
    "fees": Decimal("0.05"),
    "taxes": Decimal("0.06"),
    "return_reserve": Decimal("0.03"),
}
DEFAULT_CPC_RATE = Decimal("0.015")
DEFAULT_CVR = Decimal("0.02")  # 2% dos cliques viram venda (estimativa)

_CENT = Decimal("0.01")


def _dec(value, field: str) -> Decimal:
    try:
        d = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValueError(f"{field} inválido") from None
    if not d.is_finite() or d < 0:
        raise ValueError(f"{field} inválido")
    return d


def _money(d: Decimal) -> Decimal:
    return d.quantize(_CENT)


def unit_economics(price, product_cost, shipping, fees, taxes,
                   return_reserve, cpc=None) -> dict:
    """Economia de uma venda. Valores em Decimal (2 casas).

    Caso de aceite: preço 149.90, custo 54, frete 18, taxas 7.50,
    impostos 6, reserva 6.40 -> sobra 58.00 e CPA de equilíbrio
    58.00. Com CPC 1.45: CVR de equilíbrio 2,5% e ROAS de
    equilíbrio ~2,58.
    """
    price = _dec(price, "preço")
    if price <= 0:
        raise ValueError("preço inválido")
    cost = _dec(product_cost, "custo")
    shipping = _dec(shipping, "frete")
    fees = _dec(fees, "taxas")
    taxes = _dec(taxes, "impostos")
    reserve = _dec(return_reserve, "reserva")
    contribution = _money(price - cost - shipping - fees - taxes - reserve)
    viable = contribution > 0
    result = {
        "price": _money(price),
        "product_cost": _money(cost),
        "shipping": _money(shipping),
        "fees": _money(fees),
        "taxes": _money(taxes),
        "return_reserve": _money(reserve),
        "contribution": contribution,
        "viable": viable,
        # Quanto pode pagar por cliente sem perder nessa conta.
        "break_even_cpa": contribution if viable else None,
        "break_even_cvr": None,   # fração (0.025 = 2,5%)
        "break_even_roas": None,  # receita / gasto com anúncio
        "cpc": None,
    }
    if viable:
        result["break_even_roas"] = (price / contribution).quantize(
            Decimal("0.0001"))
        if cpc is not None:
            cpc_d = _dec(cpc, "cpc")
            if cpc_d > 0:
                result["cpc"] = _money(cpc_d)
                result["break_even_cvr"] = (cpc_d / contribution).quantize(
                    Decimal("0.000001"))
    return result


def estimated_assumptions(price, overrides: dict | None = None) -> dict:
    """Premissas da conta: estimadas por padrão, ajustáveis.

    overrides pode trazer shipping/fees/taxes/return_reserve/cpc/cvr
    já validados (float/str/Decimal). Devolve valores Decimal e a
    origem de cada premissa ('estimado' ou 'informado'), pra tela
    rotular com honestidade.
    """
    price_d = _dec(price, "preço")
    overrides = overrides or {}
    values, origins = {}, {}
    for field, rate in DEFAULT_RATES.items():
        if overrides.get(field) is not None:
            values[field] = _money(_dec(overrides[field], field))
            origins[field] = "informado"
        else:
            values[field] = _money(price_d * rate)
            origins[field] = "estimado"
    if overrides.get("cpc") is not None:
        values["cpc"] = _money(_dec(overrides["cpc"], "cpc"))
        origins["cpc"] = "informado"
    else:
        values["cpc"] = _money(max(price_d * DEFAULT_CPC_RATE,
                                   Decimal("0.10")))
        origins["cpc"] = "estimado"
    if overrides.get("cvr") is not None:
        cvr = _dec(overrides["cvr"], "cvr")
        if cvr <= 0 or cvr > 1:
            raise ValueError("cvr inválido")
        values["cvr"] = cvr
        origins["cvr"] = "informado"
    else:
        values["cvr"] = DEFAULT_CVR
        origins["cvr"] = "estimado"
    return {"values": values, "origins": origins}


def economics_for(price, product_cost, overrides: dict | None = None):
    """Atalho: premissas (estimadas/ajustadas) + economia unitária."""
    assumptions = estimated_assumptions(price, overrides)
    v = assumptions["values"]
    econ = unit_economics(price, product_cost, v["shipping"], v["fees"],
                          v["taxes"], v["return_reserve"], cpc=v["cpc"])
    econ["assumptions"] = assumptions
    econ["cvr"] = v["cvr"]
    return econ


def jsonable(econ: dict) -> dict:
    """Versão serializável (strings) pra gravar no decision ledger."""
    out = {}
    for key, value in econ.items():
        if isinstance(value, Decimal):
            out[key] = str(value)
        elif key == "assumptions":
            out[key] = {
                "values": {k: str(v) for k, v in value["values"].items()},
                "origins": dict(value["origins"]),
            }
        else:
            out[key] = value
    return out
