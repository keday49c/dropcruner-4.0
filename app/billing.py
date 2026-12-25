"""Confirmação de pagamento DropCruner (Mercado Pago PT / Stripe EN).

Regra de ouro: plano pago SÓ ativa com pagamento confirmado pelo provedor
e assinatura/segredo válido. Clique, retorno do checkout ou payload sem
verificação nunca ativam nada.

Verificação, nesta ordem:
- Stripe: se STRIPE_WEBHOOK_SECRET existir, valida a assinatura
  ``Stripe-Signature`` (HMAC-SHA256 de ``t.corpo``). Sem ele, exige o
  segredo compartilhado no header X-DropCruner-Billing-Secret.
- Mercado Pago: se DROPCRUNER_MP_ACCESS_TOKEN existir, confirma o estado
  consultando a API do MP (preapproval/pagamento) — o payload sozinho não
  basta. Se DROPCRUNER_MP_WEBHOOK_SECRET existir, valida o x-signature.
  Sem nenhum dos dois, exige o segredo compartilhado.
- Payload legado interno ({email, plan, status}): sempre segredo
  compartilhado.

Idempotência: cada evento entra uma única vez no billing_ledger
(UNIQUE provider+event_id); repetição responde duplicate sem reaplicar.
Cancelamento confirmado volta o usuário para Free. Toda ativação,
cancelamento e evento ignorado fica gravado no ledger.

Checkout ligado à conta: com credencial própria no ambiente
(DROPCRUNER_MP_ACCESS_TOKEN no PT; DROPCRUNER_STRIPE_SECRET_KEY ou
STRIPE_SECRET_KEY no EN), o checkout é criado por usuário via API —
MP com external_reference "dc:<user_id>:<plan>", Stripe com
client_reference_id e metadata user_id/plan. O webhook prioriza essa
referência para ativar a conta certa mesmo se o e-mail de quem pagou
for diferente do cadastro; e-mail é só fallback. Sem credencial, o
checkout usa os links estáticos CHECKOUT_* (comportamento anterior).
"""

import hashlib
import hmac
import json
import logging
import os
import sqlite3
import time
import urllib.parse
import urllib.request

from app import db
from app.plans import PLANS

log = logging.getLogger("dropcruner.billing")

# IDs públicos dos planos de assinatura MP já criados (sobrescrevíveis por
# ambiente: MP_PLAN_ID_STARTER/PRO/STUDIO). Não são segredo.
DEFAULT_MP_PLAN_IDS = {
    "cbc5db9a1d634891bf51c24ad3c6eab1": "starter",
    "e0f860db23ff43a68fa73d2a7ff3c8fd": "pro",
    "78815360d1284fadb89d045e3d707561": "studio",
}

STRIPE_TOLERANCE_SECONDS = 300


# ------------------------------------------------------------------ utils
def _shared_secret_ok(headers) -> bool:
    secret = os.getenv("DROPCRUNER_BILLING_WEBHOOK_SECRET", "")
    given = headers.get("x-dropcruner-billing-secret", "")
    return bool(secret) and hmac.compare_digest(given, secret)


def _plan_by_amount(amount_cents, currency):
    currency = (currency or "").lower()
    for key, p in PLANS.items():
        if key == "free":
            continue
        expected = None
        if currency == "usd":
            expected = round(p["price_usd"] * 100)
        elif currency == "brl":
            expected = round(p["price_brl"] * 100)
        if expected is not None and amount_cents == expected:
            return key
    return None


def _plan_by_mp_plan_id(plan_id):
    if not plan_id:
        return None
    for key in ("starter", "pro", "studio"):
        if os.getenv(f"MP_PLAN_ID_{key.upper()}", "") == plan_id:
            return key
    return DEFAULT_MP_PLAN_IDS.get(plan_id)


def _email_from_reference(ref):
    """external_reference legado pode vir como 'email' ou 'email|plan'."""
    if not ref or "@" not in str(ref):
        return "", ""
    parts = str(ref).split("|")
    email = parts[0].strip().lower()
    plan = parts[1].strip().lower() if len(parts) > 1 else ""
    return (email if "@" in email else ""), (plan if plan in PLANS else "")


