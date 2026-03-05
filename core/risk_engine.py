"""
DropCruner 4.0 - Risk Engine
Motor de gestão de risco e monitoramento de drawdown.

Responsável por:
1. Avaliar risco de cada produto e do portfólio como um todo
2. Monitorar drawdown e acionar stop-loss
3. Detectar anomalias (Black Swan events)
4. Calcular Value at Risk (VaR) do portfólio
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
from enum import Enum
import math

from config.settings import settings
from config.logging_config import get_agent_logger

logger = get_agent_logger("risk_engine")


class RiskLevel(str, Enum):
    """Níveis de risco do sistema."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"
    BLACK_SWAN = "black_swan"


class AlertType(str, Enum):
    """Tipos de alerta de risco."""
    STOP_LOSS = "stop_loss"
    MARGIN_BREACH = "margin_breach"
    DRAWDOWN = "drawdown"
    ANOMALY = "anomaly"
    CONCENTRATION = "concentration"
    VELOCITY_DROP = "velocity_drop"


@dataclass
class RiskAlert:
    """Alerta de risco gerado pelo sistema."""
    alert_type: AlertType
    risk_level: RiskLevel
    product_name: Optional[str]
    message: str
    metric_value: float
    threshold_value: float
    recommended_action: str
    timestamp: datetime = field(default_factory=datetime.utcnow)
    resolved: bool = False


@dataclass
class ProductRiskProfile:
    """Perfil de risco de um produto individual."""
    product_name: str
    current_roas: float
    current_margin: float
    trend_velocity_change: float  # variação percentual
    conversion_rate: float
    refund_rate: float
    days_active: int
    revenue_volatility: float  # desvio padrão da receita diária
    risk_level: RiskLevel = RiskLevel.LOW
    risk_score: float = 0.0
    alerts: list[RiskAlert] = field(default_factory=list)


@dataclass
class PortfolioRiskProfile:
    """Perfil de risco do portfólio completo."""
    total_positions: int
    active_positions: int
    portfolio_roas: float
    portfolio_margin: float
    max_drawdown: float
    current_drawdown: float
    concentration_risk: float  # Herfindahl Index
    var_95: float  # Value at Risk 95%
    risk_level: RiskLevel = RiskLevel.LOW
    alerts: list[RiskAlert] = field(default_factory=list)
    timestamp: datetime = field(default_factory=datetime.utcnow)


