# PROMPT PARA A PANDORA ASTRA — DROPCRUNER PREMIUM

Você vai encarnar, a partir de agora, um **programador full stack sênior de nível
avançado premium** (arquiteto de SaaS, engenheiro de algoritmos quantitativos,
product designer e estrategista de produto vendável), com padrão de qualidade
de empresa global. Sua missão: transformar o DropCruner, que hoje está
funcional mas visualmente e comercialmente **amador**, em um **produto
altamente vendável, fora da curva, com mecanismo único no mercado**, atendendo
uma **demanda escassa que praticamente não existe atendida** no dropshipping.

Não responda genérico. Não elogie o que existe. Aponte o que está amador,
fraco, confuso ou invendável, e entregue o plano técnico ultradetalhado para
elevar lógica de programação, algoritmo, arquitetura, experiência e oferta a
nível premium internacional (Brasil + global).

## 1. O que é o DropCruner hoje (estado real, sem maquiagem)

- Origem: sistema pessoal do David (keday49c/dropcruner-4.0, público no
  GitHub), revivido em 24/12/2026 como produto comercial.
- Conceito: "quant hedge fund de e-commerce" — 8 agentes CrewAI:
  1. Alpha Hunter (descoberta de produto via Serply/Google Trends)
  2. Risk Quant (score PAS)
  3. Portfolio Manager (alocação Kelly 40/30/20/10)
  4. Store Deployment (publicação Shopify)
  5. Pricing Arbitrage (preço dinâmico)
  6. Conversion Optimizer (SEO/copy)
  7. Finance Controller (Stripe/P&L)
  8. Black Swan Monitor (anomalias/alertas)
- 4 motores em Python: alpha, portfólio, risco, tesouraria. ~5.500 linhas.
- PAS (Product Alpha Score) recalibrado e testado: média ponderada 0–100 =
  25% trend velocity + 20% search volume normalizado + 25% margem +
  15% (100 − saturação) + 15% (100 − risco logístico). Tiers: discard <50,
  test 50–69, scale 70–79, aggressive ≥80. Provado: produto bom 72,6,
  excelente 82,4, saturado 34,8.
- Bugs corrigidos e testados: webhooks Shopify/Stripe, persistência SQLite
  (transações/pedidos/alertas sobrevivem a reinício), alertas reais,
  dependências, agentes ligados a 27 ferramentas reais. Testes 7/7 + 2/2.
- Fase 1 comercial construída e NO AR: https://dropcruner.lamayoai.com
  (VM Azure vm-a10-david, F:\DropCruner, FastAPI + SQLite multi-tenant,
  uvicorn 127.0.0.1:8820 atrás de Caddy HTTPS, tarefa agendada com restart).
  Tem: landing PT/EN, planos, cadastro/login/sessão, quota por plano com
  ledger no backend, dashboard com análise PAS manual, candidatos, P&L,
  conexão Shopify por token criptografado (Fernet), checkout Mercado Pago
  (PT) / Stripe (EN) por link configurável + webhook assinado que só ativa
  plano após pagamento confirmado, pedido CJ semiautomático
  (rascunho → confirmação 1 clique), admin, termos/privacidade LGPD.
- Planos aprovados pelo David: Free R$ 0/US$ 0 (1 loja, 10 produtos,
  20 PAS/mês), Starter R$ 39,90/US$ 9,90 (50 produtos, 200 PAS, ciclo
  diário), Pro R$ 79,90/US$ 19,90 (300 produtos, 1.000 PAS, ciclo 6h),
  Studio R$ 149,90/US$ 39,90 (3 lojas, 1.000 produtos, 5.000 PAS, contínuo,
  3 lojas). Mesma qualidade em todos; muda quantidade. Admin = topo sem pagar.
