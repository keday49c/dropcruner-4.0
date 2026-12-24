"""
DropCruner 4.0 - Treasury Engine
Motor de alocação de capital e gestão de tesouraria.

Responsável por:
1. Distribuir lucros conforme modelo de alocação (40/30/20/10)
2. Gerenciar fluxo de caixa entre operações
3. Calcular P&L consolidado
4. Controlar reservas e buffers operacionais
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
from enum import Enum

from config.settings import settings
from config.constants import (
    CAPITAL_REINVESTMENT,
    CAPITAL_EXPANSION,
    CAPITAL_RESERVE,
    CAPITAL_BUFFER,
)
from config.logging_config import get_agent_logger
from core.persistence import Persistence

logger = get_agent_logger("treasury_engine")


class TransactionType(str, Enum):
    """Tipos de transação financeira."""
    REVENUE = "revenue"
    COST_PRODUCT = "cost_product"
    COST_SHIPPING = "cost_shipping"
    COST_STRIPE_FEE = "cost_stripe_fee"
    COST_ADVERTISING = "cost_advertising"
    COST_OPERATIONAL = "cost_operational"
    REFUND = "refund"
    ALLOCATION_REINVESTMENT = "allocation_reinvestment"
    ALLOCATION_EXPANSION = "allocation_expansion"
    ALLOCATION_RESERVE = "allocation_reserve"
    ALLOCATION_BUFFER = "allocation_buffer"
    CAPITAL_INJECTION = "capital_injection"
    WITHDRAWAL = "withdrawal"


@dataclass
class Transaction:
    """Registro de transação financeira."""
    transaction_id: str
    transaction_type: TransactionType
    amount: float
    currency: str = "USD"
    description: str = ""
    product_name: Optional[str] = None
    store_id: Optional[str] = None
    stripe_payment_id: Optional[str] = None
    timestamp: datetime = field(default_factory=datetime.utcnow)


@dataclass
class ProfitAndLoss:
    """Demonstrativo de Lucros e Perdas."""
    period_start: datetime
    period_end: datetime
    gross_revenue: float
    total_refunds: float
    net_revenue: float
    cost_of_goods: float
    shipping_costs: float
    stripe_fees: float
    advertising_costs: float
    operational_costs: float
    total_costs: float
    gross_profit: float
    gross_margin_percent: float
    net_profit: float
    net_margin_percent: float
    roas: float
    transactions_count: int


@dataclass
class CapitalAllocation:
    """Resultado de uma alocação de capital."""
    total_profit: float
    reinvestment_amount: float
    expansion_amount: float
    reserve_amount: float
    buffer_amount: float
    timestamp: datetime = field(default_factory=datetime.utcnow)


@dataclass
class TreasuryState:
    """Estado atual da tesouraria."""
    total_balance: float
    reinvestment_pool: float
    expansion_pool: float
    reserve_pool: float
    buffer_pool: float
    total_revenue_lifetime: float
    total_costs_lifetime: float
    total_profit_lifetime: float
    last_allocation: Optional[CapitalAllocation] = None
    timestamp: datetime = field(default_factory=datetime.utcnow)


class TreasuryEngine:
    """
    Motor de tesouraria do DropCruner 4.0.

    Gerencia todo o fluxo financeiro do ecossistema, desde a entrada
    de receita via Stripe até a distribuição de lucros conforme o
    modelo de alocação de capital.
    """

    def __init__(
        self,
        initial_balance: float = 0.0,
        persistence: Persistence | None = None,
        db_path: str | None = None,
    ):
        self.total_balance = initial_balance
        self.reinvestment_pool = 0.0
        self.expansion_pool = 0.0
        self.reserve_pool = 0.0
        self.buffer_pool = 0.0

        # Acumuladores lifetime
        self.total_revenue = 0.0
        self.total_costs = 0.0
        self.total_refunds = 0.0

        # Percentuais de alocação
        self.reinvestment_pct = settings.capital.reinvestment / 100
        self.expansion_pct = settings.capital.expansion / 100
        self.reserve_pct = settings.capital.reserve / 100
        self.buffer_pct = settings.capital.buffer / 100

        # Histórico persistido (SQLite). Antes era só RAM: reiniciar o
        # processo zerava tesouraria e P&L.
        self.persistence = persistence or Persistence(
            db_path or (settings.system.db_path or None)
        )
        self._transactions: list[Transaction] = []
        self._allocations: list[CapitalAllocation] = []
        self._transaction_counter = 0
        self._load_persisted()

        logger.info(
            f"Treasury Engine inicializado | Saldo: ${initial_balance:.2f} | "
            f"Alocação: {settings.capital.reinvestment}/{settings.capital.expansion}/"
            f"{settings.capital.reserve}/{settings.capital.buffer}"
        )

    def record_revenue(
        self,
        amount: float,
        product_name: str,
        store_id: str = "",
        stripe_payment_id: str = "",
    ) -> Transaction:
        """Registra receita de uma venda."""
        tx = self._create_transaction(
            tx_type=TransactionType.REVENUE,
            amount=amount,
            description=f"Venda: {product_name}",
            product_name=product_name,
            store_id=store_id,
            stripe_payment_id=stripe_payment_id,
        )

        self.total_balance += amount
        self.total_revenue += amount

        logger.info(
            f"RECEITA: +${amount:.2f} | Produto: {product_name} | "
            f"Saldo: ${self.total_balance:.2f}"
        )

        return tx

    def record_cost(
        self,
        amount: float,
        cost_type: TransactionType,
        product_name: str = "",
        description: str = "",
    ) -> Transaction:
        """Registra um custo operacional."""
        tx = self._create_transaction(
            tx_type=cost_type,
            amount=-amount,
            description=description or f"Custo: {cost_type.value}",
            product_name=product_name,
        )

        self.total_balance -= amount
        self.total_costs += amount

        logger.info(
            f"CUSTO: -${amount:.2f} ({cost_type.value}) | "
            f"Produto: {product_name} | Saldo: ${self.total_balance:.2f}"
        )

        return tx

    def record_refund(
        self,
        amount: float,
        product_name: str,
        stripe_payment_id: str = "",
    ) -> Transaction:
        """Registra um reembolso."""
        tx = self._create_transaction(
            tx_type=TransactionType.REFUND,
            amount=-amount,
            description=f"Reembolso: {product_name}",
            product_name=product_name,
            stripe_payment_id=stripe_payment_id,
        )

        self.total_balance -= amount
        self.total_refunds += amount

        logger.warning(
            f"REEMBOLSO: -${amount:.2f} | Produto: {product_name} | "
            f"Saldo: ${self.total_balance:.2f}"
        )

        return tx

    def allocate_profits(self, profit_amount: Optional[float] = None) -> CapitalAllocation:
        """
        Distribui lucros conforme o modelo de alocação de capital.

        Modelo padrão:
        - 40% reinvestimento (escalar produtos vencedores)
        - 30% expansão (novas lojas/nichos)
        - 20% reserva estratégica
        - 10% buffer operacional
        """
        if profit_amount is None:
            profit_amount = self.current_profit

        if profit_amount <= 0:
            logger.warning("Sem lucro para alocar")
            return CapitalAllocation(
                total_profit=0,
                reinvestment_amount=0,
                expansion_amount=0,
                reserve_amount=0,
                buffer_amount=0,
            )

        reinvestment = round(profit_amount * self.reinvestment_pct, 2)
        expansion = round(profit_amount * self.expansion_pct, 2)
        reserve = round(profit_amount * self.reserve_pct, 2)
        buffer = round(profit_amount * self.buffer_pct, 2)

        # Atualiza pools
        self.reinvestment_pool += reinvestment
        self.expansion_pool += expansion
        self.reserve_pool += reserve
        self.buffer_pool += buffer

        allocation = CapitalAllocation(
            total_profit=profit_amount,
            reinvestment_amount=reinvestment,
            expansion_amount=expansion,
            reserve_amount=reserve,
            buffer_amount=buffer,
        )

        self._allocations.append(allocation)

        # Registra transações de alocação
        self._create_transaction(
            TransactionType.ALLOCATION_REINVESTMENT, reinvestment,
            "Alocação: Reinvestimento"
        )
        self._create_transaction(
            TransactionType.ALLOCATION_EXPANSION, expansion,
            "Alocação: Expansão"
        )
        self._create_transaction(
            TransactionType.ALLOCATION_RESERVE, reserve,
            "Alocação: Reserva"
        )
        self._create_transaction(
            TransactionType.ALLOCATION_BUFFER, buffer,
            "Alocação: Buffer"
        )

        logger.info(
            f"ALOCAÇÃO DE CAPITAL: Lucro ${profit_amount:.2f} | "
            f"Reinvest: ${reinvestment:.2f} | Expansão: ${expansion:.2f} | "
            f"Reserva: ${reserve:.2f} | Buffer: ${buffer:.2f}"
        )

        return allocation

    def withdraw_from_pool(self, pool_name: str, amount: float) -> bool:
        """Retira capital de um pool específico."""
        pool_map = {
            CAPITAL_REINVESTMENT: "reinvestment_pool",
            CAPITAL_EXPANSION: "expansion_pool",
            CAPITAL_RESERVE: "reserve_pool",
            CAPITAL_BUFFER: "buffer_pool",
        }

        attr = pool_map.get(pool_name)
        if not attr:
            logger.error(f"Pool desconhecido: {pool_name}")
            return False

        current = getattr(self, attr)
        if current < amount:
            logger.warning(
                f"Saldo insuficiente no pool {pool_name}: "
                f"${current:.2f} < ${amount:.2f}"
            )
            return False

        setattr(self, attr, current - amount)
        logger.info(f"Retirada do pool {pool_name}: ${amount:.2f}")
        return True

    def generate_pnl(
        self,
        period_start: Optional[datetime] = None,
        period_end: Optional[datetime] = None,
    ) -> ProfitAndLoss:
        """Gera demonstrativo de P&L para o período especificado."""
        if period_start is None:
            period_start = datetime.min
        if period_end is None:
            period_end = datetime.utcnow()

        # Filtra transações do período
        period_txs = [
            tx for tx in self._transactions
            if period_start <= tx.timestamp <= period_end
        ]

        gross_revenue = sum(
            tx.amount for tx in period_txs if tx.transaction_type == TransactionType.REVENUE
        )
        total_refunds = abs(sum(
            tx.amount for tx in period_txs if tx.transaction_type == TransactionType.REFUND
        ))
        net_revenue = gross_revenue - total_refunds

        cost_of_goods = abs(sum(
            tx.amount for tx in period_txs if tx.transaction_type == TransactionType.COST_PRODUCT
        ))
        shipping_costs = abs(sum(
            tx.amount for tx in period_txs if tx.transaction_type == TransactionType.COST_SHIPPING
        ))
        stripe_fees = abs(sum(
            tx.amount for tx in period_txs if tx.transaction_type == TransactionType.COST_STRIPE_FEE
        ))
        advertising_costs = abs(sum(
            tx.amount for tx in period_txs if tx.transaction_type == TransactionType.COST_ADVERTISING
        ))
        operational_costs = abs(sum(
            tx.amount for tx in period_txs if tx.transaction_type == TransactionType.COST_OPERATIONAL
        ))

        total_costs = cost_of_goods + shipping_costs + stripe_fees + advertising_costs + operational_costs
        gross_profit = net_revenue - cost_of_goods
        net_profit = net_revenue - total_costs

        pnl = ProfitAndLoss(
            period_start=period_start,
            period_end=period_end,
            gross_revenue=gross_revenue,
            total_refunds=total_refunds,
            net_revenue=net_revenue,
            cost_of_goods=cost_of_goods,
            shipping_costs=shipping_costs,
            stripe_fees=stripe_fees,
            advertising_costs=advertising_costs,
            operational_costs=operational_costs,
            total_costs=total_costs,
            gross_profit=gross_profit,
            gross_margin_percent=(gross_profit / net_revenue * 100) if net_revenue > 0 else 0,
            net_profit=net_profit,
            net_margin_percent=(net_profit / net_revenue * 100) if net_revenue > 0 else 0,
            roas=net_revenue / total_costs if total_costs > 0 else 0,
            transactions_count=len(period_txs),
        )

        logger.info(
            f"P&L gerado | Receita: ${net_revenue:.2f} | Custos: ${total_costs:.2f} | "
            f"Lucro: ${net_profit:.2f} | Margem: {pnl.net_margin_percent:.1f}%"
        )

        return pnl

    def get_state(self) -> TreasuryState:
        """Retorna o estado atual da tesouraria."""
        return TreasuryState(
            total_balance=self.total_balance,
            reinvestment_pool=self.reinvestment_pool,
            expansion_pool=self.expansion_pool,
            reserve_pool=self.reserve_pool,
            buffer_pool=self.buffer_pool,
            total_revenue_lifetime=self.total_revenue,
            total_costs_lifetime=self.total_costs,
            total_profit_lifetime=self.current_profit,
            last_allocation=self._allocations[-1] if self._allocations else None,
        )

    @property
    def current_profit(self) -> float:
        """Lucro atual (receita - custos - reembolsos)."""
        return self.total_revenue - self.total_costs - self.total_refunds

    def _create_transaction(
        self,
        tx_type: TransactionType,
        amount: float,
        description: str = "",
        product_name: str = "",
        store_id: str = "",
        stripe_payment_id: str = "",
    ) -> Transaction:
        """Cria e registra uma nova transação."""
        self._transaction_counter += 1
        tx = Transaction(
            transaction_id=f"TX-{self._transaction_counter:08d}",
            transaction_type=tx_type,
            amount=amount,
            description=description,
            product_name=product_name or None,
            store_id=store_id or None,
            stripe_payment_id=stripe_payment_id or None,
        )
        self._transactions.append(tx)
        try:
            self.persistence.save_transaction(tx)
        except Exception as e:  # persistência não pode derrubar a operação
            logger.error(f"Erro ao persistir transação {tx.transaction_id}: {e}")
        return tx

    def _load_persisted(self):
        """Recarrega transações do banco e reconstrói os acumuladores."""
        try:
            rows = self.persistence.load_transactions()
        except Exception as e:
            logger.error(f"Erro ao carregar transações persistidas: {e}")
            return
        for row in rows:
            try:
                tx_type = TransactionType(row["transaction_type"])
            except ValueError:
                continue
            tx = Transaction(
                transaction_id=row["transaction_id"],
                transaction_type=tx_type,
                amount=row["amount"],
                currency=row.get("currency") or "USD",
                description=row.get("description") or "",
                product_name=row.get("product_name"),
                store_id=row.get("store_id"),
                stripe_payment_id=row.get("external_id"),
                timestamp=datetime.fromisoformat(row["created_at"]),
            )
            self._transactions.append(tx)
            if tx_type == TransactionType.REVENUE:
                self.total_balance += tx.amount
                self.total_revenue += tx.amount
            elif tx_type == TransactionType.REFUND:
                self.total_balance += tx.amount  # amount já é negativo
                self.total_refunds += abs(tx.amount)
            elif tx_type.value.startswith("cost_"):
                self.total_balance += tx.amount  # amount já é negativo
                self.total_costs += abs(tx.amount)
        self._transaction_counter = len(self._transactions)
        if rows:
            logger.info(
                f"Tesouraria recarregada: {len(rows)} transações, "
                f"saldo ${self.total_balance:.2f}"
            )