def account_reference(user_id, plan) -> str:
    """Referência que amarra o pagamento à conta: 'dc:<user_id>:<plan>'."""
    return f"dc:{int(user_id)}:{plan}"


def _user_from_reference(ref):
    """'dc:<user_id>:<plan>' -> (user_id, plan); qualquer outra coisa
    -> (None, ''). Referência malformada nunca vira conta."""
    if not ref:
        return None, ""
    parts = str(ref).strip().split(":")
    if len(parts) != 3 or parts[0] != "dc" or not parts[1].isdigit():
        return None, ""
    plan = parts[2].strip().lower()
    return int(parts[1]), (plan if plan in PLANS else "")


def _coerce_user_id(value):
    """metadata/client_reference_id -> int positivo ou None."""
    try:
        uid = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return uid if uid > 0 else None


def mp_plan_id_for(plan) -> str:
    """ID do plano de assinatura MP do plano DropCruner (ambiente vence)."""
    env = os.getenv(f"MP_PLAN_ID_{plan.upper()}", "")
    if env:
        return env
    for plan_id, key in DEFAULT_MP_PLAN_IDS.items():
        if key == plan:
            return plan_id
    return ""


def _find_user(c, email, provider, external_id, user_id=None):
    if user_id:
        # Referência de conta manda: ativa exatamente essa conta, mesmo
        # com e-mail pagador diferente. Se a conta não existe, NÃO cai
        # para o e-mail — referência errada não ativa conta errada.
        return c.execute("SELECT id, plan FROM users WHERE id=?",
                         (user_id,)).fetchone()
    if email:
        row = c.execute("SELECT id, plan FROM users WHERE email=?",
                        (email.strip().lower(),)).fetchone()
        if row:
            return row
    if external_id:
        row = c.execute(
            "SELECT u.id, u.plan FROM subscriptions s JOIN users u"
            " ON u.id=s.user_id WHERE s.provider=? AND s.external_id=?"
            " ORDER BY s.id DESC LIMIT 1",
            (provider, external_id)).fetchone()
        if row:
            return row
    return None


def _record_and_apply(provider, event_id, action, email, plan,
                      external_id, amount_cents, currency, raw_status,
                      user_id=None):
    """Grava no ledger e aplica. Retorna (http_status, payload_dict)."""
    with db.conn() as c:
        seen = c.execute(
            "SELECT id FROM billing_ledger WHERE provider=? AND event_id=?",
            (provider, event_id)).fetchone()
        if seen:
            return 200, {"received": True, "duplicate": True,
                         "activated": False}
        user = None
        if action in ("activate", "cancel"):
            user = _find_user(c, email, provider, external_id, user_id)
            if not user:
                # Sem ledger: o provedor pode reenviar depois que a conta
                # existir / o e-mail casar.
                log.warning("billing %s %s: usuário não encontrado",
                            provider, action)
                return 404, {"error": "unknown user"}
        if action == "cancel":
            # E-mail sozinho NUNCA cancela: só cancela se o external_id
            # do evento casar com uma assinatura ATIVA deste usuário
            # neste provedor. Sem casamento, ignora sem gravar ledger
            # (o provedor pode reenviar quando o vínculo existir).
            match = None
            if external_id:
                match = c.execute(
                    "SELECT id FROM subscriptions WHERE user_id=?"
                    " AND provider=? AND external_id=?"
                    " AND status='active'",
                    (user["id"], provider, external_id)).fetchone()
            if not match:
                log.warning(
                    "billing %s cancel ignorado: external_id não casa "
                    "com assinatura ativa do usuário %s",
                    provider, user["id"])
                return 200, {"received": True, "activated": False,
                             "cancelled": False, "ignored": True}
        try:
            c.execute(
                "INSERT INTO billing_ledger (provider, event_id, user_id,"
                " plan, action, status, external_id, amount_cents,"
                " currency, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (provider, event_id, user["id"] if user else None,
                 plan or "", action, raw_status or "",
                 external_id or "", amount_cents,
                 (currency or "").lower(), db.now_iso()))
        except sqlite3.IntegrityError:
            # UNIQUE(provider,event_id): entrega repetida em corrida
            # é duplicado, não erro nem reaplicação.
            return 200, {"received": True, "duplicate": True,
                         "activated": False}
        if action == "activate":
            c.execute(
                "UPDATE users SET plan=?, plan_status='active' WHERE id=?",
                (plan, user["id"]))
            cur = c.execute(
                "UPDATE subscriptions SET status='active', external_id=?,"
                " updated_at=? WHERE user_id=? AND plan=? AND provider=?"
                " AND status='pending'",
                (external_id or "", db.now_iso(), user["id"], plan, provider))
            if cur.rowcount == 0:
                c.execute(
                    "INSERT INTO subscriptions (user_id, plan, provider,"
                    " external_id, status, created_at, updated_at)"
                    " VALUES (?,?,?,?,'active',?,?)",
                    (user["id"], plan, provider, external_id or "",
                     db.now_iso(), db.now_iso()))
            return 200, {"received": True, "activated": True, "plan": plan}
        if action == "cancel":
            c.execute(
                "UPDATE users SET plan='free', plan_status='active'"
                " WHERE id=?", (user["id"],))
            c.execute(
                "UPDATE subscriptions SET status='cancelled', updated_at=?"
                " WHERE user_id=? AND provider=? AND status='active'",
                (db.now_iso(), user["id"], provider))
            return 200, {"received": True, "activated": False,
                         "cancelled": True, "plan": "free"}
        return 200, {"received": True, "activated": False}