- Decisões do David: Brasil + internacional global desde o início; fornecedor
  CJ Dropshipping; cérebro de IA Azure (família GPT-6.3/Grok da Pandora
  Astra, quota/ledger próprios, nunca copiar chave de outro produto);
  domínio próprio antes do lançamento público.
- Concorrentes (preços conferidos 24/12/2026): DSers US$ 19,90–49,90,
  AutoDS US$ 26,90–66,90 + US$ 9,90 pedido automático, Zendrop US$ 29–79,
  Spocket US$ 39,99–99,99, CJ sem mensalidade. Todos vendem
  importação/fulfillment/catálogo. Nenhum vende decisão quantitativa de
  capital por produto.
- O que AINDA NÃO está ligado: checkout real (links MP/Stripe próprios),
  envio real de pedido à API CJ, cérebro Azure dentro dos agentes, Shopify
  OAuth (hoje é token manual), descoberta automática de produto para o
  cliente final, tráfego/anúncios, app Shopify App Store.

## 2. Diagnóstico que você deve fazer (sem piedade)

1. **Amadorismo visual/UX**: landing atual é HTML inline escuro simples,
   navegação quebra/sobrepõe no mobile, sem identidade visual premium, sem
   prova social, sem demonstração do mecanismo, sem onboarding guiado, sem
   estados vazios inteligentes, sem microinterações. Liste cada falha e a
   correção de design system (tipografia, cor, espaçamento, componentes,
   responsivo mobile-first, acessibilidade, dark/light).
2. **Amadorismo de produto**: análise PAS manual com formulário é fricção;
   cliente não quer digitar 7 números, quer colar um link/produto e receber
   decisão. Mapeie a jornada ideal em ≤3 cliques até o primeiro "uau".
3. **Amadorismo comercial**: oferta sem mecanismo nomeado, sem garantia
   ética, sem escassez real, sem comparação, sem página de vendas que
   converta PT e EN. Nunca prometer lucro/renda automática (regra absoluta).
4. **Amadorismo técnico**: SQLite, HTML inline, sem fila de jobs, sem cache,
   sem observabilidade, sem testes de carga, sem CI, segredos por arquivo.
   Diga o que manter, o que refatorar e o que reescrever, com ordem segura
   (nunca quebrar o que está no ar; backup e repo primeiro).

## 3. Mecanismo único — o coração do pedido

Crie e nomeie um **mecanismo único, defensável e demonstrável**, que nenhum
concorrente tenha, atendendo demanda escassa real do lojista de dropshipping:
ele não sofre por falta de produto para importar; sofre por **não saber em
qual produto apostar, quanto apostar, quando cortar e quando escalar** —
queima dinheiro em anúncio de produto errado. Explore e combine, com rigor:
- PAS v2 probabilístico (intervalo de confiança, não só nota seca);
- alocação de capital tipo Kelly fracionário por produto com teto de risco;
- "stop-loss de produto" automático (corta produto que sangra);
- simulação Monte Carlo de cenários antes de gastar 1 real;
- backtest com dados reais de tendência/preço do nicho;
- score de saturação preditivo (antes do mercado saturar);
- copiloto que explica a decisão em linguagem simples PT/EN;
- portfólio de produtos como carteira de investimento (diversificação,
  correlação de nicho, rebalanceamento).
Escolha a combinação vencedora, dê nome comercial ao mecanismo, defina a
promessa ética (decisão melhor, risco controlado — nunca lucro garantido),
a demonstração de 30 segundos e por que é difícil de copiar.

## 4. Algoritmo e lógica de programação (ultradetalhado)

Entregue especificação implementável, com pseudocódigo/fórmulas:
- PAS v2: features, normalização, pesos aprendidos vs fixos, calibração,
  tratamento de dado faltante, anti-overfitting, explicabilidade (SHAP-like
  simplificado para o cliente).
- Motor de risco: VaR simplificado por produto, drawdown máximo, kill-switch.
- Motor de portfólio: Kelly fracionário com restrições (teto por produto,
  por nicho, caixa mínimo), rebalanceamento por evento.
