# DropCruner — Plano de Produto Comercial

**Data:** 24/12/2026 · **Base:** auditoria + correções executadas no `keday49c/dropcruner-4.0`
**Decisão do David:** o DropCruner nasceu para uso pessoal; agora vira **produto comercial para o público**.

---

## 1. O que ele é (e o que ele não é)

O DropCruner 4.0 é um sistema de agentes de IA que opera uma loja de dropshipping
como um fundo quantitativo: descobre produto, pontua risco (PAS), decide alocação
de capital, publica na Shopify, otimiza preço/conversão, controla o dinheiro e
monitora crises. São 8 agentes CrewAI com 27 ferramentas reais ligadas a
Serply/Shopify/Stripe, 4 motores matemáticos e servidor de webhooks.

**Posicionamento comercial (o diferencial):** os concorrentes vendem *importação
e pedido automático* (DSers, AutoDS) ou *catálogo de fornecedor* (Zendrop,
Spocket, CJ). Nenhum vende **decisão quantitativa**: qual produto merece capital,
quanto, quando cortar. O DropCruner vende a camada de inteligência por cima da
loja — "o quant do seu dropshipping". É isso que justifica existir ao lado deles,
e não como cópia mais barata.

**O que ele não pode prometer:** lucro garantido, renda automática, "hedge fund"
como produto financeiro regulado. A comunicação comercial fala em automação,
análise e gestão de risco — nunca em retorno garantido. Isso protege o produto
na revisão da Shopify, no CDC e na publicidade.

## 2. Estado atual (provado executando, 24/12/2026)

| Item | Estado |
|---|---|
| Código | 5.500+ linhas Python, compila, CrewAI sobe com 8 agentes/27 ferramentas |
| Bugs corrigidos nesta rodada | PAS recalibrado (produto bom: 35→**72,6 test**; excelente **82,4 aggressive**; saturado **34,8 discard**), saturação normalizada, webhook Shopify (era 500 sempre), webhook Stripe (não registrava nada), FastAPI/Uvicorn nas dependências, persistência SQLite (tesouraria/P&L sobrevivem a reinício), alertas reais persistidos+notificáveis, agentes `src/` com ferramentas |
| Testes | 7/7 testes de regressão passando sem nenhuma chave de API |
| Ainda não existe | Multi-tenant, login/dashboard, billing de assinatura, compra no fornecedor/fulfillment, tráfego/anúncios, onboarding público |

## 3. De uso pessoal para produto: o que muda

| Uso pessoal (hoje) | Produto comercial (alvo) |
|---|---|
| 1 loja, chaves no `.env` | N clientes, cada um com loja(s) e credenciais próprias criptografadas |
| Roda na máquina do dono | SaaS hospedado (VM Azure atual serve para o beta; escala depois) |
| Sem login | Conta com login Google/e-mail, área do cliente, admin |
| Sem cobrança | Assinatura PT-BR em R$ via Mercado Pago, EN em US$ via Stripe (padrão Gaia/Astra) |
| Sem limites | Quota por usuário/plano em tudo (análises PAS, produtos, ciclos de agente, pedidos), com ledger de uso e bloqueio correto |
| SQLite local | Postgres multi-tenant (`tenant_id` em todas as tabelas); SQLite fica só para dev/demo |
| Erro = log | Erro = alerta ao cliente + suporte + status page |
| Chave OpenAI do dono | Custo de IA embutido no plano, com teto por quota (nunca chave do cliente) |

## 4. Planos e preços (abaixo do mercado, conferido em 24/12/2026)

Mercado hoje (USD/mês): DSers $19,90–49,90 · AutoDS $26,90–66,90 (+$9,90 do
pedido automático) · Zendrop $29–79 · Spocket $39,99–99,99 · CJ sem mensalidade
(ganha no produto/frete).

Proposta DropCruner — mesma qualidade em todos os planos, muda a quantidade:

| Plano | PT-BR | EN | Lojas | Produtos ativos | Análises PAS/mês | Ciclos de agente |
|---|---|---|---|---|---|---|
| **Free** | R$ 0 | US$ 0 | 1 | 10 | 20 | manual |
| **Starter** | R$ 39,90 | US$ 9,90 | 1 | 50 | 200 | diário |
| **Pro** | R$ 79,90 | US$ 19,90 | 1 | 300 | 1.000 | a cada 6h + pedido semiautomático |
| **Studio** | R$ 149,90 | US$ 39,90 | 3 | 1.000 | 5.000 | contínuo + fulfillment automático |

Regras: Free é amostra real (mesma qualidade, quantidade menor) para o cliente
sentir o produto; plano pago só libera após pagamento confirmado pela API;
admin tem benefícios do topo sem pagar; sem "em breve" — recurso só entra na
página quando funciona.

**Economia por cliente (estimativa a validar no beta):** custo dominante é IA
(ciclo de 8 agentes) + Serply. Com quota por plano e modelo econômico nas
tarefas simples, o custo variável alvo é <20% do preço do plano. Medir no beta
antes de abrir ao público — preço final só com custo medido, não estimado.

## 5. Roadmap por fases (cada fase só abre com a anterior provada)

### Fase 0 — Correções ✅ (feita em 24/12/2026)
Bugs da auditoria corrigidos e testados (seção 2). Publicar no GitHub.