# ----------------------------------------------------------------- Stripe
def verify_stripe_signature(raw_body: bytes, header: str, secret: str,
                            now=None) -> bool:
    parts = dict(p.split("=", 1) for p in header.split(",") if "=" in p)
    ts, sig = parts.get("t", ""), parts.get("v1", "")
    if not ts.isdigit() or not sig:
        return False
    if abs((now or time.time()) - int(ts)) > STRIPE_TOLERANCE_SECONDS:
        return False
    expected = hmac.new(secret.encode(), f"{ts}.".encode() + raw_body,
                        hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig)


def _stripe_event(data):
    """Normaliza evento Stripe -> dict p/ _record_and_apply ou None."""
    etype = data.get("type", "")
    obj = (data.get("data") or {}).get("object") or {}
    meta = obj.get("metadata") or {}
    sub_meta = ((obj.get("subscription_details") or {}).get("metadata")
                or {})
    email = (obj.get("customer_email")
             or (obj.get("customer_details") or {}).get("email")
             or meta.get("email") or "")
    # Conta certa vem da referência do checkout, não do e-mail pagador.
    user_id = (_coerce_user_id(obj.get("client_reference_id"))
               or _coerce_user_id(meta.get("user_id"))
               or _coerce_user_id(sub_meta.get("user_id")))
    plan = meta.get("plan", "") if meta.get("plan") in PLANS else ""
    if not plan and sub_meta.get("plan") in PLANS:
        plan = sub_meta["plan"]
    external_id = obj.get("subscription") or obj.get("id") or ""
    amount = obj.get("amount_total", obj.get("amount_paid"))
    currency = obj.get("currency", "")
    if not plan and amount is not None:
        plan = _plan_by_amount(amount, currency) or ""

    if etype == "checkout.session.completed":
        if obj.get("payment_status") != "paid":
            return ("ignore", email, plan, external_id, amount, currency,
                    obj.get("payment_status", ""), user_id)
        if not plan:
            return None
        return ("activate", email, plan, external_id, amount, currency,
                "paid", user_id)
    if etype == "invoice.paid":
        if not plan:
            return None
        return ("activate", email, plan, external_id, amount, currency,
                "paid", user_id)
    if etype in ("customer.subscription.deleted",
                 "customer.subscription.updated"):
        status = obj.get("status", "")
        if etype.endswith("deleted") or status in ("canceled", "unpaid"):
            return ("cancel", email, plan,
                    obj.get("id") or external_id, amount, currency, status,
                    user_id)
        return ("ignore", email, plan, external_id, amount, currency, status,
                user_id)
    return ("ignore", email, plan, external_id, amount, currency, etype,
            user_id)


# ------------------------------------------------------------ Mercado Pago
MP_SIGNATURE_TOLERANCE_SECONDS = 300


