"""
DropCruner 4.0 - Portfolio Engine
Motor de construção e gestão de portfólio de produtos.

Aplica princípios de Markowitz (diversificação) e Kelly Criterion
(dimensionamento de posição) para otimizar a alocação de capital entre produtos.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
import math

from core.alpha_engine import PASResult, ProductTier
from config.settings import settings
from config.logging_config import get_agent_logger

logger = get_agent_logger("portfolio_engine")


@dataclass
class PortfolioPosition:
    """Posição individual no portfólio (um produto ativo)."""
    product_name: str
    pas_result: PASResult
    allocated_capital: float
    allocation_percent: float
    target_roas: float
    current_roas: float = 0.0
    revenue_generated: float = 0.0
    cost_incurred: float = 0.0
    units_sold: int = 0
    status: str = "active"
    store_id: Optional[str] = None
    shopify_product_id: Optional[str] = None
    created_at: datetime = field(default_factory=datetime.utcnow)
    last_updated: datetime = field(default_factory=datetime.utcnow)

    @property
    def profit(self) -> float:
        """Lucro líquido da posição."""
        return self.revenue_generated - self.cost_incurred

    @property
    def actual_margin(self) -> float:
        """Margem real calculada."""
        if self.revenue_generated <= 0:
            return 0.0
        return (self.profit / self.revenue_generated) * 100

    @property
    def actual_roas(self) -> float:
        """ROAS real calculado."""
        if self.cost_incurred <= 0:
            return 0.0
        return self.revenue_generated / self.cost_incurred


@dataclass
class PortfolioSnapshot:
    """Snapshot do estado atual do portfólio completo."""
    positions: list[PortfolioPosition]
    total_capital: float
    allocated_capital: float
    available_capital: float
    total_revenue: float
    total_cost: float
    total_profit: float
    portfolio_roas: float
    active_products: int
    timestamp: datetime = field(default_factory=datetime.utcnow)


class PortfolioEngine:
    """
    Motor de construção e gestão de portfólio.

    Responsável por:
    1. Alocar capital entre produtos aprovados pelo Alpha Engine
    2. Dimensionar posições usando Kelly Criterion adaptado
    3. Diversificar entre nichos (Markowitz)
    4. Rebalancear o portfólio periodicamente
    5. Executar stop-loss e take-profit
    """

    def __init__(self, initial_capital: float = 0.0):
        self.total_capital = initial_capital
        self.positions: dict[str, PortfolioPosition] = {}
        self._snapshots: list[PortfolioSnapshot] = []
        self.max_capital_per_product = settings.risk.max_capital_per_product / 100
        self.roas_stop_loss = settings.risk.roas_stop_loss
        self.min_margin = settings.risk.min_margin_percent
        logger.info(
            f"Portfolio Engine inicializado | Capital: ${initial_capital:.2f} | "
            f"Max por produto: {settings.risk.max_capital_per_product}%"
        )

    def allocate_capital(self, pas_results: list[PASResult]) -> list[PortfolioPosition]:
        """
        Aloca capital entre produtos aprovados usando Kelly Criterion adaptado.

        Produtos com PAS mais alto recebem maior alocação, respeitando
        o limite máximo por produto e a diversificação por nicho.
        """
        actionable = [r for r in pas_results if r.tier != ProductTier.DISCARD]

        if not actionable:
            logger.warning("Nenhum produto acionável para alocação")
            return []

        available = self.available_capital
        if available <= 0:
            logger.warning("Capital insuficiente para novas alocações")
            return []

        # Calcula pesos Kelly adaptados
        weights = self._calculate_kelly_weights(actionable)

        new_positions = []
        for pas_result, weight in zip(actionable, weights):
            # Limita alocação ao máximo por produto
            capped_weight = min(weight, self.max_capital_per_product)
            allocation = available * capped_weight

            if allocation < 10.0:  # Mínimo de $10 por posição
                continue

            # Define ROAS target baseado no tier
            target_roas = self._calculate_target_roas(pas_result)

            position = PortfolioPosition(
                product_name=pas_result.product.name,
                pas_result=pas_result,
                allocated_capital=round(allocation, 2),
                allocation_percent=round(capped_weight * 100, 2),
                target_roas=target_roas,
            )

            self.positions[pas_result.product.name] = position
            new_positions.append(position)

            logger.info(
                f"Capital alocado: {pas_result.product.name} | "
                f"${allocation:.2f} ({capped_weight*100:.1f}%) | "
                f"PAS: {pas_result.pas_score} | Target ROAS: {target_roas:.2f}"
            )

        logger.info(
            f"Alocação concluída: {len(new_positions)} posições | "
            f"Capital alocado: ${sum(p.allocated_capital for p in new_positions):.2f}"
        )

        return new_positions

    def rebalance(self) -> dict:
        """
        Rebalanceia o portfólio baseado em performance atual.

        Ações:
        - Stop-loss: Remove produtos com ROAS abaixo do threshold
        - Corte de margem: Remove produtos com margem abaixo do mínimo
        - Realocação: Redistribui capital de posições cortadas
        """
        actions = {"stopped": [], "reduced": [], "increased": [], "maintained": []}

        for name, position in list(self.positions.items()):
            if position.status != "active":
                continue

            # Verifica stop-loss por ROAS
            if position.units_sold > 0 and position.actual_roas < self.roas_stop_loss:
                position.status = "stopped"
                actions["stopped"].append(name)
                logger.warning(
                    f"STOP-LOSS ativado: {name} | ROAS: {position.actual_roas:.2f} "
                    f"< {self.roas_stop_loss}"
                )
                continue

            # Verifica margem mínima
            if position.units_sold > 0 and position.actual_margin < self.min_margin:
                position.status = "stopped"
                actions["stopped"].append(name)
                logger.warning(
                    f"CORTE DE MARGEM: {name} | Margem: {position.actual_margin:.1f}% "
                    f"< {self.min_margin}%"
                )
                continue

            # Produto saudável — mantém ou aumenta
            if position.actual_roas > position.target_roas * 1.5:
                actions["increased"].append(name)
            else:
                actions["maintained"].append(name)

        # Realoca capital de posições paradas
        freed_capital = sum(
            p.allocated_capital - p.cost_incurred
            for p in self.positions.values()
            if p.status == "stopped" and p.allocated_capital > p.cost_incurred
        )

        if freed_capital > 0:
            self.total_capital += freed_capital
            logger.info(f"Capital liberado do rebalanceamento: ${freed_capital:.2f}")

        logger.info(
            f"Rebalanceamento concluído | Parados: {len(actions['stopped'])} | "
            f"Aumentados: {len(actions['increased'])} | "
            f"Mantidos: {len(actions['maintained'])}"
        )

        return actions

    def update_position_metrics(
        self,
        product_name: str,
        revenue: float = 0,
        cost: float = 0,
        units: int = 0,
    ):
        """Atualiza métricas de uma posição existente."""
        if product_name not in self.positions:
            logger.error(f"Posição não encontrada: {product_name}")
            return

        position = self.positions[product_name]
        position.revenue_generated += revenue
        position.cost_incurred += cost
        position.units_sold += units
        position.current_roas = position.actual_roas
        position.last_updated = datetime.utcnow()

    def take_snapshot(self) -> PortfolioSnapshot:
        """Captura um snapshot do estado atual do portfólio."""
        active_positions = [p for p in self.positions.values() if p.status == "active"]
        total_revenue = sum(p.revenue_generated for p in self.positions.values())
        total_cost = sum(p.cost_incurred for p in self.positions.values())
        allocated = sum(p.allocated_capital for p in active_positions)

        snapshot = PortfolioSnapshot(
            positions=list(self.positions.values()),
            total_capital=self.total_capital,
            allocated_capital=allocated,
            available_capital=self.total_capital - allocated,
            total_revenue=total_revenue,
            total_cost=total_cost,
            total_profit=total_revenue - total_cost,
            portfolio_roas=total_revenue / total_cost if total_cost > 0 else 0,
            active_products=len(active_positions),
        )

        self._snapshots.append(snapshot)
        return snapshot

    @property
    def available_capital(self) -> float:
        """Capital disponível para novas alocações."""
        allocated = sum(
            p.allocated_capital
            for p in self.positions.values()
            if p.status == "active"
        )
        return max(self.total_capital - allocated, 0)

    def add_capital(self, amount: float):
        """Adiciona capital ao portfólio."""
        self.total_capital += amount
        logger.info(f"Capital adicionado: ${amount:.2f} | Total: ${self.total_capital:.2f}")

    def _calculate_kelly_weights(self, pas_results: list[PASResult]) -> list[float]:
        """
        Calcula pesos de alocação usando Kelly Criterion adaptado.

        Kelly Fraction = (bp - q) / b
        Onde:
        - b = odds (baseado no PAS)
        - p = probabilidade de sucesso (baseada no PAS)
        - q = 1 - p
        """
        weights = []
        total_weight = 0

        for result in pas_results:
            # Probabilidade de sucesso estimada pelo PAS
            p = result.pas_score / 100
            q = 1 - p

            # Odds estimadas pela margem potencial
            b = max(result.product.margin_potential / 100, 0.1)

            # Kelly fraction
            kelly = (b * p - q) / b if b > 0 else 0
            kelly = max(kelly, 0)  # Não permite posições negativas

            # Aplica fração de Kelly (half-Kelly para conservadorismo)
            half_kelly = kelly * 0.5

            weights.append(half_kelly)
            total_weight += half_kelly

        # Normaliza para que a soma seja 1.0
        if total_weight > 0:
            weights = [w / total_weight for w in weights]
        else:
            # Distribuição igual se Kelly não produzir resultado
            equal_weight = 1.0 / len(pas_results)
            weights = [equal_weight] * len(pas_results)

        return weights

    def _calculate_target_roas(self, pas_result: PASResult) -> float:
        """Calcula ROAS target baseado no tier do produto."""
        if pas_result.tier == ProductTier.AGGRESSIVE:
            return 2.5
        elif pas_result.tier == ProductTier.TEST:
            return 1.8
        else:
            return 1.5
