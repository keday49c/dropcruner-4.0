"""
DropCruner 4.0 - Alpha Engine
Motor de detecção de oportunidades e cálculo do Product Alpha Score (PAS).

O Alpha Engine é responsável por:
1. Receber dados brutos de tendência (Serply API)
2. Calcular o PAS para cada produto candidato
3. Classificar produtos em tiers (aggressive, test, discard)
4. Gerar sinais de entrada para o Portfolio Engine
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
from enum import Enum

from config.constants import (
    PAS_TIER_AGGRESSIVE,
    PAS_TIER_TEST,
    PAS_TIER_DISCARD,
)
from config.settings import settings
from config.logging_config import get_agent_logger

logger = get_agent_logger("alpha_engine")


class ProductTier(str, Enum):
    """Classificação de tier baseada no PAS."""
    AGGRESSIVE = PAS_TIER_AGGRESSIVE
    TEST = PAS_TIER_TEST
    DISCARD = PAS_TIER_DISCARD


@dataclass
class TrendData:
    """Dados brutos de tendência coletados via Serply API."""
    keyword: str
    search_volume: float
    trend_velocity: float
    competition_level: float
    cpc_estimate: float
    related_keywords: list[str] = field(default_factory=list)
    source: str = "serply"
    collected_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class ProductCandidate:
    """Produto candidato com métricas calculadas."""
    name: str
    keyword: str
    niche: str
    trend_data: TrendData
    estimated_cost: float
    estimated_sell_price: float
    supplier_url: Optional[str] = None
    image_urls: list[str] = field(default_factory=list)
    description: str = ""

    @property
    def margin_potential(self) -> float:
        """Calcula o potencial de margem bruta."""
        if self.estimated_sell_price <= 0:
            return 0.0
        return ((self.estimated_sell_price - self.estimated_cost) / self.estimated_sell_price) * 100


@dataclass
class SaturationMetrics:
    """Métricas de saturação de mercado para um produto."""
    competitor_count: int
    avg_competitor_price: float
    market_saturation_index: float
    ad_density: float

    @property
    def saturation_score(self) -> float:
        """Score composto de saturação (0-100). Maior = mais saturado."""
        # Todos os componentes normalizados para somar no máximo 100.
        # (Bug corrigido: market_saturation_index era multiplicado por 30
        # sem normalizar, gerando scores de até ~3070 e esmagando o PAS.)
        normalized_competitors = min(self.competitor_count / 100, 1.0) * 40
        normalized_ad_density = min(max(self.ad_density, 0.0), 100.0) / 100 * 30
        saturation_component = (
            min(max(self.market_saturation_index, 0.0), 100.0) / 100 * 30
        )
        return normalized_competitors + normalized_ad_density + saturation_component


@dataclass
class LogisticsMetrics:
    """Métricas de risco logístico."""
    shipping_time_days: int
    shipping_cost: float
    supplier_reliability_score: float  # 0-100
    return_rate_estimate: float  # percentual

    @property
    def logistics_risk_score(self) -> float:
        """Score de risco logístico (0-100). Maior = mais arriscado."""
        time_risk = min(self.shipping_time_days / 30, 1.0) * 30
        cost_risk = min(self.shipping_cost / 50, 1.0) * 25
        reliability_risk = (100 - self.supplier_reliability_score) / 100 * 25
        return_risk = min(self.return_rate_estimate / 20, 1.0) * 20
        return time_risk + cost_risk + reliability_risk + return_risk


@dataclass
class PASResult:
    """Resultado do cálculo do Product Alpha Score."""
    product: ProductCandidate
    pas_score: float
    tier: ProductTier
    trend_velocity_component: float
    search_volume_component: float
    margin_component: float
    saturation_component: float
    logistics_risk_component: float
    calculated_at: datetime = field(default_factory=datetime.utcnow)
    notes: str = ""


class AlphaEngine:
    """
    Motor principal de detecção de oportunidades.
    Calcula o Product Alpha Score (PAS) e classifica produtos.

    PAS = 25% Trend Velocity + 20% Search Volume + 25% Margin Potential
          + 15% (100 - Saturation) + 15% (100 - Logistics Risk)
    """

    def __init__(self):
        self.aggressive_threshold = settings.risk.pas_aggressive_threshold
        self.test_threshold = settings.risk.pas_test_threshold
        self._history: list[PASResult] = []
        logger.info("Alpha Engine inicializado com sucesso")

    def calculate_pas(
        self,
        product: ProductCandidate,
        saturation: SaturationMetrics,
        logistics: LogisticsMetrics,
    ) -> PASResult:
        """
        Calcula o Product Alpha Score (PAS) para um produto candidato.

        A fórmula normaliza cada componente para uma escala 0-100 e aplica
        a divisão entre fatores positivos e fatores de risco.
        """
        # Componentes positivos (numerador)
        trend_velocity = self._normalize_trend_velocity(product.trend_data.trend_velocity)
        search_volume = self._normalize_search_volume(product.trend_data.search_volume)
        margin = self._normalize_margin(product.margin_potential)


        # Componentes de risco (0-100, maior = pior)
        saturation_score = min(max(saturation.saturation_score, 0.0), 100.0)
        logistics_risk = min(max(logistics.logistics_risk_score, 0.0), 100.0)

        # PAS ponderado e explicável (0-100). A fórmula antiga dividia
        # produtos de três componentes 0-100 por dois componentes 0-100 e
        # depois comprimia com sigmoide: produto bom caía em "discard" e
        # só um produto perfeito irreal chegava a "aggressive".
        pas_score = (
            0.25 * trend_velocity
            + 0.20 * search_volume
            + 0.25 * margin
            + 0.15 * (100.0 - saturation_score)
            + 0.15 * (100.0 - logistics_risk)
        )
        pas_score = min(max(pas_score, 0.0), 100.0)

        # Classificação em tier
        tier = self._classify_tier(pas_score)

        result = PASResult(
            product=product,
            pas_score=round(pas_score, 2),
            tier=tier,
            trend_velocity_component=round(trend_velocity, 2),
            search_volume_component=round(search_volume, 2),
            margin_component=round(margin, 2),
            saturation_component=round(saturation_score, 2),
            logistics_risk_component=round(logistics_risk, 2),
        )

        self._history.append(result)

        logger.info(
            f"PAS calculado: {product.name} = {pas_score:.2f} ({tier.value})",
            product=product.name,
            pas=pas_score,
            tier=tier.value,
        )

        return result

    def batch_calculate(
        self,
        products: list[tuple[ProductCandidate, SaturationMetrics, LogisticsMetrics]],
    ) -> list[PASResult]:
        """Calcula PAS em lote para múltiplos produtos."""
        results = []
        for product, saturation, logistics in products:
            try:
                result = self.calculate_pas(product, saturation, logistics)
                results.append(result)
            except Exception as e:
                logger.error(f"Erro ao calcular PAS para {product.name}: {e}")
                continue

        # Ordena por PAS decrescente
        results.sort(key=lambda r: r.pas_score, reverse=True)

        logger.info(
            f"Batch PAS concluído: {len(results)} produtos processados, "
            f"{sum(1 for r in results if r.tier == ProductTier.AGGRESSIVE)} agressivos, "
            f"{sum(1 for r in results if r.tier == ProductTier.TEST)} em teste"
        )

        return results

    def filter_actionable(self, results: list[PASResult]) -> list[PASResult]:
        """Filtra apenas produtos com PAS acima do threshold de teste."""
        actionable = [r for r in results if r.tier != ProductTier.DISCARD]
        logger.info(f"Produtos acionáveis: {len(actionable)} de {len(results)}")
        return actionable

    def get_top_opportunities(self, results: list[PASResult], top_n: int = 10) -> list[PASResult]:
        """Retorna os top N produtos por PAS score."""
        sorted_results = sorted(results, key=lambda r: r.pas_score, reverse=True)
        return sorted_results[:top_n]

    def _normalize_trend_velocity(self, velocity: float) -> float:
        """Normaliza velocidade de tendência para escala 0-100."""
        return min(max(velocity, 0), 100)

    def _normalize_search_volume(self, volume: float) -> float:
        """Normaliza volume de busca para escala 0-100."""
        if volume <= 0:
            return 0
        # Log scale para lidar com volumes muito grandes
        import math
        normalized = math.log10(volume + 1) / math.log10(1_000_001) * 100
        return min(normalized, 100)

    def _normalize_margin(self, margin: float) -> float:
        """Normaliza margem potencial para escala 0-100."""
        return min(max(margin, 0), 100)

    def _scale_pas(self, raw_pas: float) -> float:
        """Escala o PAS bruto para uma faixa utilizável (0-100)."""
        import math
        if raw_pas <= 0:
            return 0
        # Sigmoid-like scaling para distribuir melhor os scores
        scaled = 100 * (1 - math.exp(-raw_pas / 50))
        return scaled

    def _classify_tier(self, pas_score: float) -> ProductTier:
        """Classifica o produto em um tier baseado no PAS score."""
        if pas_score >= self.aggressive_threshold:
            return ProductTier.AGGRESSIVE
        elif pas_score >= self.test_threshold:
            return ProductTier.TEST
        else:
            return ProductTier.DISCARD

    @property
    def history(self) -> list[PASResult]:
        """Retorna o histórico de cálculos PAS."""
        return self._history.copy()

    def clear_history(self):
        """Limpa o histórico de cálculos."""
        self._history.clear()
        logger.info("Histórico do Alpha Engine limpo")