def mp_signature_ts(headers) -> str:
    header = headers.get("x-signature", "")
    parts = dict(p.split("=", 1) for p in header.split(",") if "=" in p)
    return parts.get("ts", "")


def verify_mp_signature(headers, data_id, secret, now=None) -> bool:
    """x-signature do MP: ts=...,v1=HMAC(id:{data.id};request-id:{id};ts:{ts};)

    Além da assinatura, o ts precisa ser fresco (5 min): notificação
    antiga capturada não pode ser reaplicada depois.
    """
    header = headers.get("x-signature", "")
    parts = dict(p.split("=", 1) for p in header.split(",") if "=" in p)
    ts, sig = parts.get("ts", ""), parts.get("v1", "")
    if not ts or not sig or not data_id:
        return False
    try:
        ts_value = float(ts)
    except ValueError:
        return False
    if ts_value > 1e12:  # MP manda ts em milissegundos
        ts_value /= 1000.0
    if abs((now or time.time()) - ts_value) > \
            MP_SIGNATURE_TOLERANCE_SECONDS:
        return False
    manifest = (f"id:{data_id};"
                f"request-id:{headers.get('x-request-id', '')};ts:{ts};")
    expected = hmac.new(secret.encode(), manifest.encode(),
                        hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig)


def _mp_fetch(path, token):
    req = urllib.request.Request(
        f"https://api.mercadopago.com{path}",
        headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=15) as resp:  # noqa: S310
        return json.loads(resp.read().decode("utf-8"))


def _mp_normalize(obj, fallback_status=""):
    """Objeto preapproval/pagamento MP -> tupla de ação ou None."""
    status = (obj.get("status") or fallback_status or "").lower()
    plan = _plan_by_mp_plan_id(obj.get("preapproval_plan_id")) or ""
    # Conta certa vem do external_reference do checkout ligado à conta;
    # payer_email pode ser outro e-mail e vira só fallback.
    user_id, ref_plan = _user_from_reference(obj.get("external_reference"))
    ref_email, legacy_plan = _email_from_reference(
        obj.get("external_reference"))
    email = (obj.get("payer_email") or obj.get("email") or ref_email or "")
    plan = plan or ref_plan or legacy_plan
    amount = obj.get("transaction_amount")
    currency = obj.get("currency_id", "BRL")
    amount_cents = round(amount * 100) if isinstance(amount, (int, float)) \
        else None
    if not plan and amount_cents is not None:
        plan = _plan_by_amount(amount_cents, currency) or ""
    external_id = str(obj.get("preapproval_id") or obj.get("id") or "")
    if status in ("authorized", "active", "approved"):
        if not plan:
            return None
        return ("activate", email, plan, external_id, amount_cents,
                currency, status, user_id)
    if status in ("cancelled", "canceled"):
        return ("cancel", email, plan, external_id, amount_cents,
                currency, status, user_id)
    return ("ignore", email, plan, external_id, amount_cents, currency,
            status, user_id)


# ------------------------------------------------- checkout ligado à conta
class CheckoutError(Exception):
    """Falha ao criar o checkout no provedor. A tela mostra mensagem
    simples; detalhe fica só no log interno, sem segredo."""