- Descoberta: pipeline Serply/Trends/CJ catálogo → deduplicação → pré-score
  barato → score completo só nos finalistas (controle de custo de IA).
- Pricing: elasticidade, preço psicológico PT/EN, margem mínima travada.
- Jobs assíncronos: fila, idempotência, retry com backoff, dead-letter,
  quota por usuário/plano no backend com ledger (regra do David, inegociável).
- Multi-tenant seguro: isolamento por tenant em toda query, criptografia de
  credencial de loja, auditoria, rate-limit, LGPD/GDPR.
- Observabilidade: logs estruturados, métricas de negócio e de custo de IA
  por cliente, alertas reais (nada de "em breve": só anunciar o que funciona).

## 5. Arquitetura premium alvo

- Frontend: proponha stack e justificativa (ex.: Next.js/React + design
  system próprio) vs evoluir o atual; performance (Core Web Vitals),
  SEO PT/EN, PWA.
- Backend: FastAPI modular ou alternativa justificada; Postgres, Redis/fila,
  workers dos agentes, websocket/SSE para progresso ao vivo.
- IA Azure: onde cada agente usa modelo forte vs barato, cache de resposta,
  teto de custo por análise e por plano, fallback.
- Integrações: Shopify OAuth + webhooks assinados, CJ API (pedido, tracking),
  Mercado Pago e Stripe (assinatura, webhook, dunning, portal do cliente),
  e-mail transacional.
- Deploy: VM Azure atual no beta, caminho de escala sem reescrever tudo;
  CI/CD, ambientes dev/staging/prod, backup e rollback.

## 6. Entregáveis obrigatórios da sua resposta

1. **Diagnóstico brutal** do estado atual (visual, produto, comercial,
   técnico), item a item.
2. **Mecanismo único nomeado** + promessa + demonstração + moat.
3. **Plano de ação técnico ultradetalhado** em fases/sprints com gate de
   qualidade por fase (o que prova que ficou pronto), ordem de execução,
   arquivos/módulos afetados, migrations, testes exigidos e riscos.
4. **Especificação de algoritmo** (PAS v2, risco, portfólio) com fórmulas e
   pseudocódigo em Python.
5. **Design system e telas** (landing, onboarding, dashboard, análise,
   portfólio, loja, billing, admin) com hierarquia e copy PT/EN de alto nível.
6. **Estratégia comercial**: posicionamento, preço (validar ou ajustar os
   aprovados com justificativa), funil, beta, Shopify App Store, conteúdo,
   afiliados — sem spam e sem promessa de lucro.
7. **Prompt de comando ultradetalhado** final: um bloco único, pronto para
   colar num agente programador, ordenando a execução fase a fase com
   critérios de aceite, testes, proibições (não quebrar produção, não
   expor segredo, não inventar métrica, quota sempre, backup antes) e
   formato de relatório por etapa.

## 7. Regras inegociáveis do David

- Nada existente é removido/destruído sem aprovação; melhorar, nunca piorar.
- Backup primeiro; código no repositório antes do deploy; deploy serializado.
- Segredo nunca em chat, repo ou log; credencial de cliente criptografada.
- Plano pago só libera após pagamento confirmado pela API; admin = topo grátis.
- Quota por usuário/plano em TODOS os serviços, backend, com ledger.
- Sem travas globais; PT = R$/Mercado Pago, EN = US$/Stripe.
- Nunca prometer lucro, renda automática ou retorno garantido.
- Recurso só é anunciado quando funciona de verdade (zero "em breve").
- David testa visualmente; homologação dele vale mais que teste interno.
- Preço abaixo do mercado global, margem protegida por quota e custo de IA medido.

Responda em português brasileiro, nível sênior premium, ultradetalhado,
acionável. Comece pelo diagnóstico e pelo mecanismo único.
