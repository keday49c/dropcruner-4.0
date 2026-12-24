"""
DropCruner 4.0 - Configurações Centrais do Sistema
Carrega variáveis de ambiente e define parâmetros operacionais.
"""

import os
from pathlib import Path
from dotenv import load_dotenv
from pydantic import BaseModel, Field

# Carrega .env do diretório raiz do projeto
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


class ShopifyConfig(BaseModel):
    """Configurações da API Shopify."""
    store_url: str = Field(default_factory=lambda: os.getenv("SHOPIFY_STORE_URL", ""))
    api_key: str = Field(default_factory=lambda: os.getenv("SHOPIFY_API_KEY", ""))
    api_secret: str = Field(default_factory=lambda: os.getenv("SHOPIFY_API_SECRET", ""))
    access_token: str = Field(default_factory=lambda: os.getenv("SHOPIFY_ACCESS_TOKEN", ""))
    api_version: str = Field(default_factory=lambda: os.getenv("SHOPIFY_API_VERSION", "2024-01"))
    webhook_secret: str = Field(default_factory=lambda: os.getenv("SHOPIFY_WEBHOOK_SECRET", ""))


class StripeConfig(BaseModel):
    """Configurações da API Stripe."""
    secret_key: str = Field(default_factory=lambda: os.getenv("STRIPE_SECRET_KEY", ""))
    publishable_key: str = Field(default_factory=lambda: os.getenv("STRIPE_PUBLISHABLE_KEY", ""))
    webhook_secret: str = Field(default_factory=lambda: os.getenv("STRIPE_WEBHOOK_SECRET", ""))


class SerplyConfig(BaseModel):
    """Configurações da Serply API (substituto da SERPAPI)."""
    api_key: str = Field(default_factory=lambda: os.getenv("SERPLY_API_KEY", ""))


# Alias para compatibilidade
SerpAPIConfig = SerplyConfig


class RiskConfig(BaseModel):
    """Parâmetros de gestão de risco."""
    pas_aggressive_threshold: float = Field(
        default_factory=lambda: float(os.getenv("PAS_AGGRESSIVE_THRESHOLD", "75"))
    )
    pas_test_threshold: float = Field(
        default_factory=lambda: float(os.getenv("PAS_TEST_THRESHOLD", "50"))
    )
    roas_stop_loss: float = Field(
        default_factory=lambda: float(os.getenv("ROAS_STOP_LOSS", "1.3"))
    )
    min_margin_percent: float = Field(
        default_factory=lambda: float(os.getenv("MIN_MARGIN_PERCENT", "12"))
    )
    max_capital_per_product: float = Field(
        default_factory=lambda: float(os.getenv("MAX_CAPITAL_PER_PRODUCT", "25"))
    )


class CapitalAllocationConfig(BaseModel):
    """Modelo de alocação de capital (percentuais)."""
    reinvestment: float = Field(
        default_factory=lambda: float(os.getenv("REINVESTMENT_PERCENT", "40"))
    )
    expansion: float = Field(
        default_factory=lambda: float(os.getenv("EXPANSION_PERCENT", "30"))
    )
    reserve: float = Field(
        default_factory=lambda: float(os.getenv("RESERVE_PERCENT", "20"))
    )
    buffer: float = Field(
        default_factory=lambda: float(os.getenv("BUFFER_PERCENT", "10"))
    )

    def validate_total(self) -> bool:
        """Valida que a soma das alocações é 100%."""
        total = self.reinvestment + self.expansion + self.reserve + self.buffer
        return abs(total - 100.0) < 0.01


class SystemConfig(BaseModel):
    """Configurações gerais do sistema."""
    rebalance_interval_hours: int = Field(
        default_factory=lambda: int(os.getenv("REBALANCE_INTERVAL_HOURS", "24"))
    )
    health_check_interval_minutes: int = Field(
        default_factory=lambda: int(os.getenv("HEALTH_CHECK_INTERVAL_MINUTES", "30"))
    )
    log_level: str = Field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO"))
    log_format: str = Field(default_factory=lambda: os.getenv("LOG_FORMAT", "structured"))
    alert_webhook_url: str = Field(default_factory=lambda: os.getenv("ALERT_WEBHOOK_URL", ""))
    db_path: str = Field(default_factory=lambda: os.getenv("DROPCRUNER_DB_PATH", ""))


class Settings(BaseModel):
    """Configuração principal que agrega todas as sub-configurações."""
    shopify: ShopifyConfig = Field(default_factory=ShopifyConfig)
    stripe: StripeConfig = Field(default_factory=StripeConfig)
    serply: SerplyConfig = Field(default_factory=SerplyConfig)
    risk: RiskConfig = Field(default_factory=RiskConfig)
    capital: CapitalAllocationConfig = Field(default_factory=CapitalAllocationConfig)
    system: SystemConfig = Field(default_factory=SystemConfig)

    @property
    def serpapi(self):
        """Alias para compatibilidade — aponta para settings.serply."""
        return self.serply


# Instância global de configurações
settings = Settings()
