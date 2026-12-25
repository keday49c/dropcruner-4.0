"""Cérebro de decisão do DropCruner: GPT-6.3 na Azure OpenAI.

O GPT-6.3 só RECOMENDA (nota, veredito, quanto investir, motivo,
riscos). Dinheiro, pedido e pagamento continuam código determinístico
e o lojista aprova cada passo. Se a resposta vier fora do padrão, se
a API falhar ou se não houver credencial, quem decide é a fórmula
atual — a tela nunca quebra e a fonte da nota é indicada com honestidade
("análise GPT-6.3" x "nota calculada").

API conferida na documentação Microsoft em 2026-12-25 (Responses API,
Azure OpenAI v1): POST {endpoint}/openai/v1/responses, header
``api-key``, corpo com ``model`` = nome do deployment e ``input``;
saída estruturada via ``text.format`` json_schema strict; resposta em
``output[].content[]`` (type output_text) e ``usage`` com
input_tokens/output_tokens/total_tokens. ``api-version`` é opcional
na v1 (``v1``/``preview``).

Credencial PRÓPRIA do DropCruner, só por ambiente (nunca no repo,
chat ou log; nunca copiar chave de Gaia/Astra/Shezeni):
DROPCRUNER_AZURE_OPENAI_ENDPOINT, DROPCRUNER_AZURE_OPENAI_API_KEY,
DROPCRUNER_AZURE_OPENAI_DEPLOYMENT (padrão: gpt-6.3),
DROPCRUNER_AZURE_OPENAI_API_VERSION (opcional).
Custo estimado opcional: DROPCRUNER_BRAIN_COST_PER_1K_TOKENS (na moeda
de DROPCRUNER_BRAIN_COST_CURRENCY, padrão USD) — sem preço publicado,
nenhum custo é inventado: fica NULL no ledger.
"""

import json
import logging
import math
import os
import time
import urllib.error
import urllib.parse
import urllib.request

log = logging.getLogger("dropcruner.brain")

DEFAULT_DEPLOYMENT = "gpt-6.3"
TIMEOUT_SECONDS = 45
MAX_ATTEMPTS = 2  # 1 tentativa + 1 retry curto (429/5xx/rede)

VERDICTS = ("testa", "aposta", "descarta")
# Veredito da IA -> tier interno já usado no dashboard.
VERDICT_TO_TIER = {"aposta": "aggressive", "testa": "test",
                   "descarta": "discard"}

DECISION_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "nota": {"type": "number", "minimum": 0, "maximum": 100},
        "veredito": {"type": "string", "enum": list(VERDICTS)},
        "investimento_sugerido": {"type": "number", "minimum": 0},
        "motivo": {"type": "string"},
        "riscos": {"type": "array", "items": {"type": "string"},
                   "maxItems": 5},
    },
    "required": ["nota", "veredito", "investimento_sugerido",
                 "motivo", "riscos"],
}


class BrainNotConfigured(Exception):
    """Sem endpoint/chave no ambiente: usa a fórmula, sem mentir."""


class BrainError(Exception):
    """API falhou; mensagem simples, detalhe só no log sem segredo."""


class BrainInvalid(Exception):
    """Resposta fora do padrão: cai para a fórmula."""


def endpoint() -> str:
    return os.getenv("DROPCRUNER_AZURE_OPENAI_ENDPOINT", "").strip()


def api_key() -> str:
    return os.getenv("DROPCRUNER_AZURE_OPENAI_API_KEY", "").strip()


def deployment() -> str:
    return (os.getenv("DROPCRUNER_AZURE_OPENAI_DEPLOYMENT", "")
            .strip() or DEFAULT_DEPLOYMENT)


def configured() -> bool:
    return bool(endpoint() and api_key())


def _responses_url() -> str:
    base = endpoint().rstrip("/")
    for suffix in ("/openai/v1/responses", "/openai/v1", "/openai"):
        if base.endswith(suffix):
            base = base[: -len(suffix)]
            break
    url = base + "/openai/v1/responses"
    version = os.getenv("DROPCRUNER_AZURE_OPENAI_API_VERSION", "").strip()
    if version:
        url += "?" + urllib.parse.urlencode({"api-version": version})
    return url


