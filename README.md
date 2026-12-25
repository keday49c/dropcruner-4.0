# DropCruner 4.0 — Autonomous E-commerce Quant Hedge Fund

Sistema autônomo de automação de dropshipping que opera como um hedge fund quantitativo aplicado ao e-commerce. Utiliza CrewAI para orquestrar 8 agentes especializados que gerenciam todo o ciclo de vida de uma operação de dropshipping.

## Arquitetura

```
┌─────────────────────────────────────────────────────────────┐
│                    DropCruner 4.0                            │
├─────────────────────────────────────────────────────────────┤
│  Camada 1: Data Intelligence (Alpha Hunter + Serply API)   │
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
| Alpha Hunter | Detecta oportunidades de produtos | Serply API (Search, Shopping, News) |
| Risk Quant | Calcula PAS e classifica risco | Modelo PAS, Análise de saturação |
| Portfolio Manager | Aloca capital otimizado | Kelly Criterion, Rebalanceamento |
| Store Deployment | Publica produtos no Shopify | Shopify Admin API |
| Pricing Arbitrage | Otimiza preços dinamicamente | Análise competitiva |
| Conversion Optimizer | Maximiza taxa de conversão | SEO, Copy, CTAs |
| Finance Controller | Gerencia fluxo financeiro | Stripe API, P&L |
| Black Swan Monitor | Detecta anomalias e crises | Health checks, Contingências |

## Modelo PAS (Product Alpha Score)

```
PAS = 25% Trend Velocity + 20% Search Volume + 25% Margin Potential
      + 15% (100 - Saturation) + 15% (100 - Logistics Risk)
```

- **PAS > 75**: AGGRESSIVE — Alocação agressiva de capital
- **PAS 50-75**: TEST — Teste controlado com capital limitado
- **PAS < 50**: DISCARD — Descartar produto

## Alocação de Capital (Modelo 40/30/20/10)

- **40%** Reinvestimento em produtos vencedores
- **30%** Expansão de lojas e nichos
- **20%** Reserva estratégica
- **10%** Buffer operacional

## APIs Integradas

- **Serply API** (https://api.serply.io/v1) — Busca Google, Shopping, News
  - Auth: Header `X-Api-Key`
  - Endpoints: `/search/{query}`, `/product/search/{query}`, `/news/{query}`
- **Shopify Admin API** — Gestão de lojas e produtos
- **Stripe API** — Pagamentos e finanças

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

## Makefile

```bash
make install    # Instalar dependências
make test       # Testar conexões
make validate   # Validar ambiente
make run        # Executar ciclo completo
make schedule   # Modo agendado
make webhook    # Iniciar servidor de webhooks
make clean      # Limpar cache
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
├── Makefile                # Comandos utilitários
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
│   ├── serply_client.py    # Cliente Serply API (novo)
│   └── browserbase_client.py
├── crew/
│   ├── crew_config.py      # Configuração da Crew
│   └── tasks.py            # Tarefas adicionais
├── tests/
├── requirements.txt
├── Dockerfile
├── docker-compose.yml
└── .env.example
```

## Variáveis de Ambiente

| Variável | Descrição |
|----------|-----------|
| SHOPIFY_STORE_URL | URL da loja Shopify |
| SHOPIFY_ACCESS_TOKEN | Token de acesso Shopify |
| STRIPE_SECRET_KEY | Chave secreta Stripe |
| SERPLY_API_KEY | Chave da Serply API |
| OPENAI_API_KEY | Chave OpenAI (para CrewAI) |

## Licença

Proprietário — DropCruner 4.0 © 2024-2026

## Produto comercial (Fase 1 — beta)

App web multi-tenant em `app/` (conta/login, planos com quota backend,
dashboard PAS/P&L, conexão Shopify com token criptografado, checkout
Mercado Pago PT / Stripe EN com ativação só após pagamento confirmado,
pedido ao fornecedor CJ e admin). Preços aprovados: Free R$ 0 ·
Starter R$ 39,90 · Pro R$ 79,90 · Studio R$ 149,90 (EN US$ 0/9,90/19,90/39,90).
Plano completo em `PLANO-COMERCIAL-DROPCRUNER.md`.

```bash
pip install -r requirements.txt
python run_app.py          # http://localhost:8790
python tests/test_app.py   # fluxo comercial ponta a ponta
python tests/test_bugfixes.py
```

Produção exige `DROPCRUNER_SECRET`, `DROPCRUNER_ENCRYPTION_KEY` (Fernet;
sem ela, token Shopify é recusado — fail-closed),
`DROPCRUNER_BILLING_WEBHOOK_SECRET` e os links `CHECKOUT_*` (só https).
Cookie Secure é ligado por padrão (`DROPCRUNER_SECURE_COOKIE=0` só em
dev local http). Cadastro nunca concede admin: a conta admin existente
permanece no banco e promover outra é ato manual. Atrás do Caddy, o IP
real é o último item do `X-Forwarded-For`
(`DROPCRUNER_TRUSTED_PROXY_HOPS=1`; sem proxy, `0`).

Conta: telas premium com selo GPT-6.3, e-mail preservado após erro e
erros específicos e humanos — login com e-mail sem conta diz "Não achamos
conta com esse e-mail" e oferece criar conta com o e-mail preenchido;
senha errada diz "Essa conta existe, mas a senha não confere" e oferece
"Esqueci minha senha"; cadastro com e-mail existente leva pro login
preenchido. Senha de 8 a 128 caracteres validada no servidor, logout só por
POST (anti-CSRF, com checagem de Origin/Sec-Fetch-Site em POST
logado), rate limit em login/cadastro/recuperação, recuperação em `/forgot` + `/reset` (token de 1 hora guardado
como hash, uso único, troca derruba sessões antigas). O e-mail de
redefinição só sai com SMTP configurado por ambiente
(`DROPCRUNER_SMTP_HOST/PORT/USER/PASSWORD/FROM` + `DROPCRUNER_BASE_URL`);
sem SMTP a tela avisa honestamente que o envio ainda não está ligado e
direciona pro suporte — nunca promete e-mail que não sai. Para ligar com
o Azure Email do domínio `lamayoai.com` (já verificado): criar credencial
SMTP própria do DropCruner no recurso de e-mail (nunca copiar segredo de
outro produto), gravar as variáveis acima só no
`F:\DropCruner\dropcruner.env` da VM por rota segura, reiniciar a tarefa
`DropCrunerDavid` e provar com um pedido real de redefinição.
Testes: `python tests/test_auth.py`.

Pendência preparada, sem credencial inventada: login com Google exige um
OAuth Client ID/Secret próprio do DropCruner criado pelo dono no Google
Cloud (`GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET`, redirect
`https://dropcruner.lamayoai.com/auth/google/callback`). Até lá, o botão
não é exibido — nada de recurso anunciado sem funcionar.

