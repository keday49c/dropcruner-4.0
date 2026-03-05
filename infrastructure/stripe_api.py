"""
DropCruner 4.0 - Stripe API Client
Cliente completo para interação com a Stripe API.

Gerencia pagamentos, saldos, transações, reembolsos e webhooks.
"""

import stripe
from typing import Optional
from datetime import datetime, timedelta

from config.settings import settings
from config.logging_config import get_agent_logger

logger = get_agent_logger("stripe_api")


class StripeClient:
    """
    Cliente para a Stripe API.

    Implementa todas as operações financeiras necessárias para o
    ecossistema DropCruner, incluindo gestão de pagamentos,
    saldos, reembolsos e relatórios.
    """

    def __init__(self):
        stripe.api_key = settings.stripe.secret_key
        self.webhook_secret = settings.stripe.webhook_secret
        logger.info("Stripe Client inicializado")

    # ==========================================
    # Saldo
    # ==========================================

    def get_balance(self) -> dict:
        """Obtém o saldo atual da conta Stripe."""
        try:
            balance = stripe.Balance.retrieve()
            logger.info(
                f"Saldo Stripe: disponível={self._format_balance(balance.available)}, "
                f"pendente={self._format_balance(balance.pending)}"
            )
            return {
                "available": [{"amount": b.amount, "currency": b.currency} for b in balance.available],
                "pending": [{"amount": b.amount, "currency": b.currency} for b in balance.pending],
            }
        except stripe.error.StripeError as e:
            logger.error(f"Erro ao obter saldo Stripe: {e}")
            raise

    # ==========================================
    # Cobranças (Charges)
    # ==========================================

    def list_charges(
        self,
        limit: int = 50,
        status: str = None,
        created_after: datetime = None,
    ) -> list:
        """Lista cobranças/transações recentes."""
        try:
            params = {"limit": min(limit, 100)}
            if created_after:
                params["created"] = {"gte": int(created_after.timestamp())}

            charges = stripe.Charge.list(**params)

            result = []
            for charge in charges.data:
                if status and charge.status != status:
                    continue
                result.append({
                    "id": charge.id,
                    "amount": charge.amount,
                    "currency": charge.currency,
                    "status": charge.status,
                    "created": charge.created,
                    "description": charge.description,
                    "receipt_url": charge.receipt_url,
                    "payment_method": charge.payment_method,
                    "application_fee_amount": getattr(charge, "application_fee_amount", 0),
                })

            logger.info(f"Listadas {len(result)} cobranças")
            return result

        except stripe.error.StripeError as e:
            logger.error(f"Erro ao listar cobranças: {e}")
            raise

    def get_charge(self, charge_id: str) -> dict:
        """Obtém detalhes de uma cobrança específica."""
        try:
            charge = stripe.Charge.retrieve(charge_id)
            return {
                "id": charge.id,
                "amount": charge.amount,
                "currency": charge.currency,
                "status": charge.status,
                "created": charge.created,
                "description": charge.description,
                "receipt_url": charge.receipt_url,
                "refunded": charge.refunded,
                "amount_refunded": charge.amount_refunded,
            }
        except stripe.error.StripeError as e:
            logger.error(f"Erro ao obter cobrança {charge_id}: {e}")
            raise

    # ==========================================
    # Payment Intents
    # ==========================================

    def create_payment_intent(
        self,
        amount: int,
        currency: str = "usd",
        description: str = "",
        metadata: dict = None,
    ) -> dict:
        """Cria um Payment Intent para processar pagamento."""
        try:
            intent = stripe.PaymentIntent.create(
                amount=amount,
                currency=currency,
                description=description,
                metadata=metadata or {},
                automatic_payment_methods={"enabled": True},
            )

            logger.info(
                f"Payment Intent criado: {intent.id} | "
                f"${amount/100:.2f} {currency.upper()}"
            )

            return {
                "id": intent.id,
                "client_secret": intent.client_secret,
                "amount": intent.amount,
                "currency": intent.currency,
                "status": intent.status,
            }

        except stripe.error.StripeError as e:
            logger.error(f"Erro ao criar Payment Intent: {e}")
            raise

    def list_payment_intents(self, limit: int = 50) -> list:
        """Lista Payment Intents recentes."""
        try:
            intents = stripe.PaymentIntent.list(limit=min(limit, 100))
            return [{
                "id": pi.id,
                "amount": pi.amount,
                "currency": pi.currency,
                "status": pi.status,
                "created": pi.created,
            } for pi in intents.data]
        except stripe.error.StripeError as e:
            logger.error(f"Erro ao listar Payment Intents: {e}")
            raise

    # ==========================================
    # Reembolsos
    # ==========================================

    def create_refund(
        self,
        charge_id: str = None,
        payment_intent_id: str = None,
        amount: int = None,
        reason: str = "requested_by_customer",
    ) -> dict:
        """Cria um reembolso."""
        try:
            params = {"reason": reason}
            if charge_id:
                params["charge"] = charge_id
            elif payment_intent_id:
                params["payment_intent"] = payment_intent_id
            if amount:
                params["amount"] = amount

            refund = stripe.Refund.create(**params)

            logger.warning(
                f"Reembolso criado: {refund.id} | "
                f"${refund.amount/100:.2f} | Razão: {reason}"
            )

            return {
                "id": refund.id,
                "amount": refund.amount,
                "currency": refund.currency,
                "status": refund.status,
                "reason": refund.reason,
            }

        except stripe.error.StripeError as e:
            logger.error(f"Erro ao criar reembolso: {e}")
            raise

    # ==========================================
    # Clientes
    # ==========================================

    def create_customer(
        self,
        email: str,
        name: str = "",
        metadata: dict = None,
    ) -> dict:
        """Cria um cliente no Stripe."""
        try:
            customer = stripe.Customer.create(
                email=email,
                name=name,
                metadata=metadata or {},
            )
            logger.info(f"Cliente criado: {customer.id} ({email})")
            return {"id": customer.id, "email": customer.email}
        except stripe.error.StripeError as e:
            logger.error(f"Erro ao criar cliente: {e}")
            raise

    def list_customers(self, limit: int = 50) -> list:
        """Lista clientes."""
        try:
            customers = stripe.Customer.list(limit=min(limit, 100))
            return [{
                "id": c.id,
                "email": c.email,
                "name": c.name,
                "created": c.created,
            } for c in customers.data]
        except stripe.error.StripeError as e:
            logger.error(f"Erro ao listar clientes: {e}")
            raise

    # ==========================================
    # Payouts (Saques)
    # ==========================================

    def list_payouts(self, limit: int = 20) -> list:
        """Lista payouts (saques para conta bancária)."""
        try:
            payouts = stripe.Payout.list(limit=min(limit, 100))
            return [{
                "id": p.id,
                "amount": p.amount,
                "currency": p.currency,
                "status": p.status,
                "arrival_date": p.arrival_date,
                "created": p.created,
            } for p in payouts.data]
        except stripe.error.StripeError as e:
            logger.error(f"Erro ao listar payouts: {e}")
            raise

    # ==========================================
    # Webhooks
    # ==========================================

    def verify_webhook(self, payload: bytes, sig_header: str) -> dict:
        """Verifica e processa um webhook do Stripe."""
        try:
            event = stripe.Webhook.construct_event(
                payload, sig_header, self.webhook_secret
            )
            logger.info(f"Webhook verificado: {event.type} ({event.id})")
            return {
                "id": event.id,
                "type": event.type,
                "data": event.data.object,
            }
        except stripe.error.SignatureVerificationError as e:
            logger.error(f"Webhook com assinatura inválida: {e}")
            raise
        except Exception as e:
            logger.error(f"Erro ao processar webhook: {e}")
            raise

    def create_webhook_endpoint(self, url: str, events: list) -> dict:
        """Cria um endpoint de webhook no Stripe."""
        try:
            endpoint = stripe.WebhookEndpoint.create(
                url=url,
                enabled_events=events,
            )
            logger.info(f"Webhook endpoint criado: {endpoint.id} -> {url}")
            return {
                "id": endpoint.id,
                "url": endpoint.url,
                "status": endpoint.status,
                "secret": endpoint.secret,
            }
        except stripe.error.StripeError as e:
            logger.error(f"Erro ao criar webhook endpoint: {e}")
            raise

    # ==========================================
    # Relatórios
    # ==========================================

    def get_revenue_summary(self, days: int = 30) -> dict:
        """Gera resumo de receita dos últimos N dias."""
        try:
            since = datetime.utcnow() - timedelta(days=days)
            charges = self.list_charges(limit=100, created_after=since)

            successful = [c for c in charges if c["status"] == "succeeded"]
            total_revenue = sum(c["amount"] for c in successful) / 100
            total_fees = sum(c.get("application_fee_amount", 0) or 0 for c in successful) / 100

            return {
                "period_days": days,
                "total_charges": len(charges),
                "successful_charges": len(successful),
                "total_revenue": round(total_revenue, 2),
                "estimated_fees": round(total_fees, 2),
                "net_revenue": round(total_revenue - total_fees, 2),
                "avg_charge_amount": round(total_revenue / len(successful), 2) if successful else 0,
            }

        except Exception as e:
            logger.error(f"Erro ao gerar resumo de receita: {e}")
            return {"error": str(e)}

    # ==========================================
    # Utilitários
    # ==========================================

    def _format_balance(self, balance_list) -> str:
        """Formata lista de saldos para log."""
        parts = []
        for b in balance_list:
            parts.append(f"${b.amount/100:.2f} {b.currency.upper()}")
        return ", ".join(parts) if parts else "$0.00"

    def test_connection(self) -> bool:
        """Testa a conexão com a API Stripe."""
        try:
            stripe.Balance.retrieve()
            logger.info("Conexão Stripe: OK")
            return True
        except stripe.error.AuthenticationError:
            logger.error("Conexão Stripe: FALHA - Chave inválida")
            return False
        except Exception as e:
            logger.error(f"Conexão Stripe: FALHA - {e}")
            return False
