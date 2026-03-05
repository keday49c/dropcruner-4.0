"""
DropCruner 4.0 - Constantes do Sistema
Valores imutáveis usados em todo o ecossistema.
"""

# =============================================
# Product Alpha Score (PAS) - Pesos
# =============================================
PAS_WEIGHT_TREND_VELOCITY = 1.0
PAS_WEIGHT_SEARCH_VOLUME = 1.0
PAS_WEIGHT_MARGIN_POTENTIAL = 1.0
PAS_WEIGHT_SATURATION_INDEX = 1.0
PAS_WEIGHT_LOGISTICS_RISK = 1.0

# =============================================
# Classificação PAS
# =============================================
PAS_TIER_AGGRESSIVE = "aggressive"
PAS_TIER_TEST = "test"
PAS_TIER_DISCARD = "discard"

# =============================================
# Status de Produto
# =============================================
PRODUCT_STATUS_ACTIVE = "active"
PRODUCT_STATUS_PAUSED = "paused"
PRODUCT_STATUS_STOPPED = "stopped"
PRODUCT_STATUS_PENDING = "pending"

# =============================================
# Categorias de Alocação de Capital
# =============================================
CAPITAL_REINVESTMENT = "reinvestment"
CAPITAL_EXPANSION = "expansion"
CAPITAL_RESERVE = "reserve"
CAPITAL_BUFFER = "buffer"

# =============================================
# Stripe - Status de Transação
# =============================================
STRIPE_STATUS_SUCCEEDED = "succeeded"
STRIPE_STATUS_PENDING = "pending"
STRIPE_STATUS_FAILED = "failed"
STRIPE_STATUS_REFUNDED = "refunded"

# =============================================
# Shopify - Status de Pedido
# =============================================
SHOPIFY_ORDER_FULFILLED = "fulfilled"
SHOPIFY_ORDER_UNFULFILLED = "unfulfilled"
SHOPIFY_ORDER_PARTIAL = "partially_fulfilled"
SHOPIFY_ORDER_CANCELLED = "cancelled"

# =============================================
# Agentes CrewAI - Nomes
# =============================================
AGENT_ALPHA_HUNTER = "alpha_hunter"
AGENT_RISK_QUANT = "risk_quant"
AGENT_PORTFOLIO_MANAGER = "portfolio_manager"
AGENT_STORE_DEPLOYMENT = "store_deployment"
AGENT_PRICING_ARBITRAGE = "pricing_arbitrage"
AGENT_CONVERSION_OPTIMIZATION = "conversion_optimization"
AGENT_FINANCE_CONTROLLER = "finance_controller"
AGENT_BLACK_SWAN_MONITOR = "black_swan_monitor"

# =============================================
# Serply API - Parâmetros de Busca
# =============================================
SERPLY_DEFAULT_COUNTRY = "br"
SERPLY_DEFAULT_LANGUAGE = "pt"
SERPLY_MAX_RESULTS = 100

# Aliases para compatibilidade com código legado
SERPAPI_ENGINE_GOOGLE = "google"
SERPAPI_ENGINE_GOOGLE_TRENDS = "google_trends"
SERPAPI_ENGINE_GOOGLE_SHOPPING = "google_shopping"
SERPAPI_DEFAULT_COUNTRY = SERPLY_DEFAULT_COUNTRY
SERPAPI_DEFAULT_LANGUAGE = SERPLY_DEFAULT_LANGUAGE
SERPAPI_MAX_RESULTS = SERPLY_MAX_RESULTS

# =============================================
# Limites Operacionais
# =============================================
MAX_PRODUCTS_PER_STORE = 500
MAX_STORES_PER_CLUSTER = 10
MAX_CONCURRENT_OPERATIONS = 5
API_RATE_LIMIT_DELAY_SECONDS = 0.5
MAX_RETRY_ATTEMPTS = 3
RETRY_BACKOFF_FACTOR = 2

# =============================================
# Intervalos de Monitoramento (segundos)
# =============================================
MONITOR_INTERVAL_FAST = 300       # 5 minutos
MONITOR_INTERVAL_NORMAL = 1800    # 30 minutos
MONITOR_INTERVAL_SLOW = 3600      # 1 hora
REBALANCE_INTERVAL = 86400        # 24 horas