Billing: plano pago só ativa com pagamento confirmado no
`POST /billing/webhook` — nunca por clique ou retorno do checkout
(`/billing/return` só informa "pagamento em confirmação"). Stripe valida
`Stripe-Signature` se `STRIPE_WEBHOOK_SECRET` existir; Mercado Pago
confirma o estado na API se `DROPCRUNER_MP_ACCESS_TOKEN` existir, ou
valida `x-signature` com `DROPCRUNER_MP_WEBHOOK_SECRET`; sem isso, exige
o header `X-DropCruner-Billing-Secret`. Eventos são idempotentes
(`billing_ledger`, UNIQUE provider+event_id), cancelamento confirmado
volta para Free e tudo fica no ledger. Dashboard em linguagem simples
(nota do produto, lucro e prejuízo, verificações automáticas) PT/EN pelo
idioma do usuário. Testes: `python tests/test_billing.py`.

Checkout ligado à conta: com credencial própria no ambiente
(`DROPCRUNER_MP_ACCESS_TOKEN` no PT; `DROPCRUNER_STRIPE_SECRET_KEY` ou
`STRIPE_SECRET_KEY` no EN), `/billing/checkout` cria a assinatura por
usuário via API — MP com `external_reference=dc:<user_id>:<plan>` e
`payer_email` do cadastro; Stripe Checkout Session `mode=subscription`
com `client_reference_id`, metadata `user_id`/`plan` (também em
`subscription_data`), `customer_email`, sucesso em `/billing/return` e
cancelamento em `/pricing`. O webhook prioriza essa referência e ativa
a conta certa mesmo se o e-mail de quem pagou for diferente do cadastro;
e-mail vira fallback e referência de conta inexistente não ativa outra
conta. Sem credencial, o checkout mantém os links estáticos
`CHECKOUT_*`. Erro do provedor mostra mensagem simples, sem detalhe nem
segredo. Testes com APIs mockadas: `python tests/test_checkout.py`.

Fornecedor CJ Dropshipping: o pedido nasce como rascunho, o lojista
completa a entrega e confirma com 1 clique; só então o sistema envia de
verdade à API CJ 2.0 (`app/cj.py`: `getAccessToken` com `apiKey`,
header `CJ-Access-Token`, `POST /shopping/order/createOrder` com
`orderNumber` único `dc-<user>-<pedido>`, consulta em
`GET /shopping/order/getOrderDetail` para situação/rastreio; valores em
US$). Criar o pedido na CJ não paga — pagamento lá é passo separado.
Sem `DROPCRUNER_CJ_API_KEY` (ou `CJ_API_KEY`) no ambiente, nada é
enviado e a tela diz que o fornecedor ainda não está conectado; erro da
CJ mantém o rascunho para tentar de novo; pedido já enviado nunca é
reenviado; o custo real retornado entra no lucro e prejuízo uma vez só;
quota de pedidos ao fornecedor por plano no mês (Free 10, Starter 100,
Pro 500, Studio 2000). Testes com API mockada: `python tests/test_cj.py`.
Para ligar: conta CJ do dono, Apps > Install App > API, depois
My CJ > Authorization > API > Add API (tipo API Key), gravar a chave só
no ambiente do servidor (`DROPCRUNER_CJ_API_KEY`, e
`DROPCRUNER_CJ_EMAIL` se a conta exigir) e reiniciar o app.

