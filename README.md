# DropCruner 4.0 — Autonomous E-commerce Quant Hedge Fund

Sistema autônomo de automação de dropshipping que opera como um hedge fund quantitativo aplicado ao e-commerce. Utiliza CrewAI para orquestrar 8 agentes especializados que gerenciam todo o ciclo de vida de uma operação de dropshipping.

## Arquitetura

```
┌─────────────────────────────────────────────────────────────┐
│                    DropCruner 4.0                            │
├─────────────────────────────────────────────────────────────┤
│  Camada 1: Data Intelligence (Alpha Hunter + SERPAPI)       │
│  Camada 2: Risk Quantification (Risk Quant + PAS Model)    │
│  Camada 3: Portfolio Management (Kelly Criterion)           │
│  Camada 4: Multi-Store Execution (Shopify Deploy)          │
│  Camada 5: Revenue Optimization (Pricing + Conversion)     │
│  Camada 6: Treasury & Finance (Stripe + P&L)               │
│  Camada 7: Self-Healing (Black Swan Monitor)               │
└─────────────────────────────────────────────────────────────┘
```

## Agentes

| Agente | Função | Ferramentas |
|--------|--------|-------------|
| Alpha Hunter | Detecta oportunidades de produtos | SERPAPI, Google Trends |
| Risk Quant | Calcula PAS e classifica risco | Modelo PAS, Análise de saturação |
| Portfolio Manager | Aloca capital otimizado | Kelly Criterion, Rebalanceamento |
| Store Deployment | Publica produtos no Shopify | Shopify Admin API |
| Pricing Arbitrage | Otimiza preços dinamicamente | Análise competitiva |
| Conversion Optimizer | Maximiza taxa de conversão | SEO, Copy, CTAs |
| Finance Controller | Gerencia fluxo financeiro | Stripe API, P&L |
| Black Swan Monitor | Detecta anomalias e crises | Health checks, Contingências |

## Modelo PAS (Product Alpha Score)

```
PAS = (Trend Velocity × Search Volume × Margin Potential) ÷ (Saturation Index × Logistics Risk)
```

- **PAS > 75**: AGGRESSIVE — Alocação agressiva de capital
- **PAS 50-75**: TEST — Teste controlado com capital limitado
- **PAS < 50**: DISCARD — Descartar produto

## Alocação de Capital (Modelo 40/30/20/10)

- **40%** Reinvestimento em produtos vencedores
- **30%** Expansão de lojas e nichos
- **20%** Reserva estratégica
- **10%** Buffer operacional

## Instalação

```bash
# Clone o repositório
git clone https://github.com/keday49c/dropcruner-4.0.git
cd dropcruner-4.0

# Instale dependências
pip install -r requirements.txt

# Configure variáveis de ambiente
cp .env.example .env
# Edite .env com suas credenciais

# Execute
python main.py
```

## Uso

```bash
# Ciclo completo
python main.py

# Tarefa específica
python main.py --task health_check
python main.py --task daily_rebalance
python main.py --task daily_financial_report
python main.py --task price_optimization

# Fase específica
python main.py --phase alpha_hunt

# Modo agendado (loop contínuo)
python main.py --schedule --interval 6

# Testar conexões
python main.py --test

# Validar ambiente
python main.py --validate
```

## Webhook Server

```bash
# Iniciar servidor de webhooks
python webhook_server.py

# Ou via uvicorn
uvicorn webhook_server:app --host 0.0.0.0 --port 8000
```

## Estrutura do Projeto

```
dropcruner-4.0/
├── main.py                 # Ponto de entrada principal
├── webhook_server.py       # Servidor de webhooks
├── config/
│   ├── settings.py         # Configurações centrais
│   ├── constants.py        # Constantes do sistema
│   └── logging_config.py   # Configuração de logs
├── core/
│   ├── alpha_engine.py     # Motor de detecção de oportunidades
│   ├── portfolio_engine.py # Motor de portfólio
│   ├── risk_engine.py      # Motor de risco
│   └── treasury_engine.py  # Motor de tesouraria
├── agents/
│   ├── alpha_hunter_agent.py
│   ├── risk_quant_agent.py
│   ├── portfolio_manager_agent.py
│   ├── store_deployment_agent.py
│   ├── pricing_arbitrage_agent.py
│   ├── conversion_optimization_agent.py
│   ├── finance_controller_agent.py
│   └── black_swan_monitor_agent.py
├── infrastructure/
│   ├── shopify_api.py      # Cliente Shopify
│   ├── stripe_api.py       # Cliente Stripe
│   ├── serpapi_client.py   # Cliente SERPAPI
│   └── browserbase_client.py
├── crew/
│   ├── crew_config.py      # Configuração da Crew
│   └── tasks.py            # Tarefas adicionais
├── tests/
├── data/
├── logs/
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
└── .env.example
```

## Licença

Proprietário — DropCruner 4.0 © 2024-2026