class RiskEngine:
    """
    Motor de gestão de risco do DropCruner 4.0.

    Implementa múltiplas camadas de proteção:
    - Stop-loss por ROAS
    - Corte por margem mínima
    - Monitoramento de drawdown
    - Detecção de anomalias
    - Controle de concentração
    """

    def __init__(self):
        self.roas_stop_loss = settings.risk.roas_stop_loss
        self.min_margin = settings.risk.min_margin_percent
        self.max_drawdown_threshold = 25.0  # 25% drawdown máximo
        self.concentration_threshold = 0.35  # Herfindahl Index máximo
        self._alerts: list[RiskAlert] = []
        self._peak_portfolio_value = 0.0
        logger.info("Risk Engine inicializado")

    def assess_product_risk(
        self,
        product_name: str,
        roas: float,
        margin: float,
        trend_velocity_change: float,
        conversion_rate: float,
        refund_rate: float,
        days_active: int,
        revenue_history: list[float],
    ) -> ProductRiskProfile:
        """Avalia o risco de um produto individual."""
        alerts = []
        risk_score = 0.0

        # 1. Verificação de ROAS
        if roas < self.roas_stop_loss and days_active >= 3:
            alert = RiskAlert(
                alert_type=AlertType.STOP_LOSS,
                risk_level=RiskLevel.HIGH,
                product_name=product_name,
                message=f"ROAS ({roas:.2f}) abaixo do stop-loss ({self.roas_stop_loss})",
                metric_value=roas,
                threshold_value=self.roas_stop_loss,
                recommended_action="PARAR produto imediatamente e realocar capital",
            )
            alerts.append(alert)
            risk_score += 40

        # 2. Verificação de margem
        if margin < self.min_margin and days_active >= 3:
            alert = RiskAlert(
                alert_type=AlertType.MARGIN_BREACH,
                risk_level=RiskLevel.HIGH,
                product_name=product_name,
                message=f"Margem ({margin:.1f}%) abaixo do mínimo ({self.min_margin}%)",
                metric_value=margin,
                threshold_value=self.min_margin,
                recommended_action="Ajustar preço ou cortar produto",
            )
            alerts.append(alert)
            risk_score += 30

        # 3. Queda de velocidade de tendência
        if trend_velocity_change < -30:
            alert = RiskAlert(
                alert_type=AlertType.VELOCITY_DROP,
                risk_level=RiskLevel.MEDIUM,
                product_name=product_name,
                message=f"Queda de tendência: {trend_velocity_change:.1f}%",
                metric_value=trend_velocity_change,
                threshold_value=-30,
                recommended_action="Monitorar de perto, preparar saída",
            )
            alerts.append(alert)
            risk_score += 15

        # 4. Taxa de reembolso alta
        if refund_rate > 5.0:
            risk_score += 15

        # 5. Volatilidade de receita
        volatility = self._calculate_volatility(revenue_history)
        if volatility > 50:
            risk_score += 10

        # Classificação de risco
        risk_level = self._classify_risk(risk_score)

        profile = ProductRiskProfile(
            product_name=product_name,
            current_roas=roas,
            current_margin=margin,
            trend_velocity_change=trend_velocity_change,
            conversion_rate=conversion_rate,
            refund_rate=refund_rate,
            days_active=days_active,
            revenue_volatility=volatility,
            risk_level=risk_level,
            risk_score=risk_score,
            alerts=alerts,
        )

        # Registra alertas globalmente
        self._alerts.extend(alerts)

        if alerts:
            logger.warning(
                f"Risco detectado em {product_name}: {risk_level.value} "
                f"(score: {risk_score:.0f}) | {len(alerts)} alertas"
            )

        return profile

    def assess_portfolio_risk(
        self,
        positions: list[dict],
        total_portfolio_value: float,
    ) -> PortfolioRiskProfile:
        """
        Avalia o risco do portfólio como um todo.

        Analisa concentração, drawdown e correlações entre posições.
        """
        alerts = []

        # Atualiza peak value
        if total_portfolio_value > self._peak_portfolio_value:
            self._peak_portfolio_value = total_portfolio_value

        # Calcula drawdown
        current_drawdown = 0.0
        if self._peak_portfolio_value > 0:
            current_drawdown = (
                (self._peak_portfolio_value - total_portfolio_value)
                / self._peak_portfolio_value
                * 100
            )

        # Verifica drawdown
        if current_drawdown > self.max_drawdown_threshold:
            alert = RiskAlert(
                alert_type=AlertType.DRAWDOWN,
                risk_level=RiskLevel.CRITICAL,
                product_name=None,
                message=f"Drawdown do portfólio ({current_drawdown:.1f}%) "
                        f"excede threshold ({self.max_drawdown_threshold}%)",
                metric_value=current_drawdown,
                threshold_value=self.max_drawdown_threshold,
                recommended_action="REDUZIR exposição imediatamente. "
                                   "Cortar posições com pior performance.",
            )
            alerts.append(alert)

        # Calcula concentração (Herfindahl Index)
        concentration = self._calculate_herfindahl(positions, total_portfolio_value)
        if concentration > self.concentration_threshold:
            alert = RiskAlert(
                alert_type=AlertType.CONCENTRATION,
                risk_level=RiskLevel.MEDIUM,
                product_name=None,
                message=f"Concentração alta (HHI: {concentration:.3f})",
                metric_value=concentration,
                threshold_value=self.concentration_threshold,
                recommended_action="Diversificar portfólio entre mais produtos/nichos",
            )
            alerts.append(alert)

        # Calcula métricas agregadas
        total_revenue = sum(p.get("revenue", 0) for p in positions)
        total_cost = sum(p.get("cost", 0) for p in positions)
        portfolio_roas = total_revenue / total_cost if total_cost > 0 else 0
        portfolio_margin = (
            (total_revenue - total_cost) / total_revenue * 100
            if total_revenue > 0
            else 0
        )

        # VaR simplificado (95%)
        var_95 = self._calculate_var(positions, total_portfolio_value)

        # Risk level do portfólio
        risk_level = RiskLevel.LOW
        if current_drawdown > 15 or concentration > 0.5:
            risk_level = RiskLevel.HIGH
        elif current_drawdown > 10 or concentration > self.concentration_threshold:
            risk_level = RiskLevel.MEDIUM
        if current_drawdown > self.max_drawdown_threshold:
            risk_level = RiskLevel.CRITICAL

        self._alerts.extend(alerts)

        profile = PortfolioRiskProfile(
            total_positions=len(positions),
            active_positions=sum(1 for p in positions if p.get("status") == "active"),
            portfolio_roas=portfolio_roas,
            portfolio_margin=portfolio_margin,
            max_drawdown=self.max_drawdown_threshold,
            current_drawdown=current_drawdown,
            concentration_risk=concentration,
            var_95=var_95,
            risk_level=risk_level,
            alerts=alerts,
        )

        logger.info(
            f"Risco do portfólio: {risk_level.value} | "
            f"Drawdown: {current_drawdown:.1f}% | HHI: {concentration:.3f} | "
            f"ROAS: {portfolio_roas:.2f}"
        )

        return profile

    def check_stop_loss(self, product_name: str, current_roas: float) -> bool:
        """Verifica se o stop-loss deve ser acionado para um produto."""
        should_stop = current_roas < self.roas_stop_loss
        if should_stop:
            logger.warning(f"STOP-LOSS: {product_name} | ROAS: {current_roas:.2f}")
        return should_stop

    def check_margin_breach(self, product_name: str, current_margin: float) -> bool:
        """Verifica se a margem está abaixo do mínimo."""
        is_breach = current_margin < self.min_margin
        if is_breach:
            logger.warning(f"MARGEM BREACH: {product_name} | Margem: {current_margin:.1f}%")
        return is_breach

    def detect_anomaly(self, metric_name: str, current_value: float, historical_values: list[float]) -> bool:
        """Detecta anomalias usando Z-score."""
        if len(historical_values) < 5:
            return False

        mean = sum(historical_values) / len(historical_values)
        variance = sum((x - mean) ** 2 for x in historical_values) / len(historical_values)
        std_dev = math.sqrt(variance) if variance > 0 else 0

        if std_dev == 0:
            return False

        z_score = abs(current_value - mean) / std_dev
        is_anomaly = z_score > 3.0  # 3 sigma

        if is_anomaly:
            logger.warning(
                f"ANOMALIA detectada: {metric_name} | "
                f"Valor: {current_value:.2f} | Z-score: {z_score:.2f}"
            )

        return is_anomaly

    def get_unresolved_alerts(self) -> list[RiskAlert]:
        """Retorna alertas não resolvidos."""
        return [a for a in self._alerts if not a.resolved]

    def resolve_alert(self, alert: RiskAlert):
        """Marca um alerta como resolvido."""
        alert.resolved = True

    def _calculate_volatility(self, values: list[float]) -> float:
        """Calcula volatilidade (desvio padrão percentual)."""
        if len(values) < 2:
            return 0.0
        mean = sum(values) / len(values)
        if mean == 0:
            return 0.0
        variance = sum((x - mean) ** 2 for x in values) / len(values)
        std_dev = math.sqrt(variance)
        return (std_dev / mean) * 100

    def _calculate_herfindahl(self, positions: list[dict], total_value: float) -> float:
        """Calcula o Herfindahl-Hirschman Index para concentração."""
        if total_value <= 0 or not positions:
            return 0.0
        shares = [p.get("allocated_capital", 0) / total_value for p in positions]
        return sum(s ** 2 for s in shares)

    def _calculate_var(self, positions: list[dict], total_value: float, confidence: float = 0.95) -> float:
        """Calcula Value at Risk simplificado."""
        if not positions or total_value <= 0:
            return 0.0
        # VaR paramétrico simplificado
        # Assume distribuição normal com volatilidade estimada
        avg_volatility = 15.0  # Estimativa conservadora de 15%
        z_score = 1.645  # 95% confidence
        var = total_value * (avg_volatility / 100) * z_score
        return round(var, 2)

    def _classify_risk(self, risk_score: float) -> RiskLevel:
        """Classifica o nível de risco baseado no score."""
        if risk_score >= 80:
            return RiskLevel.CRITICAL
        elif risk_score >= 50:
            return RiskLevel.HIGH
        elif risk_score >= 25:
            return RiskLevel.MEDIUM
        else:
            return RiskLevel.LOW