Cérebro de decisão GPT-6.3: a análise de produto calcula primeiro a
nota da fórmula (base determinística) e, com credencial própria no
ambiente, o GPT-6.3 na Azure OpenAI recomenda por cima — nota 0-100,
veredito (testa/aposta/descarta), investimento sugerido com teto rígido
do orçamento que o lojista informou, motivo simples e riscos, em JSON
validado com rigor (`app/brain.py`, Responses API v1:
`POST {endpoint}/openai/v1/responses`, header `api-key`, `model` =
deployment, saída estruturada json_schema). Resposta fora do padrão,
erro de API, quota estourada ou ausência de credencial caem para a
fórmula sem quebrar a tela, e a fonte da nota é indicada com
honestidade ("análise GPT-6.3" x "nota calculada"). A IA só recomenda:
dinheiro, pedido e pagamento continuam código determinístico e o
lojista aprova. Quota de chamadas ao cérebro por plano no mês (Free
20, Starter 200, Pro 1000, Studio 5000 — mesma qualidade, muda a
quantidade), backend + ledger (`brain_ledger` com tokens e custo
estimado só se houver preço configurado; custo nunca inventado).
Variáveis (só nomes): `DROPCRUNER_AZURE_OPENAI_ENDPOINT`,
`DROPCRUNER_AZURE_OPENAI_API_KEY`,
`DROPCRUNER_AZURE_OPENAI_DEPLOYMENT` (padrão `gpt-6.3`),
`DROPCRUNER_AZURE_OPENAI_API_VERSION` (opcional),
`DROPCRUNER_BRAIN_COST_PER_1K_TOKENS`/`DROPCRUNER_BRAIN_COST_CURRENCY`
(opcionais). Nunca copiar chave de Gaia/Astra/Shezeni. Testes com API
mockada, sem rede/gasto: `python tests/test_brain.py`.

Simulador público aberto com limite (`/simulador` PT, `/simulator` EN,
destaque no hero e na seção GPT-6.3 da home): sem cadastro, o visitante
escolhe um exemplo pronto (bom/médio/saturado) ou preenche os dados do
produto dele e vê em um clique nota 0-100, veredito direto (Testa /
Aposta mais forte / Descarta), quanto investir sugerido (nunca acima do
máximo informado), motivo simples e riscos — mesma fórmula do produto
e, com credencial do cérebro no ambiente, recomendação GPT-6.3 com
fonte honesta da nota. Limitado de propósito: 3 simulações grátis por
visitante (contador visível; `DROPCRUNER_SIM_FREE_LIMIT`), depois pede
conta grátis (Free tem 20 análises/mês); acompanhamento contínuo,
alertas, vários produtos e histórico ficam pra conta. Anti-abuso por
IP/hora (`DROPCRUNER_SIM_IP_HOURLY_CAP`, padrão 20) + cookie; nenhuma
simulação pública grava dado pessoal nem pede e-mail. Testes:
`python tests/test_simulator.py`.

Experiência só-nome (simulador e dashboard): o usuário informa só o
nome do produto (ou cola o link) e quanto pode investir no máximo
(sugestões 50/100/300 ou outro valor). O sistema busca/estima o resto:
com CJ configurada, o custo vem do catálogo do fornecedor
(`GET /product/listV2`, doc oficial API 2.0) e a tela diz "custo do
fornecedor CJ + estimativa do resto"; sem fonte real, é "estimativa
pra você testar" com faixa de custo/preço/entrega, nunca dado real.
Campos técnicos (buscas, interesse, concorrência, prazo) saíram da
tela principal e ficam em "Quero ajustar os números", fechado —
preencher é opcional e marca "números ajustados por você".

Economia unitária e cenários (premium GPT-6.3, enxuto no monolito):
cada resultado mostra quanto sobra por venda (preço menos custo,
frete, taxas, impostos e reserva de devolução, em Decimal —
`app/economics.py`), quanto pode pagar por cliente sem perder
(CPA de equilíbrio) e, com CPC, a conversão mínima pra empatar.
Premissas são estimadas e rotuladas, ajustáveis em "Quero ajustar
os números"; contribuição <= 0 é inviável e não gera recomendação.
Cenários Monte Carlo com semente fixa (`app/simulation.py`) mostram
mediana e faixa p5-p95 sob as premissas — frequência simulada,
nunca probabilidade de lucro; a nota 0-100 também não é porcentagem
de chance. Cada análise da conta grava snapshot no
`decision_ledger` (premissas, nota, veredito, orçamento, fonte,
qualidade dos dados e versão do motor) e aparece no histórico do
dashboard. Produto pode ser arquivado pra liberar quota de ativos
sem apagar histórico. Testes: `python tests/test_economics.py` e
`python tests/test_security.py`.


Simulador grátis (3 testes, sem cadastro): https://dropcruner.lamayoai.com/simulador