def _mp_api_post(path, token, payload):
    req = urllib.request.Request(
        f"https://api.mercadopago.com{path}",
        data=json.dumps(payload).encode("utf-8"), method="POST",
        headers={"Authorization": f"Bearer {token}",
                 "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as resp:  # noqa: S310
        return json.loads(resp.read().decode("utf-8"))


def _stripe_api_post(path, secret, form):
    req = urllib.request.Request(
        f"https://api.stripe.com{path}",
        data=urllib.parse.urlencode(form).encode("utf-8"), method="POST",
        headers={"Authorization": f"Bearer {secret}",
                 "Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=20) as resp:  # noqa: S310
        return json.loads(resp.read().decode("utf-8"))


def create_account_checkout(user, plan, lang, base_url):
    """Cria checkout amarrado à conta. Retorna (url, external_id,
    provider) ou None quando não há credencial no ambiente (aí o
    chamador usa o link estático CHECKOUT_*). Levanta CheckoutError
    se o provedor recusar — nunca vaza detalhe nem segredo."""
    base = (base_url or "").rstrip("/")
    if lang == "en":
        secret = (os.getenv("DROPCRUNER_STRIPE_SECRET_KEY", "")
                  or os.getenv("STRIPE_SECRET_KEY", ""))
        if not secret:
            return None
        form = {
            "mode": "subscription",
            "customer_email": user["email"],
            "client_reference_id": str(user["id"]),
            "metadata[user_id]": str(user["id"]),
            "metadata[plan]": plan,
            "subscription_data[metadata][user_id]": str(user["id"]),
            "subscription_data[metadata][plan]": plan,
            "success_url": f"{base}/billing/return?lang=en",
            "cancel_url": f"{base}/pricing?lang=en",
            "line_items[0][quantity]": "1",
        }
        price_id = os.getenv(f"STRIPE_PRICE_{plan.upper()}", "")
        if price_id:
            form["line_items[0][price]"] = price_id
        else:
            form.update({
                "line_items[0][price_data][currency]": "usd",
                "line_items[0][price_data][unit_amount]":
                    str(round(PLANS[plan]["price_usd"] * 100)),
                "line_items[0][price_data][recurring][interval]": "month",
                "line_items[0][price_data][product_data][name]":
                    f"DropCruner {PLANS[plan]['name']}",
            })
        try:
            session = _stripe_api_post("/v1/checkout/sessions", secret, form)
        except Exception:
            log.exception("falha ao criar checkout Stripe p/ usuário %s",
                          user["id"])
            raise CheckoutError("stripe checkout failed") from None
        url = session.get("url") or ""
        if url and not url.startswith("https://"):
            log.warning("checkout Stripe com url não-https recusado")
            raise CheckoutError("stripe checkout url not https")
        if not url:
            log.warning("checkout Stripe sem url p/ usuário %s", user["id"])
            raise CheckoutError("stripe checkout without url")
        return url, str(session.get("id") or ""), "stripe"

    token = os.getenv("DROPCRUNER_MP_ACCESS_TOKEN", "")
    if not token:
        return None
    payload = {
        "preapproval_plan_id": mp_plan_id_for(plan),
        "payer_email": user["email"],
        "external_reference": account_reference(user["id"], plan),
        "back_url": f"{base}/billing/return",
        "reason": f"DropCruner {PLANS[plan]['name']}",
    }
    try:
        pre = _mp_api_post("/preapproval", token, payload)
    except Exception:
        log.exception("falha ao criar assinatura MP p/ usuário %s",
                      user["id"])
        raise CheckoutError("mercadopago checkout failed") from None
    url = pre.get("init_point") or pre.get("sandbox_init_point") or ""
    if url and not url.startswith("https://"):
        log.warning("assinatura MP com url não-https recusada")
        raise CheckoutError("mercadopago checkout url not https")
    if not url:
        log.warning("assinatura MP sem init_point p/ usuário %s",
                    user["id"])
        raise CheckoutError("mercadopago checkout without url")
    return url, str(pre.get("id") or ""), "mercadopago"


# ------------------------------------------------------------------ entrada
def handle_webhook(raw_body: bytes, headers):
    """Processa o webhook. Retorna (http_status, payload_dict)."""
    try:
        data = json.loads(raw_body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        return 400, {"error": "invalid json"}
    if not isinstance(data, dict):
        return 400, {"error": "invalid payload"}

    # --- Stripe (assinatura própria ou segredo compartilhado)
    if headers.get("stripe-signature") or str(
            data.get("type", "")).startswith(("checkout.", "invoice.",
                                              "customer.subscription")):
        secret = os.getenv("STRIPE_WEBHOOK_SECRET", "")
        if secret:
            if not verify_stripe_signature(
                    raw_body, headers.get("stripe-signature", ""), secret):
                return 401, {"error": "invalid signature"}
        elif not _shared_secret_ok(headers):
            return 401, {"error": "unauthorized"}
        event_id = data.get("id") or ""
        if not event_id:
            return 400, {"error": "missing event id"}
        norm = _stripe_event(data)
        if norm is None:
            return 400, {"error": "unknown plan"}
        return _record_and_apply("stripe", event_id, *norm)

    # --- Mercado Pago (consulta à API / x-signature / segredo compartilhado)
    mp_type = str(data.get("type") or data.get("topic") or "")
    if mp_type.startswith("subscription") or "preapproval" in mp_type \
            or headers.get("x-signature"):
        obj = data.get("data") or {}
        data_id = str(obj.get("id") or "")
        token = os.getenv("DROPCRUNER_MP_ACCESS_TOKEN", "")
        mp_secret = os.getenv("DROPCRUNER_MP_WEBHOOK_SECRET", "")
        # Com segredo de webhook, a assinatura é SEMPRE exigida —
        # mesmo havendo token p/ consultar a API depois.
        if mp_secret:
            if not verify_mp_signature(headers, data_id, mp_secret):
                return 401, {"error": "invalid signature"}
        if token:
            # Payload é só aviso: o estado vale o que a API confirmar.
            # data_id vai quoted: nunca vira caminho arbitrário.
            quoted = urllib.parse.quote(data_id, safe="")
            try:
                if "authorized_payment" in mp_type:
                    fetched = _mp_fetch(
                        f"/authorized_payments/{quoted}", token)
                    pre_id = urllib.parse.quote(
                        str(fetched.get("preapproval_id", "")), safe="")
                    pre = _mp_fetch(f"/preapproval/{pre_id}", token)
                    fetched = {**pre, **fetched,
                               "preapproval_plan_id":
                                   pre.get("preapproval_plan_id"),
                               "payer_email": pre.get("payer_email"),
                               "external_reference":
                                   pre.get("external_reference")}
                    obj = fetched
                else:
                    obj = _mp_fetch(f"/preapproval/{quoted}", token)
            except Exception:
                log.exception("falha ao confirmar evento MP na API")
                return 502, {"error": "provider confirmation failed"}
        elif mp_secret:
            if not obj.get("status"):
                # Aviso mínimo sem estado: sem API não dá pra confirmar.
                return 200, {"received": True, "activated": False,
                             "needs_confirmation": True}
        elif not _shared_secret_ok(headers):
            return 401, {"error": "unauthorized"}
        elif not obj.get("status"):
            return 200, {"received": True, "activated": False,
                         "needs_confirmation": True}
        # event_id só de campos assinados (data.id + ts do manifesto),
        # nunca do id solto do corpo: replay com id trocado continua
        # duplicado. Sem assinatura (segredo compartilhado interno),
        # data.id + status confirmado.
        sig_ts = mp_signature_ts(headers)
        if sig_ts:
            event_id = f"mp-{data_id}-{sig_ts}"
        else:
            event_id = f"mp-{data_id}-{obj.get('status', '')}"
        norm = _mp_normalize(obj)
        if norm is None:
            return 400, {"error": "unknown plan"}
        return _record_and_apply("mercadopago", event_id, *norm)

    # --- Legado interno: sempre segredo compartilhado
    if not _shared_secret_ok(headers):
        return 401, {"error": "unauthorized"}
    status = str(data.get("status", "")).lower()
    plan = data.get("plan", "")
    email = (data.get("email") or "").strip().lower()
    ref_user_id, ref_plan = _user_from_reference(
        data.get("external_reference"))
    user_id = (_coerce_user_id(data.get("user_id"))
               or _coerce_user_id(data.get("client_reference_id"))
               or ref_user_id)
    plan = plan or ref_plan
    provider = data.get("provider") or "mercadopago"
    external_id = str(data.get("external_id") or "")
    event_id = str(data.get("event_id") or
                   f"legacy-{provider}-{external_id}-{status}-{plan}")
    if status in ("approved", "paid", "active", "authorized"):
        if plan not in PLANS or plan == "free":
            return 400, {"error": "unknown plan"}
        return _record_and_apply(provider, event_id, "activate", email,
                                 plan, external_id, None, "", status,
                                 user_id)
    if status in ("cancelled", "canceled"):
        return _record_and_apply(provider, event_id, "cancel", email,
                                 plan, external_id, None, "", status,
                                 user_id)
    return _record_and_apply(provider, event_id, "ignore", email, plan,
                             external_id, None, "", status, user_id)
