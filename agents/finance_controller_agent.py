"""
DropCruner 4.0 - Finance Controller Agent
Agente responsável por gerenciar o fluxo financeiro via Stripe.

Processa pagamentos, calcula lucro líquido, gera relatórios P&L
e gerencia a alocação de capital via Treasury Engine.
"""

from crewai import Agent, Task
from crewai.tools import tool
import json

from config.logging_config import get_agent_logger

logger = get_agent_logger("finance_controller")


@tool("get_stripe_balance")
def get_stripe_balance(params: str = "{}") -> str:
    """
    Obtém o saldo atual da conta Stripe.
    Retorna saldo disponível, pendente e total.
    """
    from infrastructure.stripe_api import StripeClient

    try:
        client = StripeClient()
        balance = client.get_balance()

        return json.dumps({
            "available": balance.get("available", []),
            "pending": balance.get("pending", []),
            "total_available": sum(
                b.get("amount", 0) / 100 for b in balance.get("available", [])
            ),
            "total_pending": sum(
                b.get("amount", 0) / 100 for b in balance.get("pending", [])
            ),
        }, indent=2)

    except Exception as e:
        logger.error(f"Erro ao obter saldo Stripe: {e}")
        return json.dumps({"error": str(e)})


@tool("list_recent_transactions")
def list_recent_transactions(params: str = "{}") -> str:
    """
    Lista transações recentes do Stripe.
    Parâmetros opcionais: limit, status, created_after.
    """
    from infrastructure.stripe_api import StripeClient

    try:
        data = json.loads(params) if params else {}
        client = StripeClient()

        charges = client.list_charges(
            limit=int(data.get("limit", 50)),
            status=data.get("status"),
        )

        transactions = []
        for charge in charges:
            transactions.append({
                "id": charge.get("id"),
                "amount": charge.get("amount", 0) / 100,
                "currency": charge.get("currency", "usd"),
                "status": charge.get("status"),
                "created": charge.get("created"),
                "description": charge.get("description", ""),
                "fee": charge.get("application_fee_amount", 0) / 100 if charge.get("application_fee_amount") else 0,
            })

        return json.dumps({
            "count": len(transactions),
            "transactions": transactions,
            "total_amount": sum(t["amount"] for t in transactions),
        }, indent=2)

    except Exception as e:
        logger.error(f"Erro ao listar transações: {e}")
        return json.dumps({"error": str(e)})


@tool("generate_pnl_report")
def generate_pnl_report(period: str = "{}") -> str:
    """
    Gera relatório de Lucros e Perdas (P&L).
    Parâmetros: period_days (padrão: 30).
    """
    from core.treasury_engine import TreasuryEngine
    from datetime import datetime, timedelta

    try:
        data = json.loads(period) if period else {}
        days = int(data.get("period_days", 30))

        treasury = TreasuryEngine()
        period_start = datetime.utcnow() - timedelta(days=days)

        pnl = treasury.generate_pnl(period_start=period_start)

        return json.dumps({
            "period": f"Últimos {days} dias",
            "gross_revenue": pnl.gross_revenue,
            "total_refunds": pnl.total_refunds,
            "net_revenue": pnl.net_revenue,
            "costs": {
                "goods": pnl.cost_of_goods,
                "shipping": pnl.shipping_costs,
                "stripe_fees": pnl.stripe_fees,
                "advertising": pnl.advertising_costs,
                "operational": pnl.operational_costs,
                "total": pnl.total_costs,
            },
            "gross_profit": pnl.gross_profit,
            "gross_margin": f"{pnl.gross_margin_percent:.1f}%",
            "net_profit": pnl.net_profit,
            "net_margin": f"{pnl.net_margin_percent:.1f}%",
            "roas": pnl.roas,
            "transactions": pnl.transactions_count,
        }, indent=2)

    except Exception as e:
        logger.error(f"Erro ao gerar P&L: {e}")
        return json.dumps({"error": str(e)})


@tool("allocate_profits")
def allocate_profits(allocation_data: str = "{}") -> str:
    """
    Executa alocação de lucros conforme modelo de capital.
    40% reinvestimento, 30% expansão, 20% reserva, 10% buffer.
    """
    from core.treasury_engine import TreasuryEngine

    try:
        data = json.loads(allocation_data) if allocation_data else {}
        profit = float(data.get("profit_amount", 0))

        treasury = TreasuryEngine()
        allocation = treasury.allocate_profits(profit if profit > 0 else None)

        return json.dumps({
            "total_profit_allocated": allocation.total_profit,
            "allocation": {
                "reinvestment (40%)": allocation.reinvestment_amount,
                "expansion (30%)": allocation.expansion_amount,
                "reserve (20%)": allocation.reserve_amount,
                "buffer (10%)": allocation.buffer_amount,
            },
            "timestamp": str(allocation.timestamp),
        }, indent=2)

    except Exception as e:
        logger.error(f"Erro na alocação de lucros: {e}")
        return json.dumps({"error": str(e)})


def create_finance_controller_agent() -> Agent:
    """Cria e retorna o Finance Controller Agent configurado."""
    return Agent(
        role="Finance Controller - Controlador Financeiro e Tesoureiro",
        goal=(
            "Gerenciar todo o fluxo financeiro do ecossistema DropCruner via Stripe. "
            "Monitorar receitas, custos, margens e lucro líquido. Executar a alocação "
            "de capital conforme o modelo 40/30/20/10 e gerar relatórios P&L precisos."
        ),
        backstory=(
            "Você é um CFO (Chief Financial Officer) com experiência em gestão "
            "financeira de operações de e-commerce de alto volume. Você trata cada "
            "centavo com rigor contábil e garante que o fluxo de caixa esteja sempre "
            "saudável. Sua especialidade é otimização de capital de giro, gestão de "
            "taxas de processamento (Stripe fees) e maximização de lucro líquido. "
            "Você nunca permite que a operação fique sem buffer de segurança e "
            "sempre mantém reservas estratégicas para oportunidades ou crises."
        ),
        tools=[
            get_stripe_balance,
            list_recent_transactions,
            generate_pnl_report,
            allocate_profits,
        ],
        verbose=True,
        allow_delegation=False,
        max_iter=10,
    )


def create_finance_controller_task(agent: Agent, context_tasks: list = None) -> Task:
    """Cria a tarefa do Finance Controller Agent."""
    return Task(
        description=(
            "Execute a gestão financeira completa do ciclo:\n\n"
            "1. Verifique o saldo atual da conta Stripe.\n"
            "2. Liste as transações recentes e identifique receitas e custos.\n"
            "3. Gere um relatório P&L do período.\n"
            "4. Se houver lucro, execute a alocação de capital:\n"
            "   - 40% para reinvestimento em produtos vencedores\n"
            "   - 30% para expansão de lojas e nichos\n"
            "   - 20% para reserva estratégica\n"
            "   - 10% para buffer operacional\n"
            "5. Identifique oportunidades de redução de custos.\n"
            "6. Reporte o estado financeiro completo."
        ),
        expected_output=(
            "Relatório financeiro JSON com: stripe_balance, pnl_summary, "
            "capital_allocation, cost_optimization_opportunities, "
            "financial_health_score (0-100)."
        ),
        agent=agent,
        context=context_tasks or [],
    )
