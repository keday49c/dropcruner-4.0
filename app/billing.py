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
"""

import hashlib
import hmac
import json
import logging
import os
import time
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
    """external_reference pode vir como 'email' ou 'email|plan'."""
    if not ref or "@" not in str(ref):
        return "", ""
    parts = str(ref).split("|")
    email = parts[0].strip().lower()
    plan = parts[1].strip().lower() if len(parts) > 1 else ""
    return (email if "@" in email else ""), (plan if plan in PLANS else "")


def _find_user(c, email, provider, external_id):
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
                      external_id, amount_cents, currency, raw_status):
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
            user = _find_user(c, email, provider, external_id)
            if not user:
                # Sem ledger: o provedor pode reenviar depois que a conta
                # existir / o e-mail casar.
                log.warning("billing %s %s: usuário não encontrado",
                            provider, action)
                return 404, {"error": "unknown user"}
        c.execute(
            "INSERT INTO billing_ledger (provider, event_id, user_id, plan,"
            " action, status, external_id, amount_cents, currency,"
            " created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (provider, event_id, user["id"] if user else None, plan or "",
             action, raw_status or "", external_id or "", amount_cents,
             (currency or "").lower(), db.now_iso()))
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
    email = (obj.get("customer_email")
             or (obj.get("customer_details") or {}).get("email")
             or meta.get("email") or "")
    plan = meta.get("plan", "") if meta.get("plan") in PLANS else ""
    external_id = obj.get("subscription") or obj.get("id") or ""
    amount = obj.get("amount_total", obj.get("amount_paid"))
    currency = obj.get("currency", "")
    if not plan and amount is not None:
        plan = _plan_by_amount(amount, currency) or ""

    if etype == "checkout.session.completed":
        if obj.get("payment_status") != "paid":
            return ("ignore", email, plan, external_id, amount, currency,
                    obj.get("payment_status", ""))
        if not plan:
            return None
        return ("activate", email, plan, external_id, amount, currency,
                "paid")
    if etype == "invoice.paid":
        if not plan:
            return None
        return ("activate", email, plan, external_id, amount, currency,
                "paid")
    if etype in ("customer.subscription.deleted",
                 "customer.subscription.updated"):
        status = obj.get("status", "")
        if etype.endswith("deleted") or status in ("canceled", "unpaid"):
            return ("cancel", email, plan,
                    obj.get("id") or external_id, amount, currency, status)
        return ("ignore", email, plan, external_id, amount, currency, status)
    return ("ignore", email, plan, external_id, amount, currency, etype)


# ------------------------------------------------------------ Mercado Pago
def verify_mp_signature(headers, data_id, secret) -> bool:
    """x-signature do MP: ts=...,v1=HMAC(id:{data.id};request-id:{id};ts:{ts};)"""
    header = headers.get("x-signature", "")
    parts = dict(p.split("=", 1) for p in header.split(",") if "=" in p)
    ts, sig = parts.get("ts", ""), parts.get("v1", "")
    if not ts or not sig or not data_id:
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
    ref_email, ref_plan = _email_from_reference(obj.get("external_reference"))
    email = (obj.get("payer_email") or obj.get("email") or ref_email or "")
    plan = plan or ref_plan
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
                currency, status)
    if status in ("cancelled", "canceled"):
        return ("cancel", email, plan, external_id, amount_cents,
                currency, status)
    return ("ignore", email, plan, external_id, amount_cents, currency,
            status)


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
        if token:
            # Payload é só aviso: o estado vale o que a API confirmar.
            try:
                if "authorized_payment" in mp_type:
                    fetched = _mp_fetch(f"/authorized_payments/{data_id}",
                                        token)
                    pre = _mp_fetch(
                        f"/preapproval/{fetched.get('preapproval_id', '')}",
                        token)
                    fetched = {**pre, **fetched,
                               "preapproval_plan_id":
                                   pre.get("preapproval_plan_id"),
                               "payer_email": pre.get("payer_email"),
                               "external_reference":
                                   pre.get("external_reference")}
                    obj = fetched
                else:
                    obj = _mp_fetch(f"/preapproval/{data_id}", token)
            except Exception:
                log.exception("falha ao confirmar evento MP na API")
                return 502, {"error": "provider confirmation failed"}
        elif mp_secret:
            if not verify_mp_signature(headers, data_id, mp_secret):
                return 401, {"error": "invalid signature"}
            if not obj.get("status"):
                # Aviso mínimo sem estado: sem API não dá pra confirmar.
                return 200, {"received": True, "activated": False,
                             "needs_confirmation": True}
        elif not _shared_secret_ok(headers):
            return 401, {"error": "unauthorized"}
        elif not obj.get("status"):
            return 200, {"received": True, "activated": False,
                         "needs_confirmation": True}
        event_id = str(data.get("id") or
                       f"mp-{mp_type}-{data_id}-{obj.get('status', '')}")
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
    provider = data.get("provider") or "mercadopago"
    external_id = str(data.get("external_id") or "")
    event_id = str(data.get("event_id") or
                   f"legacy-{provider}-{external_id}-{status}-{plan}")
    if status in ("approved", "paid", "active", "authorized"):
        if plan not in PLANS or plan == "free":
            return 400, {"error": "unknown plan"}
        return _record_and_apply(provider, event_id, "activate", email,
                                 plan, external_id, None, "", status)
    if status in ("cancelled", "canceled"):
        return _record_and_apply(provider, event_id, "cancel", email,
                                 plan, external_id, None, "", status)
    return _record_and_apply(provider, event_id, "ignore", email, plan,
                             external_id, None, "", status)