def _default_transport(method, url, headers, payload):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, method=method,
                                 headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:  # noqa: S310
            return resp.status, json.loads(resp.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        try:
            body = json.loads(e.read().decode("utf-8") or "{}")
        except Exception:
            body = {}
        return e.code, body


def _is_number(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) \
        and math.isfinite(v)


def validate_decision(raw, budget: float) -> dict:
    """Validação rígida de schema/faixas. Qualquer desvio levanta
    BrainInvalid e quem decide é a fórmula. O investimento sugerido
    nunca passa do orçamento que o lojista informou (teto rígido) e
    veredito 'descarta' sugere zero."""
    if not isinstance(raw, dict):
        raise BrainInvalid("decisão não é objeto")
    nota = raw.get("nota")
    if not _is_number(nota) or not (0 <= nota <= 100):
        raise BrainInvalid("nota fora da faixa 0-100")
    veredito = raw.get("veredito")
    if veredito not in VERDICTS:
        raise BrainInvalid("veredito desconhecido")
    investimento = raw.get("investimento_sugerido")
    if not _is_number(investimento) or investimento < 0:
        raise BrainInvalid("investimento inválido")
    motivo = raw.get("motivo")
    if not isinstance(motivo, str) or not motivo.strip() \
            or len(motivo) > 500:
        raise BrainInvalid("motivo inválido")
    riscos = raw.get("riscos")
    if not isinstance(riscos, list) or len(riscos) > 5 or any(
            not isinstance(r, str) or not r.strip() or len(r) > 200
            for r in riscos):
        raise BrainInvalid("riscos inválidos")
    cap = max(float(budget or 0), 0.0)
    investimento = min(float(investimento), cap)
    if veredito == "descarta":
        investimento = 0.0
    return {
        "nota": round(float(nota), 1),
        "veredito": veredito,
        "tier": VERDICT_TO_TIER[veredito],
        "investimento_sugerido": round(investimento, 2),
        "motivo": motivo.strip(),
        "riscos": [r.strip() for r in riscos],
        "source": "gpt63",
    }


def _extract_text(body: dict) -> str:
    if isinstance(body.get("output_text"), str) and body["output_text"]:
        return body["output_text"]
    parts = []
    for item in body.get("output") or []:
        if not isinstance(item, dict):
            continue
        for content in item.get("content") or []:
            if isinstance(content, dict) \
                    and content.get("type") in ("output_text", "text") \
                    and isinstance(content.get("text"), str):
                parts.append(content["text"])
    return "".join(parts)


def _usage(body: dict) -> dict:
    u = body.get("usage") if isinstance(body.get("usage"), dict) else {}
    def _int(k):
        v = u.get(k)
        return int(v) if _is_number(v) and v >= 0 else None
    inp, out = _int("input_tokens"), _int("output_tokens")
    total = _int("total_tokens")
    if total is None and inp is not None and out is not None:
        total = inp + out
    return {"input_tokens": inp, "output_tokens": out,
            "total_tokens": total}


def estimated_cost(total_tokens) -> float | None:
    """Custo estimado só se houver preço configurado; nunca inventado."""
    raw = os.getenv("DROPCRUNER_BRAIN_COST_PER_1K_TOKENS", "").strip()
    if not raw or total_tokens is None:
        return None
    try:
        per_1k = float(raw)
    except ValueError:
        return None
    if per_1k < 0:
        return None
    return round(total_tokens / 1000.0 * per_1k, 6)


class BrainClient:
    """transport injetável para testes: fn(method,url,headers,payload)
    -> (status_http, dict). Nenhum teste chama a rede nem gasta."""

    def __init__(self, transport=None, sleep=None):
        self.transport = transport or _default_transport
        self.sleep = sleep or time.sleep

    def decide_product(self, data: dict, formula_score: float,
                       formula_tier: str, budget: float,
                       lang: str = "pt") -> dict:
        """Devolve a decisão validada + usage. Levanta
        BrainNotConfigured/BrainError/BrainInvalid para o chamador
        cair para a fórmula sem quebrar a tela."""
        if not configured():
            raise BrainNotConfigured("GPT-6.3 sem credencial no ambiente")
        lang_name = "English" if lang == "en" else "português simples"
        instructions = (
            "Você é o cérebro de decisão do DropCruner, uma ferramenta "
            "para lojistas de dropshipping. Analise o produto e "
            "recomende: nota de 0 a 100, veredito (testa, aposta ou "
            "descarta), quanto investir sem passar do orçamento "
            "informado, um motivo curto e os principais riscos. "
            f"Escreva motivo e riscos em {lang_name}, sem termos "
            "técnicos e sem promessa de lucro. Você só recomenda; "
            "quem aprova é o lojista. Responda somente o JSON pedido."
        )
        payload = {
            "model": deployment(),
            "instructions": instructions,
            "input": json.dumps({
                "produto": data,
                "nota_da_formula": formula_score,
                "veredito_da_formula": formula_tier,
                "orcamento_maximo": max(float(budget or 0), 0.0),
            }, ensure_ascii=False),
            "text": {"format": {
                "type": "json_schema",
                "name": "decisao_produto",
                "strict": True,
                "schema": DECISION_SCHEMA,
            }},
            "store": False,
        }
        headers = {"Content-Type": "application/json",
                   "api-key": api_key()}
        url = _responses_url()
        last_error = None
        for attempt in range(MAX_ATTEMPTS):
            try:
                status, body = self.transport("POST", url, headers, payload)
            except Exception as exc:  # rede/timeout: retry curto 1x
                last_error = exc
                log.warning("brain transport falhou (tentativa %s): %s",
                            attempt + 1, type(exc).__name__)
                if attempt + 1 < MAX_ATTEMPTS:
                    self.sleep(1)
                    continue
                raise BrainError(
                    "A análise inteligente não respondeu agora.") from exc
            if not isinstance(body, dict):
                raise BrainInvalid("resposta não é objeto")
            if status == 429 or status >= 500:
                log.warning("brain http=%s (tentativa %s)", status,
                            attempt + 1)
                if attempt + 1 < MAX_ATTEMPTS:
                    self.sleep(1)
                    continue
                raise BrainError(
                    "A análise inteligente está ocupada agora.")
            if status >= 400:
                # Detalhe técnico só no log, sem credencial nem payload.
                err = body.get("error") if isinstance(
                    body.get("error"), dict) else {}
                log.warning("brain http=%s code=%s", status,
                            err.get("code"))
                raise BrainError(
                    "A análise inteligente não conseguiu responder.")
            text = _extract_text(body)
            try:
                raw = json.loads(text)
            except (ValueError, TypeError) as exc:
                raise BrainInvalid("resposta não é JSON") from exc
            decision = validate_decision(raw, budget)
            decision["usage"] = _usage(body)
            decision["deployment"] = deployment()
            return decision
        raise BrainError("A análise inteligente não respondeu agora.") \
            from last_error


# Fábrica substituível nos testes (mock sem rede/gasto).
CLIENT_FACTORY = BrainClient


def get_client() -> BrainClient:
    return CLIENT_FACTORY()
