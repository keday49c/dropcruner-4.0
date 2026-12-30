[English](README.md) · [Português (Brasil)](README.pt-BR.md)

# DropCruner — simulador de decisão para dropshipping + estudo de arquitetura multiagente

**Descubra se um produto merece seu dinheiro antes de gastar.** O DropCruner dá uma nota para o produto candidato (demanda, tendência, margem, saturação, prazo de entrega), explica o veredito em linguagem simples, sugere um orçamento de teste com teto rígido e mostra a economia unitária e uma distribuição Monte Carlo de resultados sob premissas declaradas.

![Demo do simulador — saída real gerada rodando o código, sem chaves de API](docs/demo-simulator.svg)

> Saída real de `app/simulator.py` (2026-12-30, nota calculada, premissas estimadas): produto em alta **80,2 — Aposta mais forte** (investimento sugerido 120,00), produto comum **59,0 — Testa** (37,50), produto saturado **45,4 — Descarta** (0,00). A nota é apoio à decisão, **não promessa de lucro** — nas premissas estimadas padrão, até o exemplo forte tem mediana simulada negativa, e a tela diz isso.

## Teste o simulador em 1 comando

```bash
docker compose -f docker-compose.demo.yml up --build
# abra http://localhost:8790/simulador   (English: http://localhost:8790/simulator)
```

Sem chave de API, sem cadastro, sem cartão. A imagem de demo (`Dockerfile.demo`) instala só as dependências leves da web (`requirements-demo.txt`) e sobe o app FastAPI na porta **8790**.

Sem Docker:

```bash
pip install -r requirements-demo.txt
python run_app.py   # http://localhost:8790/simulador
```

## Executável / instalador

Não há executável nem instalador para baixar. O DropCruner é um projeto de código-fonte: rode a demonstração do simulador com o comando Docker acima (ou a partir do código com Python) e explore o código completo a partir daí.

## O que ele faz

- **Simulador de decisão** (`app/simulator.py`): três exemplos prontos ou seus próprios números; nota de 0 a 100, veredito (*Aposta mais forte / Testa / Descarta*), investimento sugerido com teto rígido no máximo que você informou, motivos e riscos em linguagem simples.
- **Economia unitária** (`app/economics.py`): quanto sobra por venda depois de frete, taxas, impostos e reserva de devolução; CPA/CVR/ROAS de equilíbrio. Premissa estimada é rotulada como estimada; economia inviável zera o investimento sugerido.
- **Cenários Monte Carlo** (`app/simulation.py`): semente fixa (reprodutível), 2.000 simulações, mediana e faixa p5–p95. A frequência de resultado não-negativo é frequência *dentro da simulação, sob as premissas* — nunca apresentada como probabilidade de lucro.
- **Arquitetura multiagente** (`agents/`, `crew/`): 8 agentes CrewAI — Alpha Hunter, Risk Quant, Portfolio Manager, Pricing Arbitrage, Store Deployment, Conversion Optimization, Finance Controller e Black Swan Monitor — sobre um núcleo quantitativo (`core/`): motor de nota PAS, motor de risco, alocação de portfólio inspirada em Markowitz/Kelly, tesouraria e alertas.
- **Casca de produto** (`app/`): contas, planos com quotas aplicadas no backend e ledger de uso, billing (Stripe / Mercado Pago), código de integração com fornecedor CJ e Shopify, utilitários de segurança (segredos criptografados em repouso, tokens de sessão).

## Escopo honesto — leia antes de julgar o repositório

- Isto é um **portfólio / estudo de arquitetura** do autor. **Não** é um hedge fund autônomo: nunca operou com capital real de cliente e nenhuma receita é alegada. Um README anterior (preservado em [`docs/README-original-20261225.md`](docs/README-original-20261225.md)) usava esse enquadramento; este o substitui pelo que o código realmente prova.
- O **simulador roda sozinho**, com zero chaves — é a parte demonstrável, e tem testes (`tests/test_simulator.py`).
- O **ciclo completo de agentes** (`main.py`, o `Dockerfile` original) exige contas e chaves pagas de terceiros: o `.env.example` lista **68 variáveis** (Shopify, Stripe, Mercado Pago, CJ, Serply, OpenAI/Azure OpenAI, SMTP, Google…). Sem isso, o ciclo não faz o que descreve. Considere esse custo antes de tentar.
- Com credencial de "cérebro" de IA configurada, o simulador pode sobrepor uma recomendação de modelo à fórmula — rotulando a fonte com honestidade (nota calculada × modelo). Sem ela, você recebe a nota calculada, como na demo acima.

## Arquitetura

```
app/            App web FastAPI: simulador, contas, planos/quotas, billing, CJ, segurança
core/           Motor alpha PAS, motores de risco/portfólio/tesouraria, persistência, alertas
agents/         8 agentes CrewAI (caça, risco, portfólio, preço, deploy, conversão, finanças, cisne negro)
crew/           Orquestração CrewAI (tasks, config)
infrastructure/ Clientes Shopify / Stripe / Serply / Browserbase
config/         settings, constantes, logging
tests/          12 arquivos de teste (simulador, billing, CJ, segurança, auth, checkout, flow…)
```

**Stack:** Python 3.11+, FastAPI + Uvicorn, CrewAI, Pydantic, SQLite, integrações Stripe / Mercado Pago / Shopify / CJ, Docker.

## Testes

```bash
pip install -r requirements-demo.txt httpx
python tests/test_simulator.py
```

## Autor

Criado por **David Ferreira Magalhães** — programador, desenvolvedor e idealizador do projeto.

## Licença

[MIT](LICENSE) © 2026 David Ferreira Magalhães