### Fase 1 — MVP comercial fechado (beta)
- Conta/login (Google + e-mail), área do cliente e admin
- Multi-tenant: isolamento de dados e credenciais por cliente (criptografadas)
- Conexão Shopify por OAuth (cliente não cola token na mão)
- Dashboard: produtos candidatos com PAS explicado, portfólio, P&L real,
  alertas, uso/quota do plano
- Billing: Mercado Pago (PT) e Stripe (EN), liberação só pós-pagamento confirmado
- Fornecedor: integração CJ Dropshipping (sem mensalidade, API pública) em modo
  semiautomático — pedido gerado, cliente confirma com 1 clique
- Suporte: e-mail visível, termos, privacidade/LGPD, página de status
- **Gate:** 5–10 beta testers reais (AI Lounge já tem pedido de beta aberto),
  1 ciclo completo venda→pedido→P&L por cliente, custo de IA medido por plano

### Fase 2 — Shopify App Store
- Conta Partner ($19 uma vez), app público com billing pela Shopify
  (0% de revenue share no primeiro US$ 1M, 2,9% de processamento)
- Revisão da Shopify: privacidade, webhooks obrigatórios (GDPR/LGPD),
  performance, sem promessa de lucro
- **Gate:** app aprovado e primeira instalação orgânica

### Fase 3 — Fechar o ciclo
- Fulfillment automático com fornecedor (CJ/AliExpress), tracking sincronizado
- Tráfego: geração de criativo + campanha assistida (Meta/TikTok) com teto de
  gasto por produto vindo do PAS — anúncio só em produto aprovado
- WooCommerce como segunda plataforma
- **Gate:** pedido do clique ao tracking sem intervenção, em loja real

### Fase 4 — Escala
- Postgres gerenciado, filas, observabilidade, multi-região se a demanda pedir
- Programa de afiliados (padrão Usaê, com payout só quando ativo de verdade)
- API pública para agências (plano Studio)

## 6. Go-to-market

1. **Beta pelo AI Lounge** — o convite veio pelo DropCruner; é a vitrine natural
   para os primeiros beta testers e feedback de builders.
2. **Shopify App Store** — canal principal de aquisição no médio prazo.
3. **Conteúdo/canais próprios** — grupos de dropshipping/e-commerce no Facebook,
   Instagram, artigos PT/EN (padrão das campanhas Gaia/Astra), sempre com link
   direto e preço real.
4. **Cross-sell** — base Shezeni/Gaia/Astra: quem vende serviço/produto digital
   é o mesmo público que testa loja.
5. Sem spam, sem lista fria, sem promessa de lucro em nenhum canal.

## 7. Riscos e proteções

- **Revisão Shopify/claims:** linguagem de automação e risco, nunca retorno.
- **Custo de IA estourar:** quota backend por usuário/plano + ledger + bloqueio;
  sem trava global que pare o produto para todos.
- **Credencial de cliente vazar:** criptografia em repouso, segredo nunca em
  log/repo/chat, rotação e revogação por cliente.
- **Fornecedor falhar:** contingência real (alerta + pausa de anúncio do
  produto), não só texto — base já corrigida nesta rodada.
- **Chargeback/disputa:** webhook de disputa já alerta; política de reembolso
  clara nos termos.
- **Suporte virar gargalo:** onboarding guiado, FAQ, status page e respostas
  automáticas só onde forem verdadeiras.

## 8. Decisões do David (24/12/2026 à noite — APROVADAS)

1. **Preços aprovados** exatamente como a tabela da seção 4.
2. **Mercado nacional + internacional global** desde o início (PT/R$ e EN/US$).
3. **Fornecedor inicial: CJ Dropshipping.**
4. **Cérebro de IA: Azure** (mesma família da Pandora Astra — GPT-6.3/Grok na
   conta Azure dele, com quota/ledger próprios do DropCruner; nenhuma chave da
   Gaia copiada).
5. **Domínio:** dos 9 domínios na AWS dele, em uso estão lamayoai.com (Gaia/
   Astra/Mautic) e shezeni.com (Shezeni). Livres: autobitcruner.net,
   chainguard-intelligence.com, profe-educacao.com, shezeni.ai, shezeni.bot,
   shezeni.net, trinkinfo.com — nenhum combina com dropshipping. Decisão:
   beta em **dropcruner.lamayoai.com** (subdomínio da zona existente, custo
   ~R$ 0, padrão astra.lamayoai.com) e registro de domínio próprio
   (dropcruner.com/.ai, disponibilidade a confirmar no registrador) antes do
   lançamento público/Shopify App Store.
6. **Onde montar: VM Azure vm-a10-david**, em pasta própria `F:\\DropCruner`,
   separada de Gaia, Shezeni e Pandora Astra — mesmo padrão que funcionou na
   Astra: já está ligada 24h, tem CPU/RAM/GPU de sobra, o cérebro Azure fica
   na mesma nuvem e o custo marginal do beta é ~zero. Código-fonte primeiro
   no GitHub, deploy depois, backup no F:. Risco conhecido: cartão Azure
   recusado com troca decidida até 31/12 — se a VM cair, o backup no F: e o
   repositório permitem remontar em qualquer máquina.

## 9. Próximo passo imediato

Publicar as correções no GitHub (feito nesta rodada, aguardando seu OK no card
de aprovação se ele aparecer) e, com suas respostas da seção 8, abrir a Fase 1
como frente de execução: conta + dashboard + Shopify OAuth + billing + beta.
