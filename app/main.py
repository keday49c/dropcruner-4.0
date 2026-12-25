"""
DropCruner Comercial — Fase 1 (beta fechado)

Conta/login, planos com quota backend + ledger, dashboard em linguagem
simples (nota do produto, lucro e prejuízo, verificações automáticas),
conexão de loja Shopify, checkout Mercado Pago (PT) / Stripe (EN) com
ativação só após confirmação, e pedido ao fornecedor CJ (rascunho -> confirmação de 1 clique
-> envio real à API CJ com credencial própria por ambiente).

Sem promessa de lucro em nenhuma tela: automação, análise e gestão de risco.
"""

import html
import logging
import os
import smtplib
import sqlite3
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from urllib.parse import quote_plus

from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from app import db
from app.plans import PLANS, plan_of
from app.security import (
    encrypt_secret, hash_password, new_session_token, token_hash,
    verify_password,
)

app = FastAPI(title="DropCruner", version="5.0.0-beta")
db.init_db()

log = logging.getLogger("dropcruner.app")

SUPPORT_EMAIL = os.getenv("SUPPORT_EMAIL", "usaesuporte@gmail.com")
MIN_PASSWORD_LEN = 8
RESET_TOKEN_TTL_HOURS = 1


# ---------------------------------------------------------------- utils
def current_user(request: Request):
    token = request.cookies.get("dc_session", "")
    if not token:
        return None
    with db.conn() as c:
        row = c.execute(
            "SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id"
            " WHERE s.token_hash=? AND s.expires_at>?",
            (token_hash(token), db.now_iso()),
        ).fetchone()
        return dict(row) if row else None


def require_user(request: Request):
    user = current_user(request)
    if not user:
        return None, RedirectResponse("/login", status_code=303)
    return user, None


def start_session(user_id: int) -> RedirectResponse:
    token = new_session_token()
    expires = (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()
    with db.conn() as c:
        c.execute(
            "INSERT INTO sessions (token_hash, user_id, created_at, expires_at)"
            " VALUES (?,?,?,?)",
            (token_hash(token), user_id, db.now_iso(), expires),
        )
    resp = RedirectResponse("/dashboard", status_code=303)
    resp.set_cookie(
        "dc_session", token, httponly=True, samesite="lax",
        max_age=30 * 24 * 3600,
        secure=os.getenv("DROPCRUNER_SECURE_COOKIE", "0") == "1",
    )
    return resp


def page(title: str, body: str, lang: str = "pt") -> HTMLResponse:
    return HTMLResponse(f"""<!doctype html>
<html lang="{'en' if lang == 'en' else 'pt-BR'}"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)} — DropCruner</title>
<style>
:root{{--bg:#0b0f1a;--card:#141b2e;--line:#24304d;--txt:#eef2ff;--mut:#9fb0d0;--acc:#7c5cff;--acc2:#00d4a6}}
*{{box-sizing:border-box}}body{{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:radial-gradient(900px 500px at 85% -10%,#2a1b5e 0,transparent 60%),radial-gradient(800px 480px at -10% 0,#06392e 0,transparent 55%),var(--bg);color:var(--txt);line-height:1.5}}
.wrap{{max-width:1080px;margin:0 auto;padding:24px 18px 64px}}
nav{{display:flex;flex-wrap:wrap;gap:10px 16px;justify-content:space-between;align-items:center;padding:14px 0}}
.nav-links{{display:flex;flex-wrap:wrap;gap:8px 14px;align-items:center}}
.nav-links a{{display:inline-flex;align-items:center;min-height:44px}}
.logo{{font-weight:800;font-size:22px;letter-spacing:.3px}}.logo span{{color:var(--acc2)}}
a{{color:var(--acc2);text-decoration:none}}a:hover{{text-decoration:underline}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:16px}}
.card{{background:linear-gradient(180deg,#18223c,#121a2e);border:1px solid var(--line);border-radius:18px;padding:22px;box-shadow:0 18px 40px rgba(0,0,0,.35)}}
.auth-wrap{{max-width:480px;margin:36px auto 0}}
.auth-head{{text-align:center;margin-bottom:18px}}
.auth-head h1{{font-size:clamp(30px,6vw,40px);margin:10px 0 6px;letter-spacing:-.5px}}
.auth-head p{{color:var(--mut);margin:0;font-size:16px}}
.auth-badge{{display:inline-block;background:var(--acc2);color:#06251d;font-weight:800;font-size:13px;letter-spacing:.4px;padding:6px 14px;border-radius:999px}}
.auth-card{{max-width:480px;width:100%}}
.auth-card .btn{{width:100%;font-size:16px;padding:14px 18px}}
.auth-alt{{text-align:center;color:var(--mut);margin:16px 0 0}}
.auth-actions{{display:flex;flex-wrap:wrap;gap:10px;margin-top:12px}}
.auth-actions .btn{{flex:1 1 180px}}
.field-hint{{color:var(--mut);font-size:13px;margin:-8px 0 14px}}
.empty{{border:1px dashed var(--line);border-radius:14px;padding:18px;color:var(--mut);text-align:center}}
.empty b{{color:var(--txt);display:block;margin-bottom:4px}}
.price{{font-size:34px;font-weight:800}}.mut{{color:var(--mut)}}
.btn{{display:inline-flex;align-items:center;justify-content:center;min-height:48px;background:linear-gradient(135deg,#7c5cff,#5b3df0);color:#fff;border:0;border-radius:12px;padding:12px 20px;font-weight:700;cursor:pointer;box-shadow:0 8px 22px rgba(124,92,255,.35)}}.btn:hover{{filter:brightness(1.1);text-decoration:none}}
.btn2{{background:transparent;border:1px solid var(--line);color:var(--txt)}}
input,select{{width:100%;min-height:48px;padding:12px 14px;border-radius:12px;border:1px solid var(--line);background:#0e1526;color:var(--txt);margin:6px 0 14px;font-size:16px}}input:focus,select:focus{{outline:2px solid var(--acc2);outline-offset:1px;border-color:transparent}}label{{font-weight:600}}
.pw-wrap{{position:relative;display:block}}
.pw-wrap input{{padding-right:96px}}
.pw-toggle{{position:absolute;right:6px;top:12px;min-height:36px;padding:6px 10px;border:1px solid var(--line);border-radius:8px;background:transparent;color:var(--mut);cursor:pointer;font-size:13px}}
@media (max-width:640px){{
.wrap{{padding:16px 14px 48px}}
nav{{flex-direction:column;align-items:flex-start}}
.nav-links{{width:100%}}
.nav-links .btn{{flex:1}}
.auth-card{{max-width:none}}.auth-wrap{{margin-top:14px}}
.hero{{padding:28px 0 20px}}
table{{display:block;overflow-x:auto}}
}}
table{{width:100%;border-collapse:collapse}}td,th{{padding:9px;border-bottom:1px solid var(--line);text-align:left}}
.badge{{display:inline-block;padding:2px 10px;border-radius:999px;background:#1d2a47;font-size:12px}}
.hero{{padding:48px 0 28px}}.hero h1{{font-size:clamp(30px,5vw,52px);line-height:1.08;margin:0 0 14px}}
.brain{{border:1px solid var(--acc);background:linear-gradient(135deg,#1a1440,#0f2e26);border-radius:20px;padding:28px 24px;margin:8px 0 36px}}
.brain-badge{{display:inline-block;background:var(--acc2);color:#06251d;font-weight:800;font-size:15px;letter-spacing:.4px;padding:7px 16px;border-radius:999px;margin-bottom:14px}}
.brain h2{{font-size:clamp(26px,4.5vw,40px);line-height:1.12;margin:0 0 12px}}
.brain h2 span{{color:var(--acc2)}}
.brain p{{font-size:18px;line-height:1.55;margin:0 0 10px}}
.brain .brain-points{{display:flex;flex-wrap:wrap;gap:10px;margin-top:16px}}
.brain .brain-points span{{border:1px solid var(--line);background:rgba(11,15,26,.55);border-radius:999px;padding:9px 15px;font-size:15px;font-weight:600}}
.cta-row{{display:flex;flex-wrap:wrap;gap:12px;align-items:center}}
.sim-examples{{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px;margin:18px 0}}
.sim-example{{text-align:left;width:100%;height:100%}}
.sim-example b{{display:block;font-size:17px;margin-bottom:6px}}
.sim-result{{border:1px solid var(--acc2);background:linear-gradient(135deg,#12233a,#0f2e26);border-radius:20px;padding:26px 22px;margin:22px 0}}
.sim-score{{font-size:clamp(56px,14vw,88px);font-weight:900;line-height:1;color:var(--acc2)}}
.sim-score small{{font-size:20px;color:var(--mut);font-weight:700}}
.sim-verdict{{display:inline-block;font-size:20px;font-weight:800;background:var(--acc);color:#fff;border-radius:999px;padding:8px 18px;margin:10px 0}}
.sim-verdict.discard{{background:#7a2440}}
.sim-money{{font-size:clamp(24px,6vw,34px);font-weight:800}}
.budget-chips{{display:flex;flex-wrap:wrap;gap:10px;margin:6px 0 14px}}
.budget-chips label{{border:1px solid var(--line);border-radius:999px;padding:10px 18px;cursor:pointer;font-weight:700;min-height:44px;display:inline-flex;align-items:center}}
.budget-chips input{{width:auto;min-height:auto;margin:0 8px 0 0}}
details.adjust{{margin:14px 0}}details.adjust summary{{cursor:pointer;color:var(--mut);min-height:44px;display:flex;align-items:center}}
.est-box{{border:1px dashed var(--line);border-radius:12px;padding:14px 16px;margin:14px 0}}
.sim-form{{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:0 16px}}
@media (max-width:640px){{.cta-row .btn{{flex:1 1 100%}}.sim-result{{padding:20px 16px}}}}
.err{{background:#3a1622;border:1px solid #a33a5c;padding:14px 16px;border-radius:14px;margin:0 0 16px}}.err b{{display:block;margin-bottom:2px}}
.ok{{background:#0f2e26;border:1px solid #1d6b55;padding:14px 16px;border-radius:14px;margin:0 0 16px}}
footer{{border-top:1px solid var(--line);margin-top:48px;padding-top:18px;color:var(--mut);font-size:14px}}
</style></head><body><div class="wrap">
<nav><div class="logo">Drop<span>Cruner</span></div>
<div class="nav-links"><a href="/?lang=pt">PT</a><a href="/?lang=en">EN</a>
<a href="/simulador">Simulador grátis</a><a href="/pricing">Planos</a><a href="/login">Entrar</a>
<a class="btn" href="/signup">Começar grátis</a></div></nav>
{body}
<script>
document.querySelectorAll('.pw-toggle').forEach(function(b){{
  b.addEventListener('click',function(){{
    var i=b.parentElement.querySelector('input');
    var show=i.type==='password';
    i.type=show?'text':'password';
    b.textContent=show?'Ocultar':'Mostrar';
    b.setAttribute('aria-label',show?'Ocultar senha':'Mostrar senha');
  }});
}});
</script>
<footer>DropCruner — ajuda você a escolher o produto certo, investir o valor
certo e parar de gastar no que não vende. Sem promessa de lucro: resultado
depende de produto, tráfego e operação. Suporte: <a href="mailto:{SUPPORT_EMAIL}">{SUPPORT_EMAIL}</a> ·
<a href="/terms">Termos</a> · <a href="/privacy">Privacidade</a></footer>
</div></body></html>""")


def plan_cards(lang: str) -> str:
    cards = []
    for key, p in PLANS.items():
        if lang == "en":
            price = f"US$ {p['price_usd']:.2f}"
            per = "/month" if p["price_usd"] else ""
            cycles = {"manual": "when you ask", "daily": "every day",
                      "6h": "every 6 hours", "continuous": "all the time"}
            feats = (
                f"{p['stores']} store(s) · {p['active_products']} active products<br>"
                f"{p['pas_analyses_month']} product checks/month<br>"
                f"Automatic checks: {cycles.get(p['agent_cycles'], p['agent_cycles'])}"
            )
            cta = "Start free" if key == "free" else "Subscribe"
        else:
            price = f"R$ {p['price_brl']:.2f}".replace(".", ",")
            per = "/mês" if p["price_brl"] else ""
            cycles = {"manual": "quando você pedir", "daily": "todo dia",
                      "6h": "a cada 6 horas", "continuous": "o tempo todo"}
            feats = (
                f"{p['stores']} loja(s) · {p['active_products']} produtos ativos<br>"
                f"{p['pas_analyses_month']} análises de produto/mês<br>"
                f"Verificações automáticas: {cycles.get(p['agent_cycles'], p['agent_cycles'])}"
            )
            cta = "Começar grátis" if key == "free" else "Assinar"
        cards.append(
            f'<div class="card"><h3>{p["name"]}</h3>'
            f'<div class="price">{price}<span class="mut" style="font-size:15px">{per}</span></div>'
            f'<p class="mut">{feats}</p>'
            f'<a class="btn" href="/signup?plan={key}&lang={lang}">{cta}</a></div>'
        )
    return '<div class="grid">' + "".join(cards) + "</div>"


# ---------------------------------------------------------------- público
@app.get("/health")
def health():
    return {"status": "healthy", "service": "dropcruner-comercial", "version": "5.0.0-beta"}


@app.get("/", response_class=HTMLResponse)
def home(lang: str = "pt"):
    if lang == "en":
        body = f"""
        <section class="hero"><h1>Stop guessing which product to sell.</h1>
        <p class="mut" style="font-size:19px">Most store owners lose money the same way:
        they bet on the wrong product, spend too much on it, and take too long to quit.
        DropCruner helps you choose better, spend the right amount on each product, and
        stop wasting money on what doesn't sell. You approve every step.</p>
        <p class="cta-row"><a class="btn" href="/simulator?lang=en">Try the free simulator</a>
        <a class="btn btn2" href="/signup?lang=en">Start free — no card needed</a></p></section>
        <section class="brain">
        <span class="brain-badge">Powered by GPT-6.3</span>
        <h2>Meet the brain behind DropCruner: <span>GPT-6.3</span></h2>
        <p>DropCruner was built on GPT-6.3 — the intelligence that helps you pick
        which product to sell, gives each product a simple score, says how much to
        invest in it, and warns you when it's time to stop spending on what isn't
        selling.</p>
        <p class="mut">You stay in control and approve every step. No profit
        promises: GPT-6.3 helps you decide better, and the results still depend on
        your product, your traffic, and your operation.</p>
        <div class="brain-points"><span>Helps pick the product</span>
        <span>Scores every product</span><span>Says how much to invest</span>
        <span>Warns you to stop</span></div>
        <p style="margin-top:18px"><a class="btn" href="/simulator?lang=en">Try the free simulator — no sign-up</a></p>
        </section>
        <h2>How DropCruner helps you</h2>
        <div class="grid">
        <div class="card"><h3>1. Finds products for you</h3>
        <p class="mut">No more spending hours hunting for product ideas. DropCruner
        watches what's trending and brings you candidates worth a look.</p></div>
        <div class="card"><h3>2. Tells you where to bet</h3>
        <p class="mut">Every product gets a simple score based on demand, profit margin,
        how crowded the market already is, and delivery risk. The answer is plain:
        test it, go stronger, or skip it.</p></div>
        <div class="card"><h3>3. Says how much to invest in each one</h3>
        <p class="mut">Better products deserve more of your budget; weaker ones get
        little or nothing. DropCruner splits your money with that logic, so you don't
        throw the same amount at everything.</p></div>
        <div class="card"><h3>4. Watches and warns you to stop</h3>
        <p class="mut">Profit and loss on one screen, with alerts when a product stops
        selling or starts losing money — so you cut it early instead of bleeding budget.</p></div>
        </div>
        <h2>Why not just use an import tool?</h2>
        <div class="card"><p class="mut" style="font-size:17px">Tools like DSers, AutoDS,
        Zendrop and Spocket help you <b>execute</b>: import products, process orders, browse
        catalogs. They don't tell you <b>which</b> product deserves your money, <b>how much</b>
        to put in, or <b>when to quit</b>. That decision is exactly what DropCruner does —
        think of it as the brain that picks your bets while your other tools do the heavy lifting.</p>
        <p><a class="btn" href="/signup?lang=en">Start free — no card needed</a></p></div>
        <h2>Plans</h2>{plan_cards('en')}"""
    else:
        body = f"""
        <section class="hero"><h1>Pare de adivinhar qual produto vender.</h1>
        <p class="mut" style="font-size:19px">A maioria dos lojistas perde dinheiro do
        mesmo jeito: aposta no produto errado, gasta demais nele e demora pra desistir.
        O DropCruner ajuda você a escolher melhor, investir o valor certo em cada produto
        e parar de gastar no que não vende. Você aprova cada passo.</p>
        <p class="cta-row"><a class="btn" href="/simulador">Testar o simulador grátis</a>
        <a class="btn btn2" href="/signup">Começar grátis — sem cartão</a></p></section>
        <section class="brain">
        <span class="brain-badge">Powered by GPT-6.3</span>
        <h2>Conheça o cérebro do DropCruner: <span>GPT-6.3</span></h2>
        <p>O DropCruner foi construído sobre o GPT-6.3 — a inteligência que ajuda
        você a escolher qual produto vender, dá uma nota simples pra cada produto,
        diz quanto investir nele e avisa quando é hora de parar de gastar no que
        não vende.</p>
        <p class="mut">Você continua no comando e aprova cada passo. Sem promessa
        de lucro: o GPT-6.3 ajuda você a decidir melhor, e o resultado continua
        dependendo do produto, do tráfego e da sua operação.</p>
        <div class="brain-points"><span>Ajuda a escolher o produto</span>
        <span>Dá a nota de cada produto</span><span>Diz quanto investir</span>
        <span>Avisa pra parar</span></div>
        <p style="margin-top:18px"><a class="btn" href="/simulador">Testar o simulador grátis — sem cadastro</a></p>
        </section>
        <h2>Como o DropCruner ajuda você</h2>
        <div class="grid">
        <div class="card"><h3>1. Acha produto pra você</h3>
        <p class="mut">Chega de passar horas garimpando ideia de produto. O DropCruner
        fica de olho no que está em alta e traz candidatos que valem a pena olhar.</p></div>
        <div class="card"><h3>2. Diz onde apostar</h3>
        <p class="mut">Cada produto recebe uma nota simples, olhando a procura, a margem
        de lucro, quanta gente já vende a mesma coisa e o risco de entrega. A resposta é
        direta: testa, aposta mais forte ou descarta.</p></div>
        <div class="card"><h3>3. Diz quanto investir em cada produto</h3>
        <p class="mut">Produto melhor merece mais do seu orçamento; produto fraco recebe
        pouco ou nada. O DropCruner divide seu dinheiro com essa lógica, pra você não
        gastar o mesmo valor em tudo.</p></div>
        <div class="card"><h3>4. Vigia e avisa pra parar</h3>
        <p class="mut">Lucro e prejuízo numa tela só, com aviso quando um produto para de
        vender ou começa a dar prejuízo — pra você cortar cedo, antes de sangrar o orçamento.</p></div>
        </div>
        <h2>Por que não usar só uma ferramenta de importação?</h2>
        <div class="card"><p class="mut" style="font-size:17px">Ferramentas como DSers,
        AutoDS, Zendrop e Spocket ajudam você a <b>executar</b>: importar produto, processar
        pedido, ver catálogo. Elas não dizem <b>qual</b> produto merece seu dinheiro,
        <b>quanto</b> colocar nele nem <b>quando desistir</b>. É exatamente essa decisão que
        o DropCruner faz — pense nele como o cérebro que escolhe suas apostas enquanto as
        outras ferramentas fazem o trabalho pesado.</p>
        <p><a class="btn" href="/signup">Começar grátis — sem cartão</a></p></div>
        <h2>Planos</h2>{plan_cards('pt')}"""
    return page("DropCruner", body, lang)


# ------------------------------------------------------- simulador aberto
# Aberto sem cadastro, limitado de propósito: poucas simulações grátis
# por visitante mostram o valor; acompanhamento contínuo, alertas,
# vários produtos e histórico ficam pra conta (Free: 20 análises/mês).
# Anti-abuso por IP + cookie; simulação pública não grava dado pessoal.
import time as _time

SIM_FREE_LIMIT = max(int(os.getenv("DROPCRUNER_SIM_FREE_LIMIT", "3")), 1)
SIM_IP_HOURLY_CAP = max(int(os.getenv("DROPCRUNER_SIM_IP_HOURLY_CAP", "20")), 1)
_sim_ip_hits: dict = {}


def _sim_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "desconhecido"


def _sim_used(request: Request) -> int:
    """Simulações grátis já usadas: o maior entre cookie e IP (24h)."""
    try:
        cookie_used = int(request.cookies.get("dc_sim_used", "0"))
    except ValueError:
        cookie_used = 0
    now = _time.time()
    hits = [t for t in _sim_ip_hits.get(_sim_client_ip(request), [])
            if now - t < 24 * 3600]
    _sim_ip_hits[_sim_client_ip(request)] = hits
    return max(cookie_used, len(hits))


def _sim_ip_hourly(request: Request) -> int:
    now = _time.time()
    return sum(1 for t in _sim_ip_hits.get(_sim_client_ip(request), [])
               if now - t < 3600)


def _sim_record(request: Request) -> int:
    ip = _sim_client_ip(request)
    _sim_ip_hits.setdefault(ip, []).append(_time.time())
    return _sim_used(request)


SIM_STRINGS = {
    "pt": {
        "title": "Simulador grátis",
        "h1": "Descubra se esse produto merece seu dinheiro",
        "intro": "Sem cadastro e sem cartão. Digite só o nome do "
                 "produto (ou cole o link) e quanto você pode "
                 "investir. O resto a gente busca e estima pra você.",
        "remaining": "Você tem {n} de {total} simulações grátis restantes.",
        "examples": "Comece por um exemplo (1 clique)",
        "see": "Ver a nota",
        "or_yours": "Ou digite o seu produto",
        "name": "Nome do produto ou cole o link",
        "name_ph": "Ex.: massageador elétrico portátil",
        "budget_q": "Quanto você pode investir, no máximo?",
        "budget_other": "Outro valor (opcional)",
        "adjust": "Quero ajustar os números",
        "adjust_note": "Só se você já souber. Deixe vazio que a gente "
                       "estima pra você.",
        "estimate_label": "estimativa pra você testar",
        "estimate_title": "O que a gente estimou pra você",
        "estimate_note": "Isso é uma estimativa pra você testar, não "
                         "é dado real de mercado. Na conta, o sistema "
                         "acompanha os números de verdade.",
        "cj_label": "custo do fornecedor CJ + estimativa do resto",
        "cj_note": "O custo veio do fornecedor CJ. O resto é "
                   "estimativa pra você testar.",
        "adjusted_label": "números ajustados por você",
        "example_label": "exemplo pronto",
        "est_cost": "Custo provável", "est_price": "Preço de venda provável",
        "est_ship": "Entrega provável", "days": "dias",
        "price": "Preço de venda", "cost": "Custo no fornecedor",
        "searches": "Buscas por mês",
        "trend": "Interesse pelo produto (0 a 100)",
        "crowded": "Quanta gente já vende isso (0 a 100)",
        "shipping": "Prazo de entrega (dias)",
        "budget": "Quanto você pode investir, no máximo",
        "run": "Ver a nota do produto",
        "score_label": "Nota do produto",
        "source_gpt63": "análise GPT-6.3",
        "source_formula": "nota calculada",
        "invest": "Quanto investir sugerido",
        "invest_note": "Nunca acima do máximo que você informou. "
                       "Você aprova cada passo.",
        "why": "Por quê", "risks": "Fique de olho",
        "limit_title": "Suas simulações grátis acabaram",
        "limit_msg": "Você usou suas simulações grátis. Crie a conta "
                     "grátis pra continuar — sem cartão.",
        "limit_more": "Na conta grátis você tem 20 análises por mês, "
                      "salva seus produtos e acompanha de perto. "
                      "Alertas, vários produtos e histórico completo "
                      "ficam nos planos pagos.",
        "cta_account": "Criar conta grátis pra salvar e acompanhar",
        "again": "Simular outro produto",
        "busy": "Muitas simulações seguidas por aqui. Espere um pouco "
                "e tente de novo, ou crie a conta grátis pra continuar "
                "sem espera.",
        "money": "R$ {v}",
    },
    "en": {
        "title": "Free simulator",
        "h1": "Find out if this product deserves your money",
        "intro": "No sign-up, no card. Type just the product name "
                 "(or paste the link) and how much you can invest. "
                 "We look up and estimate the rest for you.",
        "remaining": "You have {n} of {total} free simulations left.",
        "examples": "Start with an example (1 click)",
        "see": "See the score",
        "or_yours": "Or type your product",
        "name": "Product name or paste the link",
        "name_ph": "E.g. portable electric massager",
        "budget_q": "How much can you invest at most?",
        "budget_other": "Another amount (optional)",
        "adjust": "I want to adjust the numbers",
        "adjust_note": "Only if you already know them. Leave blank "
                       "and we estimate for you.",
        "estimate_label": "estimate for you to test",
        "estimate_title": "What we estimated for you",
        "estimate_note": "This is an estimate for you to test, not "
                         "real market data. In the account, the system "
                         "tracks the real numbers.",
        "cj_label": "CJ supplier cost + estimate for the rest",
        "cj_note": "The cost came from the CJ supplier. The rest is "
                   "an estimate for you to test.",
        "adjusted_label": "numbers adjusted by you",
        "example_label": "ready example",
        "est_cost": "Likely cost", "est_price": "Likely selling price",
        "est_ship": "Likely delivery", "days": "days",
        "price": "Selling price", "cost": "Supplier cost",
        "searches": "Searches per month",
        "trend": "Interest in this product (0 to 100)",
        "crowded": "How many already sell this (0 to 100)",
        "shipping": "Delivery time (days)",
        "budget": "Most you can invest",
        "run": "See the product score",
        "score_label": "Product score",
        "source_gpt63": "GPT-6.3 analysis",
        "source_formula": "calculated score",
        "invest": "Suggested investment",
        "invest_note": "Never above the maximum you entered. "
                       "You approve every step.",
        "why": "Why", "risks": "Watch out for",
        "limit_title": "Your free simulations are over",
        "limit_msg": "You used your free simulations. Create the free "
                     "account to keep going — no card needed.",
        "limit_more": "The free account gives you 20 checks a month, "
                      "saves your products and keeps a close watch. "
                      "Alerts, many products and full history are on "
                      "the paid plans.",
        "cta_account": "Create a free account to save and track",
        "again": "Simulate another product",
        "busy": "Too many simulations in a row here. Wait a bit and "
                "try again, or create the free account to keep going "
                "with no waiting.",
        "money": "US$ {v}",
    },
}


def _sim_money(t, value):
    return t["money"].format(v=f"{value:,.2f}").replace(",", "X") \
        .replace(".", ",").replace("X", ".") if "R$" in t["money"] \
        else t["money"].format(v=f"{value:,.2f}")


def _sim_page(lang, remaining, result=None, notice=""):
    from app.simulator import EXAMPLES
    t = SIM_STRINGS[lang]
    path = "/simulator" if lang == "en" else "/simulador"
    signup = "/signup?lang=en" if lang == "en" else "/signup"
    parts = [f"<section class='hero'><h1>{t['h1']}</h1>"
             f"<p class='mut' style='font-size:19px'>{t['intro']}</p>"
             f"<p><span class='badge'>"
             + t["remaining"].format(n=max(remaining, 0),
                                     total=SIM_FREE_LIMIT)
             + "</span></p></section>"]
    if notice:
        parts.append(f"<p class='err'>{html.escape(notice)}</p>")
    if result is not None:
        source = t["source_gpt63"] if result["source"] == "gpt63" \
            else t["source_formula"]
        data_source = result.get("data_source", "estimate")
        ds_label = {"estimate": t["estimate_label"],
                    "cj_cost_estimate": t["cj_label"],
                    "user_adjusted": t["adjusted_label"],
                    "example": t["example_label"]}.get(
                        data_source, t["estimate_label"])
        name = result["data"].get("name") or ""
        risks = "".join(f"<li>{html.escape(r)}</li>"
                        for r in result["risks"])
        est_box = ""
        est = result.get("estimate") or {}
        if est.get("ranges") and data_source != "example":
            r = est["ranges"]
            note = t["cj_note"] if data_source == "cj_cost_estimate" \
                else t["estimate_note"]
            est_box = f"""
          <div class="est-box"><b>{t['estimate_title']}</b>
          <p class="mut" style="margin:8px 0">
          {t['est_cost']}: {_sim_money(t, r['cost'][0])} – {_sim_money(t, r['cost'][1])}<br>
          {t['est_price']}: {_sim_money(t, r['price'][0])} – {_sim_money(t, r['price'][1])}<br>
          {t['est_ship']}: {r['shipping_days'][0]} – {r['shipping_days'][1]} {t['days']}</p>
          <p class="mut" style="margin:0">{note}</p></div>"""
        parts.append(f"""
        <section class="sim-result">
          <p class="mut" style="margin:0">{t['score_label']} · {source} · {ds_label}
          {('· ' + html.escape(name)) if name else ''}</p>
          <div class="sim-score">{result['score']:.0f}<small> / 100</small></div>
          <div><span class="sim-verdict {result['tier']}">{html.escape(result['verdict'])}</span></div>
          <p class="mut" style="margin-bottom:2px">{t['invest']}</p>
          <div class="sim-money">{_sim_money(t, result['suggested'])}</div>
          <p class="mut">{t['invest_note']}</p>
          <h3>{t['why']}</h3><p>{html.escape(result['reason'])}</p>
          <h3>{t['risks']}</h3><ul>{risks}</ul>
          {est_box}
          <p class="cta-row"><a class="btn" href="{signup}">{t['cta_account']}</a>
          <a class="btn btn2" href="{path}">{t['again']}</a></p>
        </section>""")
    if remaining <= 0:
        parts.append(f"""
        <section class="card"><h2>{t['limit_title']}</h2>
        <p style="font-size:18px">{t['limit_msg']}</p>
        <p class="mut">{t['limit_more']}</p>
        <p><a class="btn" href="{signup}">{t['cta_account']}</a></p>
        </section>""")
        return page(t["title"], "".join(parts), lang)
    examples = ""
    for key, ex in EXAMPLES.items():
        label = ex["name_en"] if lang == "en" else ex["name_pt"]
        examples += f"""
        <form method="post" action="{path}">
          <input type="hidden" name="example" value="{key}">
          <button class="btn btn2 sim-example" type="submit">
          <b>{html.escape(label)}</b>{t['see']} →</button>
        </form>"""
    parts.append(f"<h2>{t['examples']}</h2>"
                 f"<div class='sim-examples'>{examples}</div>")
    chips = "".join(
        f"<label><input type='radio' name='budget_chip' value='{v}'"
        f"{' checked' if v == 100 else ''}>"
        f"{_sim_money(t, v)}</label>" for v in (50, 100, 300))
    parts.append(f"""
    <h2>{t['or_yours']}</h2>
    <form method="post" action="{path}" class="card">
      <label>{t['name']}<input name="name" maxlength="300" required
        placeholder="{t['name_ph']}"></label>
      <p style="margin:6px 0 0"><b>{t['budget_q']}</b></p>
      <div class="budget-chips">{chips}</div>
      <label>{t['budget_other']}<input name="budget" type="number"
        step="0.01" min="0" placeholder="100"></label>
      <details class="adjust"><summary>{t['adjust']}</summary>
        <p class="mut">{t['adjust_note']}</p>
        <div class="sim-form">
        <label>{t['price']}<input name="price" type="number" step="0.01" min="0"></label>
        <label>{t['cost']}<input name="cost" type="number" step="0.01" min="0"></label>
        <label>{t['searches']}<input name="search_volume" type="number" min="0"></label>
        <label>{t['trend']}<input name="trend_velocity" type="number" min="0" max="100"></label>
        <label>{t['crowded']}<input name="saturation" type="number" min="0" max="100"></label>
        <label>{t['shipping']}<input name="shipping_days" type="number" min="1" max="120"></label>
        </div>
      </details>
      <button class="btn" type="submit">{t['run']}</button>
    </form>""")
    return page(t["title"], "".join(parts), lang)


@app.get("/simulador", response_class=HTMLResponse)
def simulator_pt(request: Request, lang: str = "pt"):
    lang = "en" if lang == "en" else "pt"
    remaining = SIM_FREE_LIMIT - _sim_used(request)
    return _sim_page(lang, remaining)


@app.get("/simulator", response_class=HTMLResponse)
def simulator_en(request: Request, lang: str = "en"):
    lang = "pt" if lang == "pt" else "en"
    remaining = SIM_FREE_LIMIT - _sim_used(request)
    return _sim_page(lang, remaining)


@app.post("/simulador", response_class=HTMLResponse)
@app.post("/simulator", response_class=HTMLResponse)
def simulator_run(request: Request, example: str = Form(""),
                  name: str = Form(""), budget: str = Form(""),
                  budget_chip: str = Form("100"),
                  price: str = Form(""), cost: str = Form(""),
                  search_volume: str = Form(""),
                  trend_velocity: str = Form(""),
                  saturation: str = Form(""),
                  shipping_days: str = Form("")):
    lang = "en" if request.url.path.startswith("/simulator") else "pt"
    t = SIM_STRINGS[lang]
    logged = current_user(request) is not None
    used = _sim_used(request)
    if not logged and used >= SIM_FREE_LIMIT:
        return _sim_page(lang, 0)
    if _sim_ip_hourly(request) >= SIM_IP_HOURLY_CAP:
        return _sim_page(lang, max(SIM_FREE_LIMIT - used, 0),
                         notice=t["busy"])
    from app.simulator import EXAMPLES, estimate_and_run, run_simulation
    if example in EXAMPLES:
        ex = dict(EXAMPLES[example])
        ex["name"] = ex["name_en"] if lang == "en" else ex["name_pt"]
        result = run_simulation(ex, lang=lang)
        result["data_source"] = "example"
    else:
        # Só nome/link + quanto pode investir. O resto o sistema
        # busca/estima; ajuste manual só se o visitante preencher.
        try:
            budget_value = float(budget) if str(budget).strip() \
                else float(budget_chip or 100)
        except ValueError:
            budget_value = 100.0
        overrides = {"price": price, "cost": cost,
                     "search_volume": search_volume,
                     "trend_velocity": trend_velocity,
                     "saturation": saturation,
                     "shipping_days": shipping_days}
        result = estimate_and_run(name, budget=budget_value, lang=lang,
                                  overrides=overrides)
    if logged:
        return _sim_page(lang, SIM_FREE_LIMIT, result=result)
    used_after = _sim_record(request)
    remaining = max(SIM_FREE_LIMIT - used_after, 0)
    response = _sim_page(lang, remaining, result=result)
    response.set_cookie(
        "dc_sim_used", str(used_after), max_age=24 * 3600,
        httponly=True, samesite="lax",
        secure=os.getenv("DROPCRUNER_SECURE_COOKIE", "0") == "1")
    return response


@app.get("/pricing", response_class=HTMLResponse)
def pricing(lang: str = "pt"):
    title = "Plans" if lang == "en" else "Planos"
    note = (
        "Same quality on every plan — quantity changes. Paid plans unlock only after payment is confirmed."
        if lang == "en" else
        "Mesma qualidade em todos os planos — muda a quantidade. Plano pago só libera após pagamento confirmado."
    )
    return page(title, f"<h1>{title}</h1><p class='mut'>{note}</p>{plan_cards(lang)}", lang)


@app.get("/terms", response_class=HTMLResponse)
def terms():
    return page("Termos", """<h1>Termos de uso (beta)</h1>
    <p class="mut">O DropCruner é uma ferramenta de automação, análise e gestão de risco
    para lojas de dropshipping. Não prometemos lucro, vendas ou retorno financeiro.
    O cliente é responsável pela loja, pelos produtos, impostos, atendimento ao
    consumidor final e pelo cumprimento das políticas das plataformas e fornecedores.
    Planos pagos liberam após confirmação de pagamento pelo provedor. Cancelamento
    encerra a renovação; o acesso segue até o fim do período pago.</p>""")


@app.get("/privacy", response_class=HTMLResponse)
def privacy():
    return page("Privacidade", f"""<h1>Privacidade (LGPD)</h1>
    <p class="mut">Coletamos e-mail, nome e dados operacionais da sua loja apenas para
    operar o serviço. Credenciais de loja são guardadas criptografadas e nunca
    compartilhadas. Você pode pedir exportação ou exclusão dos seus dados pelo
    suporte: <a href="mailto:{SUPPORT_EMAIL}">{SUPPORT_EMAIL}</a>.</p>""")


# ---------------------------------------------------------------- conta
def password_field(autocomplete: str, minlength: bool = False) -> str:
    ml = f' minlength="{MIN_PASSWORD_LEN}"' if minlength else ""
    hint = (f'<span class="mut" style="font-size:13px">Mínimo de '
            f'{MIN_PASSWORD_LEN} caracteres.</span>') if minlength else ""
    return (f'<label>Senha<span class="pw-wrap">'
            f'<input name="password" type="password" required{ml} '
            f'autocomplete="{autocomplete}">'
            f'<button type="button" class="pw-toggle" '
            f'aria-label="Mostrar senha">Mostrar</button></span>{hint}</label>')


def _redirect_error(path: str, message: str, **params: str) -> RedirectResponse:
    qs = "&".join(f"{k}={quote_plus(v)}" for k, v in params.items() if v)
    url = f"{path}?error={quote_plus(message)}"
    if qs:
        url += "&" + qs
    return RedirectResponse(url, status_code=303)


def auth_shell(title: str, subtitle: str, inner: str) -> str:
    """Moldura premium das telas de conta: selo GPT-6.3 + card central."""
    return f"""
    <section class="auth-wrap">
      <div class="auth-head">
        <span class="auth-badge">Powered by GPT-6.3</span>
        <h1>{html.escape(title)}</h1>
        <p>{html.escape(subtitle)}</p>
      </div>
      {inner}
    </section>"""


def send_password_reset_email(email: str, token: str) -> bool:
    """Envia o link de redefinição SOMENTE se houver SMTP no ambiente.

    Variáveis: DROPCRUNER_SMTP_HOST, DROPCRUNER_SMTP_PORT (587),
    DROPCRUNER_SMTP_USER, DROPCRUNER_SMTP_PASSWORD, DROPCRUNER_SMTP_FROM,
    DROPCRUNER_BASE_URL. Sem SMTP, retorna False e o token fica registrado
    (hash) no banco para o suporte — nunca inventamos credencial nem
    registramos o token em claro em log.
    """
    host = os.getenv("DROPCRUNER_SMTP_HOST", "")
    if not host:
        log.warning("reset de senha solicitado sem SMTP configurado; "
                    "token registrado no banco para suporte")
        return False
    base = os.getenv("DROPCRUNER_BASE_URL",
                     "https://dropcruner.lamayoai.com").rstrip("/")
    msg = EmailMessage()
    msg["Subject"] = "DropCruner — redefinir sua senha"
    msg["From"] = os.getenv("DROPCRUNER_SMTP_FROM", SUPPORT_EMAIL)
    msg["To"] = email
    msg.set_content(
        "Você pediu para redefinir sua senha do DropCruner.\n\n"
        f"Abra este link em até {RESET_TOKEN_TTL_HOURS} hora:\n"
        f"{base}/reset?token={token}\n\n"
        "Se não foi você, ignore este e-mail; sua senha continua a mesma.\n"
    )
    try:
        port = int(os.getenv("DROPCRUNER_SMTP_PORT", "587"))
        with smtplib.SMTP(host, port, timeout=15) as smtp:
            smtp.starttls()
            user = os.getenv("DROPCRUNER_SMTP_USER", "")
            if user:
                smtp.login(user, os.getenv("DROPCRUNER_SMTP_PASSWORD", ""))
            smtp.send_message(msg)
        return True
    except Exception:
        log.exception("falha ao enviar e-mail de reset de senha")
        return False


@app.get("/signup", response_class=HTMLResponse)
def signup_form(plan: str = "free", lang: str = "pt", error: str = "",
                email: str = "", name: str = ""):
    err = f'<p class="err">{html.escape(error)}</p>' if error else ""
    inner = f"""
    {err}
    <form method="post" action="/signup" class="card auth-card">
      <label>Nome<input name="name" autocomplete="name"
        value="{html.escape(name)}"></label>
      <label>E-mail<input name="email" type="email" required
        autocomplete="username" value="{html.escape(email)}"></label>
      {password_field("new-password", minlength=True)}
      <p class="field-hint">Crie uma senha só pro DropCruner — não use a
      senha de outro site.</p>
      <input type="hidden" name="plan" value="{html.escape(plan)}">
      <input type="hidden" name="lang" value="{html.escape(lang)}">
      <button class="btn" type="submit">Criar conta grátis</button>
      <p class="auth-alt">Já tem conta?
        <a href="/login?email={quote_plus(email)}">Entrar</a></p>
    </form>"""
    return page("Criar conta", auth_shell(
        "Criar conta grátis",
        "Sem cartão. Você aprova cada passo.", inner), lang)


@app.post("/signup")
def signup(name: str = Form(""), email: str = Form(...),
           password: str = Form(...), plan: str = Form("free"),
           lang: str = Form("pt")):
    email = email.strip().lower()
    keep = {"email": email, "name": name.strip(), "plan": plan, "lang": lang}
    if "@" not in email or "." not in email.rsplit("@", 1)[-1]:
        return _redirect_error(
            "/signup", "Informe um e-mail válido para criar a conta.", **keep)
    if len(password) < MIN_PASSWORD_LEN:
        return _redirect_error(
            "/signup",
            f"A senha precisa ter pelo menos {MIN_PASSWORD_LEN} caracteres.",
            **keep)
    admin_email = os.getenv("DROPCRUNER_ADMIN_EMAIL", "").strip().lower()
    is_admin = 1 if admin_email and email == admin_email else 0
    # Conta nasce Free; plano pago só ativa após pagamento confirmado.
    try:
        with db.conn() as c:
            cur = c.execute(
                "INSERT INTO users (email, name, password_hash, plan, is_admin, lang, created_at)"
                " VALUES (?,?,?,?,?,?,?)",
                (email, name.strip(), hash_password(password), "free",
                 is_admin, lang if lang in ("pt", "en") else "pt", db.now_iso()),
            )
            user_id = cur.lastrowid
    except sqlite3.IntegrityError:
        # Só duplicidade de e-mail cai aqui; nunca mascarar outro erro.
        return _redirect_error(
            "/login",
            "Essa conta já existe. Entre com sua senha do DropCruner "
            "(não é a senha de outro site) ou toque em "
            "“Esqueci minha senha”.",
            email=email, state="exists")
    except Exception:
        log.exception("erro interno no cadastro")
        return _redirect_error(
            "/signup",
            "Erro temporário ao criar sua conta. Tente de novo em "
            "instantes; se persistir, fale com o suporte.", **keep)
    resp = start_session(user_id)
    if plan in PLANS and plan != "free":
        resp.headers["location"] = f"/billing/checkout?plan={plan}"
    return resp


@app.get("/login", response_class=HTMLResponse)
def login_form(error: str = "", msg: str = "", email: str = "",
               state: str = ""):
    actions = ""
    if state in ("wrong_password", "exists"):
        actions = f"""
        <div class="auth-actions">
          <a class="btn btn2" href="/forgot?email={quote_plus(email)}">
            Esqueci minha senha</a>
        </div>"""
    elif state == "no_account":
        actions = f"""
        <div class="auth-actions">
          <a class="btn" href="/signup?email={quote_plus(email)}">
            Criar conta grátis</a>
        </div>"""
    err = (f'<div class="err"><b>{html.escape(error)}</b>{actions}</div>'
           if error else "")
    ok = f'<p class="ok">{html.escape(msg)}</p>' if msg else ""
    inner = f"""
    {err}{ok}
    <form method="post" action="/login" class="card auth-card">
      <label>E-mail<input name="email" type="email" required
        autocomplete="username" value="{html.escape(email)}"></label>
      {password_field("current-password")}
      <p class="field-hint">Use a senha que você criou no DropCruner —
      não a senha de outro site. Toque em Mostrar pra conferir.</p>
      <button class="btn" type="submit">Entrar</button>
      <p class="auth-alt"><a href="/forgot?email={quote_plus(email)}">
        Esqueci minha senha</a></p>
      <p class="auth-alt">Sem conta?
        <a href="/signup?email={quote_plus(email)}">Começar grátis</a></p>
    </form>"""
    return page("Entrar", auth_shell(
        "Entrar", "Que bom te ver de novo.", inner))


@app.post("/login")
def login(email: str = Form(...), password: str = Form(...)):
    email = email.strip().lower()
    with db.conn() as c:
        row = c.execute("SELECT * FROM users WHERE email=?",
                        (email,)).fetchone()
    if not row:
        return _redirect_error(
            "/login",
            "Não achamos conta com esse e-mail. Confira se digitou "
            "certo ou crie sua conta grátis.",
            email=email, state="no_account")
    if not verify_password(password, row["password_hash"]):
        return _redirect_error(
            "/login",
            "Essa conta existe, mas a senha não confere. Confira a "
            "senha do DropCruner (não a de outro site) ou toque em "
            "“Esqueci minha senha”.",
            email=email, state="wrong_password")
    return start_session(row["id"])


@app.api_route("/logout", methods=["GET", "POST"])
def logout(request: Request):
    token = request.cookies.get("dc_session", "")
    with db.conn() as c:
        c.execute("DELETE FROM sessions WHERE token_hash=?", (token_hash(token),))
    resp = RedirectResponse("/", status_code=303)
    resp.delete_cookie("dc_session")
    return resp


def password_reset_email_configured() -> bool:
    return bool(os.getenv("DROPCRUNER_SMTP_HOST", ""))


@app.get("/forgot", response_class=HTMLResponse)
def forgot_form(msg: str = "", error: str = "", email: str = ""):
    ok = f'<p class="ok">{html.escape(msg)}</p>' if msg else ""
    err = f'<p class="err">{html.escape(error)}</p>' if error else ""
    notice = "" if password_reset_email_configured() else f"""
      <p class="field-hint">Aviso honesto: o envio automático de e-mail
      ainda não está ligado. Se o link não chegar, fale com o suporte em
      <a href="mailto:{SUPPORT_EMAIL}">{SUPPORT_EMAIL}</a> que a gente
      resolve sua senha com você.</p>"""
    inner = f"""
    {ok}{err}
    <form method="post" action="/forgot" class="card auth-card">
      <label>E-mail da conta<input name="email" type="email" required
        autocomplete="username" value="{html.escape(email)}"></label>
      <button class="btn" type="submit">Enviar link de redefinição</button>
      {notice}
      <p class="auth-alt">Lembrou?
        <a href="/login?email={quote_plus(email)}">Entrar</a></p>
    </form>"""
    return page("Recuperar senha", auth_shell(
        "Esqueci minha senha",
        "A gente te ajuda a voltar pra sua conta.", inner))


@app.post("/forgot")
def forgot(email: str = Form(...)):
    email = email.strip().lower()
    with db.conn() as c:
        row = c.execute("SELECT id FROM users WHERE email=?",
                        (email,)).fetchone()
        token = None
        if row:
            token = new_session_token()
            expires = (datetime.now(timezone.utc)
                       + timedelta(hours=RESET_TOKEN_TTL_HOURS)).isoformat()
            c.execute(
                "UPDATE password_resets SET used_at=? "
                "WHERE user_id=? AND used_at IS NULL",
                (db.now_iso(), row["id"]))
            c.execute(
                "INSERT INTO password_resets"
                " (token_hash, user_id, created_at, expires_at)"
                " VALUES (?,?,?,?)",
                (token_hash(token), row["id"], db.now_iso(), expires))
    if not row:
        return _redirect_error(
            "/forgot",
            "Não achamos conta com esse e-mail. Confira se digitou "
            "certo ou crie sua conta grátis.",
            email=email)
    if send_password_reset_email(email, token):
        return RedirectResponse(
            "/forgot?email=" + quote_plus(email) + "&msg=" + quote_plus(
                "Enviamos um link para redefinir sua senha. Confira sua "
                "caixa de entrada e o spam."),
            status_code=303)
    return _redirect_error(
        "/forgot",
        "Sua conta existe, mas o envio de e-mail ainda não está ligado, "
        f"então o link não saiu. Fale com o suporte em {SUPPORT_EMAIL} "
        "que a gente resolve sua senha com você.",
        email=email)


@app.get("/reset", response_class=HTMLResponse)
def reset_form(token: str = "", error: str = ""):
    err = f'<p class="err">{html.escape(error)}</p>' if error else ""
    inner = f"""
    {err}
    <form method="post" action="/reset" class="card auth-card">
      <input type="hidden" name="token" value="{html.escape(token)}">
      {password_field("new-password", minlength=True)}
      <button class="btn" type="submit">Salvar nova senha</button>
      <p class="auth-alt">Link vencido? <a href="/forgot">Pedir outro</a></p>
    </form>"""
    return page("Nova senha", auth_shell(
        "Definir nova senha", "Escolha uma senha só pro DropCruner.", inner))


@app.post("/reset")
def reset(token: str = Form(...), password: str = Form(...)):
    if len(password) < MIN_PASSWORD_LEN:
        return RedirectResponse(
            f"/reset?token={quote_plus(token)}&error=" + quote_plus(
                f"A senha precisa ter pelo menos {MIN_PASSWORD_LEN} "
                "caracteres."),
            status_code=303)
    with db.conn() as c:
        row = c.execute(
            "SELECT user_id FROM password_resets WHERE token_hash=? "
            "AND used_at IS NULL AND expires_at>?",
            (token_hash(token), db.now_iso())).fetchone()
        if not row:
            return RedirectResponse(
                "/reset?error=" + quote_plus(
                    "Link inválido ou vencido. Peça um novo em "
                    "“Esqueci minha senha”."),
                status_code=303)
        c.execute("UPDATE users SET password_hash=? WHERE id=?",
                  (hash_password(password), row["user_id"]))
        c.execute("UPDATE password_resets SET used_at=? WHERE token_hash=?",
                  (db.now_iso(), token_hash(token)))
        # Trocar a senha derruba sessões antigas.
        c.execute("DELETE FROM sessions WHERE user_id=?", (row["user_id"],))
    return RedirectResponse(
        "/login?msg=" + quote_plus(
            "Senha redefinida. Entre com a nova senha."),
        status_code=303)


# ---------------------------------------------------------------- dashboard
# Área logada em linguagem simples (sem PAS/P&L/agentes na tela):
# "nota do produto", "lucro e prejuízo", "verificações automáticas".
DASH_STRINGS = {
    "pt": {
        "hello": "Olá", "plan": "Plano",
        "checks_month": "Análises de produto no mês",
        "change_plan": "Mudar de plano", "logout": "Sair",
        "analyze_title": "Analisar produto",
        "analyze_note": "Digite só o nome do produto (ou cole o link) "
                        "e quanto pode investir. O resto a gente "
                        "busca e estima pra você.",
        "product": "Nome do produto ou cole o link",
        "product_ph": "Ex.: massageador elétrico portátil",
        "budget_q": "Quanto você pode investir, no máximo?",
        "budget_other": "Outro valor (opcional)",
        "adjust": "Quero ajustar os números",
        "adjust_note": "Só se você já souber. Deixe vazio que a "
                       "gente estima pra você.",
        "estimate_label": "estimativa pra você testar",
        "cj_label": "custo do fornecedor CJ + estimativa do resto",
        "adjusted_label": "números ajustados por você",
        "searches": "Buscas por mês",
        "trend": "Interesse pelo produto (0 a 100)",
        "cost": "Custo no fornecedor", "price": "Preço de venda",
        "crowded": "Quanta gente já vende isso (0 a 100)",
        "shipping": "Prazo de entrega (dias)",
        "budget": "Quanto você pode investir nesse produto, no máximo",
        "brain_month": "Análises GPT-6.3 no mês",
        "source_gpt63": "análise GPT-6.3",
        "source_formula": "nota calculada",
        "suggested": "Investimento sugerido",
        "analyze_btn": "Ver a nota do produto",
        "store_title": "Conectar loja Shopify",
        "store_domain": "Endereço da loja",
        "store_key": "Chave de acesso da loja",
        "connect": "Conectar",
        "store_note": "Chave guardada com segurança, nunca exibida.",
        "no_store": "Nenhuma loja conectada ainda. Conecte sua loja acima pra acompanhar tudo num lugar só.",
        "money_title": "Lucro e prejuízo",
        "no_money": "Nenhuma venda registrada ainda. Quando vender, lucro e prejuízo aparecem aqui.",
        "money_line": "Entrou <b>${net:.2f}</b> · Saiu <b>${costs:.2f}</b>"
                      " · Resultado <b>${profit:.2f}</b>"
                      " ({n} movimentações)",
        "candidates": "Produtos que você analisou",
        "col_product": "Produto", "col_score": "Nota do produto",
        "col_verdict": "O que fazer", "col_status": "Situação",
        "no_candidates": "Nenhum produto ainda. Analise o primeiro acima.",
        "order_btn": "Pedir no fornecedor",
        "orders": "Pedidos no fornecedor",
        "col_order": "Pedido", "col_supplier": "Fornecedor",
        "col_items": "Itens", "confirm_buy": "Confirmar compra",
        "no_orders": "Nenhum pedido ainda.",
        "orders_note": "O sistema prepara o pedido; a compra só acontece"
                       " quando você confirma.",
        "auto_checks": "Verificações automáticas",
        "cycles": {"manual": "quando você pedir", "daily": "todo dia",
                   "6h": "a cada 6 horas", "continuous": "o tempo todo"},
        "verdicts": {"aggressive": "Aposta mais forte", "test": "Testa",
                     "discard": "Descarta"},
        "statuses": {"candidate": "Analisado", "draft": "Aguardando você",
                     "sending": "Enviando", "sent": "Enviado ao fornecedor",
                     "confirmed": "Confirmado pelo fornecedor",
                     "error": "Não foi enviado — tente de novo",
                     "shipped": "A caminho", "delivered": "Entregue",
                     "cancelled": "Cancelado", "connected": "Conectada"},
        "retry_buy": "Tentar enviar de novo", "refresh": "Atualizar",
        "tracking": "Rastreio", "real_cost": "Custo real",
        "supplier_not_connected": "Fornecedor ainda não conectado nesta "
            "conta: o pedido fica guardado e nada é comprado até conectar.",
        "fill_order": "Complete os dados da entrega e confirme. O pedido "
            "só vai ao fornecedor quando você confirmar; o pagamento lá "
            "é um passo separado.",
        "ideas_title": "1. Acha produto pra você",
        "ideas_note": "Ideias prontas pra testar com 1 clique, ou "
            "analise pelo nome no cartão ao lado.",
        "idea_btn": "Analisar esta ideia",
        "split_title": "3. Diz quanto investir em cada produto",
        "split_note": "Informe quanto você tem pra investir e a gente "
            "divide entre os produtos que você analisou, pela nota. "
            "Produto pra descartar recebe zero.",
        "split_total": "Quanto você tem pra investir no total?",
        "split_btn": "Dividir meu orçamento",
        "split_empty": "Analise pelo menos um produto acima pra ver a "
            "divisão aqui.",
        "split_none": "Nenhum produto analisado merece investimento "
            "agora. Guarde seu orçamento e teste outra ideia.",
        "alerts_title": "4. Vigia e avisa pra parar",
        "alerts_note": "Registre venda e custo de cada produto. Se "
            "der prejuízo, gastar sem vender ou parar de vender, a "
            "gente avisa aqui.",
        "no_alerts": "Nenhum aviso agora. Registre vendas e custos "
            "nos produtos abaixo pra gente vigiar pra você.",
        "record_sale": "Registrar venda", "record_cost": "Registrar custo",
        "amount": "Valor", "record_btn": "Registrar",
    },
    "en": {
        "hello": "Hello", "plan": "Plan",
        "checks_month": "Product checks this month",
        "change_plan": "Change plan", "logout": "Log out",
        "analyze_title": "Check a product",
        "analyze_note": "Type just the product name (or paste the "
                        "link) and how much you can invest. We look "
                        "up and estimate the rest for you.",
        "product": "Product name or paste the link",
        "product_ph": "E.g. portable electric massager",
        "budget_q": "How much can you invest at most?",
        "budget_other": "Another amount (optional)",
        "adjust": "I want to adjust the numbers",
        "adjust_note": "Only if you already know them. Leave blank "
                       "and we estimate for you.",
        "estimate_label": "estimate for you to test",
        "cj_label": "CJ supplier cost + estimate for the rest",
        "adjusted_label": "numbers adjusted by you",
        "searches": "Searches per month",
        "trend": "Interest in this product (0 to 100)",
        "cost": "Supplier cost", "price": "Selling price",
        "crowded": "How many already sell this (0 to 100)",
        "shipping": "Delivery time (days)",
        "budget": "Most you can invest in this product",
        "brain_month": "GPT-6.3 checks this month",
        "source_gpt63": "GPT-6.3 analysis",
        "source_formula": "calculated score",
        "suggested": "Suggested investment",
        "analyze_btn": "See the product score",
        "store_title": "Connect your Shopify store",
        "store_domain": "Store address",
        "store_key": "Store access key",
        "connect": "Connect",
        "store_note": "Key stored safely, never shown.",
        "no_store": "No store connected yet. Connect your store above to track everything in one place.",
        "money_title": "Profit and loss",
        "no_money": "No sales recorded yet. When you sell, profit and loss show up here.",
        "money_line": "In <b>${net:.2f}</b> · Out <b>${costs:.2f}</b>"
                      " · Result <b>${profit:.2f}</b> ({n} movements)",
        "candidates": "Products you checked",
        "col_product": "Product", "col_score": "Product score",
        "col_verdict": "What to do", "col_status": "Status",
        "no_candidates": "No products yet. Check your first one above.",
        "order_btn": "Order from supplier",
        "orders": "Supplier orders",
        "col_order": "Order", "col_supplier": "Supplier",
        "col_items": "Items", "confirm_buy": "Confirm purchase",
        "no_orders": "No orders yet.",
        "orders_note": "The system prepares the order; the purchase only"
                       " happens when you confirm.",
        "auto_checks": "Automatic checks",
        "cycles": {"manual": "when you ask", "daily": "every day",
                   "6h": "every 6 hours", "continuous": "all the time"},
        "verdicts": {"aggressive": "Go stronger", "test": "Test it",
                     "discard": "Skip it"},
        "statuses": {"candidate": "Checked", "draft": "Waiting for you",
                     "sending": "Sending", "sent": "Sent to supplier",
                     "confirmed": "Confirmed by supplier",
                     "error": "Not sent — try again",
                     "shipped": "On its way", "delivered": "Delivered",
                     "cancelled": "Cancelled", "connected": "Connected"},
        "retry_buy": "Try sending again", "refresh": "Refresh",
        "tracking": "Tracking", "real_cost": "Real cost",
        "supplier_not_connected": "Supplier not connected on this "
            "account yet: the order stays saved and nothing is bought "
            "until it is connected.",
        "fill_order": "Fill in the delivery details and confirm. The "
            "order only goes to the supplier when you confirm; paying "
            "there is a separate step.",
        "ideas_title": "1. Finds products for you",
        "ideas_note": "Ready-made ideas to test in 1 click, or check "
            "by name in the card beside this one.",
        "idea_btn": "Check this idea",
        "split_title": "3. Says how much to invest in each product",
        "split_note": "Tell us how much you have to invest and we "
            "split it across the products you checked, by score. "
            "Products to skip get zero.",
        "split_total": "How much do you have to invest in total?",
        "split_btn": "Split my budget",
        "split_empty": "Check at least one product above to see the "
            "split here.",
        "split_none": "No checked product deserves investment right "
            "now. Keep your budget and test another idea.",
        "alerts_title": "4. Watches and warns you to stop",
        "alerts_note": "Record each product's sales and costs. If it "
            "loses money, spends without selling, or stops selling, "
            "we warn you here.",
        "no_alerts": "No warnings right now. Record sales and costs "
            "on the products below so we can watch for you.",
        "record_sale": "Record a sale", "record_cost": "Record a cost",
        "amount": "Amount", "record_btn": "Record",
    },
}


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request, msg: str = "", budget_total: str = ""):
    user, redirect = require_user(request)
    if redirect:
        return redirect
    lang = user.get("lang") if user.get("lang") in DASH_STRINGS else "pt"
    t = DASH_STRINGS[lang]
    plan = plan_of(user)
    used = db.usage_count(user["id"], "pas_analysis")
    brain_used = db.usage_count(user["id"], "brain_call")
    with db.conn() as c:
        candidates = [dict(r) for r in c.execute(
            "SELECT * FROM candidates WHERE user_id=? ORDER BY pas_score DESC, id DESC LIMIT 50",
            (user["id"],))]
        stores = [dict(r) for r in c.execute(
            "SELECT id, platform, domain, status FROM stores WHERE user_id=?",
            (user["id"],))]
        orders = [dict(r) for r in c.execute(
            "SELECT * FROM purchase_orders WHERE user_id=? ORDER BY id DESC LIMIT 20",
            (user["id"],))]

    money_html = f"<p class='mut'>{t['no_money']}</p>"
    with db.conn() as c:
        mv = c.execute(
            "SELECT COALESCE(SUM(CASE WHEN amount>0 THEN amount END),0) AS inn,"
            " COALESCE(SUM(CASE WHEN amount<0 THEN -amount END),0) AS outt,"
            " COUNT(*) AS n FROM money_movements WHERE user_id=?",
            (user["id"],)).fetchone()
    if mv["n"]:
        money_html = "<p>" + t["money_line"].format(
            net=mv["inn"], costs=mv["outt"],
            profit=mv["inn"] - mv["outt"], n=mv["n"]) + "</p>"

    def status_label(s):
        return html.escape(t["statuses"].get(s, s or "-"))

    def cand_detail(c):
        source = t["source_gpt63"] if c.get("score_source") == "gpt63" \
            else t["source_formula"]
        bits = [f"<span class='mut'>{html.escape(source)}</span>"]
        if c.get("suggested_investment") is not None:
            bits.append(f"{t['suggested']}: "
                        f"${c['suggested_investment']:.2f}")
        if c.get("decision_reason"):
            bits.append(html.escape(c["decision_reason"]))
        return "<br>".join(bits)

    cand_rows = "".join(
        f"<tr><td>{html.escape(c['name'])}<br>{cand_detail(c)}</td>"
        f"<td>{c['pas_score'] or 0:.1f}</td>"
        f"<td><span class='badge'>{html.escape(t['verdicts'].get(c['tier'], c['tier'] or '-'))}</span></td>"
        f"<td>{status_label(c['status'])}</td>"
        f"<td><form method='post' action='/orders/cj/draft'>"
        f"<input type='hidden' name='candidate_id' value='{c['id']}'>"
        f"<button class='btn btn2' type='submit'>{t['order_btn']}</button></form>"
        f"<details><summary>{t['record_sale']} / {t['record_cost']}</summary>"
        f"<form method='post' action='/money/record'>"
        f"<input type='hidden' name='candidate_id' value='{c['id']}'>"
        f"<label>{t['amount']}<input name='amount' type='number' "
        f"step='0.01' min='0.01' required></label>"
        f"<button class='btn btn2' name='kind' value='sale' "
        f"type='submit'>{t['record_sale']}</button> "
        f"<button class='btn btn2' name='kind' value='cost' "
        f"type='submit'>{t['record_cost']}</button></form></details></td></tr>"
        for c in candidates
    ) or f"<tr><td colspan='5' class='mut'>{t['no_candidates']}</td></tr>"

    store_rows = "".join(
        f"<tr><td>{html.escape(s['platform'])}</td><td>{html.escape(s['domain'])}</td>"
        f"<td>{status_label(s['status'])}</td></tr>" for s in stores
    ) or f"<tr><td colspan='3' class='mut'>{t['no_store']}</td></tr>"

    from app import cj as cj_mod
    cj_connected = cj_mod.configured()

    def order_cell(o):
        bits = [status_label(o["status"])]
        if o.get("actual_cost") is not None:
            bits.append(f"{t['real_cost']}: ${o['actual_cost']:.2f}")
        if o.get("tracking_number"):
            link = o.get("tracking_url") or ""
            bits.append(f"{t['tracking']}: " + (
                f"<a href='{html.escape(link)}'>{html.escape(o['tracking_number'])}</a>"
                if link else html.escape(o["tracking_number"])))
        if o.get("error_message"):
            bits.append(html.escape(o["error_message"]))
        return "<br>".join(bits)

    def order_action(o):
        if o["status"] in ("draft", "error"):
            if not cj_connected:
                return f"<span class='mut'>{t['supplier_not_connected']}</span>"
            v = lambda k: html.escape(str(o.get(k) or ""))
            btn = t["confirm_buy"] if o["status"] == "draft" else t["retry_buy"]
            return (
                f"<details><summary>{btn}</summary>"
                f"<p class='mut'>{t['fill_order']}</p>"
                f"<form method='post' action='/orders/{o['id']}/confirm'>"
                f"<input name='variant_id' placeholder='Variante CJ (vid)' value='{v('variant_id')}'>"
                f"<input name='sku' placeholder='SKU' value='{v('sku')}'>"
                f"<input name='customer_name' placeholder='Nome do cliente' required value='{v('customer_name')}'>"
                f"<input name='customer_email' placeholder='E-mail do cliente' value='{v('customer_email')}'>"
                f"<input name='phone' placeholder='Telefone' required value='{v('phone')}'>"
                f"<input name='country_code' placeholder='País (BR)' required value='{v('country_code')}'>"
                f"<input name='country' placeholder='País por extenso' required value='{v('country')}'>"
                f"<input name='province' placeholder='Estado' required value='{v('province')}'>"
                f"<input name='city' placeholder='Cidade' required value='{v('city')}'>"
                f"<input name='address' placeholder='Endereço' required value='{v('address')}'>"
                f"<input name='address2' placeholder='Complemento' value='{v('address2')}'>"
                f"<input name='zip' placeholder='CEP' required value='{v('zip')}'>"
                f"<input name='logistic_name' placeholder='Forma de envio CJ' required value='{v('logistic_name')}'>"
                f"<input name='from_country_code' placeholder='Sai de (CN)' value='{v('from_country_code') or 'CN'}'>"
                f"<button class='btn' type='submit'>{btn}</button></form></details>")
        if o.get("external_id"):
            return (f"<form method='post' action='/orders/{o['id']}/refresh'>"
                    f"<button class='btn btn2' type='submit'>{t['refresh']}</button></form>")
        return ""

    order_rows = "".join(
        f"<tr><td>#{o['id']}</td><td>{html.escape(o['supplier'].upper())}</td>"
        f"<td>{o['quantity']} × ${o['unit_cost']:.2f}</td>"
        f"<td>{order_cell(o)}</td><td>{order_action(o)}</td></tr>"
        for o in orders
    ) or f"<tr><td colspan='5' class='mut'>{t['no_orders']}</td></tr>"

    # Fluxo prático: ideias prontas (1), divisão do orçamento (3)
    # e avisos a partir de venda/custo registrados (4). O passo 2
    # (nota + veredito + motivo) fica na tabela de produtos.
    from app.flow import build_alerts, split_budget
    from app.simulator import EXAMPLES as _EXAMPLES
    idea_rows = "".join(
        f"<tr><td>{html.escape(ex['name_pt'] if lang == 'pt' else ex['name_en'])}</td>"
        f"<td><form method='post' action='/candidates/example'>"
        f"<input type='hidden' name='example' value='{key}'>"
        f"<button class='btn btn2' type='submit'>{t['idea_btn']}</button>"
        f"</form></td></tr>"
        for key, ex in _EXAMPLES.items())
    try:
        split_total = float(budget_total) if str(budget_total).strip() \
            else 300.0
    except ValueError:
        split_total = 300.0
    split_rows_data = split_budget(candidates, split_total)
    if not candidates:
        split_html = f"<p class='mut'>{t['split_empty']}</p>"
    elif not any(r["amount"] > 0 for r in split_rows_data):
        split_html = f"<p class='mut'>{t['split_none']}</p>"
    else:
        split_html = "<table>" + "".join(
            f"<tr><td>{html.escape(r['name'])}</td>"
            f"<td>{r['score']:.1f}</td>"
            f"<td><span class='badge'>"
            f"{html.escape(t['verdicts'].get(r['tier'], r['tier']))}"
            f"</span></td><td><b>${r['amount']:.2f}</b></td></tr>"
            for r in split_rows_data) + "</table>"
    with db.conn() as c:
        movements = [dict(r) for r in c.execute(
            "SELECT candidate_id, amount, created_at FROM "
            "money_movements WHERE user_id=? AND candidate_id IS NOT NULL",
            (user["id"],))]
    alerts = build_alerts(candidates, movements, lang=lang)
    alerts_html = "".join(
        f"<p class='err'>{html.escape(a['message'])}</p>"
        for a in alerts) or f"<p class='mut'>{t['no_alerts']}</p>"
    flow_html = f"""
    <div class="grid" style="margin-top:20px">
      <div class="card"><h3>{t['ideas_title']}</h3>
      <p class="mut">{t['ideas_note']}</p><table>{idea_rows}</table></div>
      <div class="card"><h3>{t['split_title']}</h3>
      <p class="mut">{t['split_note']}</p>
      <form method="get" action="/dashboard">
        <label>{t['split_total']}<input name="budget_total" type="number"
        step="0.01" min="0" value="{split_total:.0f}"></label>
        <button class="btn" type="submit">{t['split_btn']}</button>
      </form>{split_html}</div>
      <div class="card"><h3>{t['alerts_title']}</h3>
      <p class="mut">{t['alerts_note']}</p>{alerts_html}</div>
    </div>
    """

    notice = f'<p class="ok">{html.escape(msg)}</p>' if msg else ""
    admin_link = ' · <a href="/admin">Admin</a>' if user.get("is_admin") else ""
    cycle = t["cycles"].get(plan["agent_cycles"], plan["agent_cycles"])
    body = f"""
    <h1>{t['hello']}, {html.escape(user.get('name') or user['email'])}</h1>{notice}
    <p>{t['plan']} <span class="badge">{plan['name']}</span> ·
    {t['checks_month']}: <b>{used}/{plan['pas_analyses_month']}</b> ·
    {t['brain_month']}: <b>{brain_used}/{plan['brain_calls_month']}</b> ·
    {t['auto_checks']}: <b>{cycle}</b> ·
    <a href="/pricing?lang={lang}">{t['change_plan']}</a>{admin_link}</p>
    <form method="post" action="/logout"><button class="btn btn2">{t['logout']}</button></form>

    <div class="grid" style="margin-top:20px">
      <div class="card"><h3>{t['analyze_title']}</h3>
      <p class="mut">{t['analyze_note']}</p>
      <form method="post" action="/analyze">
        <label>{t['product']}<input name="name" required maxlength="300" placeholder="{t['product_ph']}"></label>
        <p style="margin:6px 0 0"><b>{t['budget_q']}</b></p>
        <div class="budget-chips">
          <label><input type="radio" name="budget_chip" value="50">50</label>
          <label><input type="radio" name="budget_chip" value="100" checked>100</label>
          <label><input type="radio" name="budget_chip" value="300">300</label>
        </div>
        <label>{t['budget_other']}<input name="budget" type="number" step="0.01" min="0" placeholder="100"></label>
        <details class="adjust"><summary>{t['adjust']}</summary>
          <p class="mut">{t['adjust_note']}</p>
          <label>{t['price']}<input name="price" type="number" step="0.01" min="0"></label>
          <label>{t['cost']}<input name="cost" type="number" step="0.01" min="0"></label>
          <label>{t['searches']}<input name="search_volume" type="number" min="0"></label>
          <label>{t['trend']}<input name="trend_velocity" type="number" min="0" max="100"></label>
          <label>{t['crowded']}<input name="saturation" type="number" min="0" max="100"></label>
          <label>{t['shipping']}<input name="shipping_days" type="number" min="1" max="120"></label>
        </details>
        <button class="btn" type="submit">{t['analyze_btn']}</button>
      </form></div>

      <div class="card"><h3>{t['store_title']}</h3>
      <form method="post" action="/stores/connect">
        <label>{t['store_domain']}<input name="domain" required placeholder="minhaloja.myshopify.com"></label>
        <label>{t['store_key']}<input name="access_token" type="password" placeholder="shpat_..."></label>
        <button class="btn" type="submit">{t['connect']}</button>
        <p class="mut">{t['store_note']}</p>
      </form>
      <table>{store_rows}</table></div>

      <div class="card"><h3>{t['money_title']}</h3>{money_html}</div>
    </div>

    {flow_html}

    <h2>{t['candidates']}</h2>
    <div class="card"><table><tr><th>{t['col_product']}</th><th>{t['col_score']}</th><th>{t['col_verdict']}</th><th>{t['col_status']}</th><th></th></tr>
    {cand_rows}</table></div>

    <h2>{t['orders']}</h2>
    <div class="card"><table><tr><th>{t['col_order']}</th><th>{t['col_supplier']}</th><th>{t['col_items']}</th><th>{t['col_status']}</th><th></th></tr>
    {order_rows}</table>
    <p class="mut">{t['orders_note']}</p></div>
    """
    return page("Dashboard", body, lang)


@app.post("/analyze")
def analyze(request: Request, name: str = Form(...),
            budget: str = Form(""), budget_chip: str = Form("100"),
            search_volume: str = Form(""), trend_velocity: str = Form(""),
            cost: str = Form(""), price: str = Form(""),
            saturation: str = Form(""), shipping_days: str = Form("")):
    user, redirect = require_user(request)
    if redirect:
        return redirect
    plan = plan_of(user)
    lang = user.get("lang") if user.get("lang") in DASH_STRINGS else "pt"
    t = DASH_STRINGS[lang]
    used = db.usage_count(user["id"], "pas_analysis")
    if used >= plan["pas_analyses_month"]:
        return RedirectResponse(
            "/dashboard?msg=Quota+de+analises+do+plano+atingida.+Faca+upgrade+para+continuar.",
            status_code=303)
    with db.conn() as c:
        count = c.execute(
            "SELECT COUNT(*) AS n FROM candidates WHERE user_id=? AND status='candidate'",
            (user["id"],)).fetchone()["n"]
    if count >= plan["active_products"]:
        return RedirectResponse(
            "/dashboard?msg=Limite+de+produtos+ativos+do+plano+atingido.",
            status_code=303)

    # O usuário só informa nome/link + quanto pode investir. O resto
    # o sistema busca (custo CJ, se configurado) ou estima com
    # honestidade; ajuste manual só entra se ele preencher.
    from app.simulator import (
        _cj_cost, estimate_product, name_from_link, simple_reason,
        suggested_investment,
    )
    try:
        budget = float(budget) if str(budget).strip() \
            else float(budget_chip or 100)
    except ValueError:
        budget = 100.0
    name, _from_link = name_from_link(name)
    _est = estimate_product(name)
    _data = dict(_est["data"])
    data_source = "estimate"
    _cj = _cj_cost(name)
    if _cj:
        _data["cost"] = round(_cj[0], 2)
        if _data["price"] < _data["cost"] * 1.8:
            _data["price"] = round(_data["cost"] * 2.6, 2)
        data_source = "cj_cost_estimate"
    _adjusted = False
    for _key, _value in (("price", price), ("cost", cost),
                         ("search_volume", search_volume),
                         ("trend_velocity", trend_velocity),
                         ("saturation", saturation),
                         ("shipping_days", shipping_days)):
        if str(_value).strip():
            try:
                _data[_key] = float(_value)
                _adjusted = True
            except ValueError:
                pass
    if _adjusted:
        data_source = "user_adjusted"
    search_volume = _data["search_volume"]
    trend_velocity = _data["trend_velocity"]
    cost, price = _data["cost"], _data["price"]
    saturation = _data["saturation"]
    shipping_days = int(_data["shipping_days"])

    # Base determinística: a fórmula sempre calcula primeiro.
    from core.alpha_engine import (
        AlphaEngine, LogisticsMetrics, ProductCandidate,
        SaturationMetrics, TrendData,
    )
    result = AlphaEngine().calculate_pas(
        ProductCandidate(
            name=name, keyword=name, niche="",
            trend_data=TrendData(
                keyword=name, search_volume=search_volume,
                trend_velocity=trend_velocity, competition_level=saturation,
                cpc_estimate=0,
            ),
            estimated_cost=cost, estimated_sell_price=price,
        ),
        SaturationMetrics(
            competitor_count=100, avg_competitor_price=price,
            market_saturation_index=saturation, ad_density=30,
        ),
        LogisticsMetrics(
            shipping_time_days=shipping_days, shipping_cost=5,
            supplier_reliability_score=85, return_rate_estimate=3,
        ),
    )
    score, tier = result.pas_score, result.tier.value
    source = "formula"
    suggested = suggested_investment(tier, score, budget)
    reason, risks = simple_reason(_data, tier, lang)
    note = ""

    # Cérebro GPT-6.3 recomenda por cima da fórmula. Sem credencial,
    # quota estourada, erro ou resposta fora do padrão: fica a fórmula
    # e a tela diz a fonte da nota com honestidade.
    from app import brain as brain_mod
    if brain_mod.configured():
        if db.usage_count(user["id"], "brain_call") >= \
                plan["brain_calls_month"]:
            note = ("Limite de análises GPT-6.3 do plano atingido "
                    "neste mês; mostramos a nota calculada."
                    if lang == "pt" else
                    "GPT-6.3 check limit for your plan reached this "
                    "month; showing the calculated score.")
        else:
            margin = ((price - cost) / price * 100) if price > 0 else 0
            try:
                decision = brain_mod.get_client().decide_product(
                    {"nome": name, "buscas_por_mes": search_volume,
                     "interesse_0_100": trend_velocity,
                     "custo": cost, "preco_de_venda": price,
                     "margem_percentual": round(margin, 1),
                     "concorrencia_0_100": saturation,
                     "prazo_entrega_dias": shipping_days},
                    formula_score=score, formula_tier=tier,
                    budget=budget, lang=lang)
            except brain_mod.BrainInvalid:
                db.record_brain_call(user["id"], brain_mod.deployment(),
                                     "invalid")
                note = ("A análise GPT-6.3 veio fora do padrão; "
                        "mostramos a nota calculada." if lang == "pt"
                        else "The GPT-6.3 analysis came back off "
                             "pattern; showing the calculated score.")
            except brain_mod.BrainError:
                db.record_brain_call(user["id"], brain_mod.deployment(),
                                     "error")
                note = ("A análise GPT-6.3 não respondeu agora; "
                        "mostramos a nota calculada." if lang == "pt"
                        else "GPT-6.3 did not answer just now; "
                             "showing the calculated score.")
            except brain_mod.BrainNotConfigured:
                pass
            else:
                usage = decision.get("usage") or {}
                db.record_brain_call(
                    user["id"], decision.get("deployment", ""),
                    "ok", usage=usage,
                    estimated_cost=brain_mod.estimated_cost(
                        usage.get("total_tokens")),
                    currency=os.getenv(
                        "DROPCRUNER_BRAIN_COST_CURRENCY", "USD"))
                score = decision["nota"]
                tier = decision["tier"]
                source = "gpt63"
                suggested = decision["investimento_sugerido"]
                reason = decision["motivo"]
                risks = decision["riscos"]

    import json as _json
    with db.conn() as c:
        c.execute(
            "INSERT INTO candidates (user_id, name, keyword, cost, price,"
            " pas_score, tier, score_source, suggested_investment,"
            " decision_reason, decision_risks, created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (user["id"], name, name, cost, price, score, tier, source,
             suggested, reason, _json.dumps(risks, ensure_ascii=False),
             db.now_iso()),
        )
    db.record_usage(user["id"], "pas_analysis")
    verdict = t["verdicts"].get(tier, tier)
    label = "Product score" if lang == "en" else "Nota do produto"
    source_label = t["source_gpt63"] if source == "gpt63" \
        else t["source_formula"]
    ds_label = {"estimate": t["estimate_label"],
                "cj_cost_estimate": t["cj_label"],
                "user_adjusted": t["adjusted_label"]}.get(
                    data_source, t["estimate_label"])
    msg = (f"{label} ({source_label} · {ds_label}): "
           f"{name} tirou {score:.1f} — {verdict}.")
    if suggested is not None:
        msg += f" {t['suggested']}: ${suggested:.2f}."
    if reason:
        msg += f" {reason}"
    if note:
        msg += f" {note}"
    return RedirectResponse("/dashboard?msg=" + quote_plus(msg),
                            status_code=303)


@app.post("/candidates/example")
def analyze_example(request: Request, example: str = Form("")):
    """Passo 1 prático: ideia pronta vira produto analisado com
    nota, veredito e motivo (passo 2), respeitando quota do plano."""
    user, redirect = require_user(request)
    if redirect:
        return redirect
    plan = plan_of(user)
    lang = user.get("lang") if user.get("lang") in DASH_STRINGS else "pt"
    t = DASH_STRINGS[lang]
    from app.simulator import EXAMPLES, run_simulation
    ex = EXAMPLES.get(example)
    if not ex:
        return RedirectResponse("/dashboard", status_code=303)
    if db.usage_count(user["id"], "pas_analysis") >= \
            plan["pas_analyses_month"]:
        return RedirectResponse(
            "/dashboard?msg=Quota+de+analises+do+plano+atingida.",
            status_code=303)
    with db.conn() as c:
        count = c.execute(
            "SELECT COUNT(*) AS n FROM candidates WHERE user_id=? "
            "AND status='candidate'", (user["id"],)).fetchone()["n"]
    if count >= plan["active_products"]:
        return RedirectResponse(
            "/dashboard?msg=Limite+de+produtos+ativos+do+plano+atingido.",
            status_code=303)
    name = ex["name_pt"] if lang == "pt" else ex["name_en"]
    result = run_simulation({**ex, "name": name}, lang=lang)
    import json as _json
    with db.conn() as c:
        c.execute(
            "INSERT INTO candidates (user_id, name, keyword, cost, price,"
            " pas_score, tier, score_source, suggested_investment,"
            " decision_reason, decision_risks, created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (user["id"], name, name, ex["cost"], ex["price"],
             result["score"], result["tier"], result["source"],
             result["suggested"], result["reason"],
             _json.dumps(result["risks"], ensure_ascii=False),
             db.now_iso()))
    db.record_usage(user["id"], "pas_analysis")
    msg = (f"{name}: {result['score']:.1f} — "
           f"{t['verdicts'].get(result['tier'], result['tier'])}. "
           f"{result['reason']}")
    return RedirectResponse("/dashboard?msg=" + quote_plus(msg),
                            status_code=303)


@app.post("/money/record")
def record_money(request: Request, candidate_id: int = Form(...),
                 kind: str = Form(...), amount: str = Form(...)):
    """Passo 4 prático: lojista registra venda ou custo do produto;
    o aviso de parar sai dessas movimentações (app/flow.py)."""
    user, redirect = require_user(request)
    if redirect:
        return redirect
    lang = user.get("lang") if user.get("lang") in DASH_STRINGS else "pt"
    try:
        value = abs(float(amount))
    except ValueError:
        value = 0.0
    if kind not in ("sale", "cost") or value <= 0:
        return RedirectResponse("/dashboard", status_code=303)
    with db.conn() as c:
        cand = c.execute(
            "SELECT id, name FROM candidates WHERE id=? AND user_id=?",
            (candidate_id, user["id"])).fetchone()
        if not cand:
            return RedirectResponse("/dashboard", status_code=303)
        import uuid as _uuid
        c.execute(
            "INSERT INTO money_movements (user_id, candidate_id, kind,"
            " amount, description, external_ref, created_at)"
            " VALUES (?,?,?,?,?,?,?)",
            (user["id"], candidate_id, kind,
             value if kind == "sale" else -value,
             cand["name"], f"manual-{_uuid.uuid4().hex}",
             db.now_iso()))
    label = ("Venda registrada" if kind == "sale" else "Custo registrado") \
        if lang == "pt" else \
        ("Sale recorded" if kind == "sale" else "Cost recorded")
    return RedirectResponse(
        "/dashboard?msg=" + quote_plus(f"{label}: ${value:.2f}."),
        status_code=303)


@app.post("/stores/connect")
def connect_store(request: Request, domain: str = Form(...),
                  access_token: str = Form("")):
    user, redirect = require_user(request)
    if redirect:
        return redirect
    plan = plan_of(user)
    domain = domain.strip().lower().replace("https://", "").rstrip("/")
    with db.conn() as c:
        count = c.execute(
            "SELECT COUNT(*) AS n FROM stores WHERE user_id=?",
            (user["id"],)).fetchone()["n"]
        exists = c.execute(
            "SELECT id FROM stores WHERE user_id=? AND platform='shopify' AND domain=?",
            (user["id"], domain)).fetchone()
        if not exists and count >= plan["stores"]:
            return RedirectResponse(
                "/dashboard?msg=Limite+de+lojas+do+plano+atingido.",
                status_code=303)
        c.execute(
            "INSERT INTO stores (user_id, platform, domain, access_token_enc, created_at)"
            " VALUES (?,?,?,?,?)"
            " ON CONFLICT(user_id, platform, domain)"
            " DO UPDATE SET access_token_enc=excluded.access_token_enc, status='connected'",
            (user["id"], "shopify", domain, encrypt_secret(access_token),
             db.now_iso()),
        )
    return RedirectResponse("/dashboard?msg=Loja+conectada.", status_code=303)


# ---------------------------------------------------------------- billing
def checkout_url(plan: str, lang: str) -> str:
    """Link de checkout do provedor, configurado por ambiente.

    PT: Mercado Pago (CHECKOUT_MP_STARTER/PRO/STUDIO)
    EN: Stripe     (CHECKOUT_STRIPE_STARTER/PRO/STUDIO)
    Sem link configurado, o checkout fica indisponível — nunca inventamos
    cobrança nem liberamos plano sem pagamento confirmado.
    """
    provider = "STRIPE" if lang == "en" else "MP"
    return os.getenv(f"CHECKOUT_{provider}_{plan.upper()}", "")


@app.get("/billing/checkout")
def billing_checkout(request: Request, plan: str = "starter"):
    user, redirect = require_user(request)
    if redirect:
        return redirect
    if plan not in PLANS or plan == "free":
        return RedirectResponse("/pricing", status_code=303)
    lang = user.get("lang") or "pt"
    provider = "stripe" if lang == "en" else "mercadopago"
    with db.conn() as c:
        cur = c.execute(
            "INSERT INTO subscriptions (user_id, plan, provider, status, created_at, updated_at)"
            " VALUES (?,?,?,'pending',?,?)",
            (user["id"], plan, provider, db.now_iso(), db.now_iso()),
        )
        pending_id = cur.lastrowid
    # Checkout ligado à conta quando há credencial própria no ambiente:
    # o pagamento carrega a referência da conta e ativa a conta certa
    # mesmo se o e-mail de quem paga for diferente do cadastro.
    from app import billing as billing_mod
    base_url = (os.getenv("DROPCRUNER_BASE_URL", "")
                or str(request.base_url))
    try:
        created = billing_mod.create_account_checkout(
            user, plan, lang, base_url)
    except billing_mod.CheckoutError:
        if lang == "en":
            title, msg = "Checkout", (
                "We couldn't open the payment page right now. Please try "
                "again in a few minutes — nothing was charged.")
        else:
            title, msg = "Pagamento", (
                "Não conseguimos abrir a página de pagamento agora. "
                "Tente de novo em alguns minutos — nenhum valor foi "
                "cobrado.")
        return page(title, f"""
    <h1>{title} {PLANS[plan]['name']}</h1>
    <p class="mut">{msg}</p>
    <p><a class="btn" href="/billing/checkout?plan={plan}">{
        "Try again" if lang == "en" else "Tentar de novo"}</a>
    <a href="/dashboard">{
        "Back to my dashboard" if lang == "en" else "Voltar ao painel"
    }</a></p>""", lang)
    if created:
        url, external_id, _provider = created
        if external_id:
            with db.conn() as c:
                c.execute(
                    "UPDATE subscriptions SET external_id=?, updated_at=?"
                    " WHERE id=?",
                    (external_id, db.now_iso(), pending_id))
        return RedirectResponse(url, status_code=303)
    # Sem credencial: link estático configurado por ambiente (fallback).
    url = checkout_url(plan, lang)
    if url:
        return RedirectResponse(url, status_code=303)
    return page("Checkout", f"""
    <h1>Checkout {PLANS[plan]['name']}</h1>
    <p class="mut">O link de pagamento deste plano ainda está sendo configurado.
    Seu pedido ficou registrado como pendente e nenhum valor foi cobrado.
    Fale com o suporte: <a href="mailto:{SUPPORT_EMAIL}">{SUPPORT_EMAIL}</a></p>
    <p><a href="/dashboard">Voltar ao dashboard</a></p>""", lang)


@app.get("/billing/return", response_class=HTMLResponse)
def billing_return(request: Request, lang: str = ""):
    """Retorno do checkout: só informa. NUNCA libera plano aqui — a
    liberação acontece quando o provedor confirma o pagamento no webhook."""
    user = current_user(request)
    lang = lang or (user.get("lang") if user else "pt")
    if lang == "en":
        title, body = "Payment being confirmed", """
        <h1>Payment being confirmed</h1>
        <div class="card"><p class="mut" style="font-size:17px">Thanks!
        Your payment is being confirmed by the payment provider. As soon as
        it is confirmed, your plan unlocks automatically — you don't need to
        do anything else. This can take a few minutes.</p>
        <p><a class="btn" href="/dashboard">Go to my dashboard</a></p></div>"""
    else:
        title, body = "Pagamento em confirmação", """
        <h1>Pagamento em confirmação</h1>
        <div class="card"><p class="mut" style="font-size:17px">Obrigado!
        Seu pagamento está em confirmação com o provedor de pagamento.
        Assim que ele confirmar, seu plano libera automaticamente — você
        não precisa fazer mais nada. Pode levar alguns minutos.</p>
        <p><a class="btn" href="/dashboard">Ir para o meu painel</a></p></div>"""
    return page(title, body, lang if lang in ("pt", "en") else "pt")


@app.post("/billing/webhook")
async def billing_webhook(request: Request):
    """Confirmação do provedor (Mercado Pago / Stripe). Ver app/billing.py:
    assinatura ou segredo válido, plano só com pagamento confirmado,
    idempotência por evento e ledger de billing gravado."""
    from app.billing import handle_webhook
    raw = await request.body()
    status, payload = handle_webhook(raw, request.headers)
    return JSONResponse(payload, status_code=status)


# ---------------------------------------------------------------- CJ
# Fornecedor CJ Dropshipping: rascunho -> confirmação de 1 clique do
# lojista -> envio real à API CJ (app/cj.py). Sem credencial própria no
# ambiente, nada é enviado e a tela diz isso com todas as letras.
# Criar o pedido na CJ não paga; pagamento lá é passo separado.

CJ_FIELDS = ("variant_id", "sku", "customer_name", "customer_email",
             "phone", "country_code", "country", "province", "city",
             "address", "address2", "zip", "logistic_name",
             "from_country_code")
CJ_REQUIRED = ("customer_name", "phone", "country_code", "country",
               "province", "city", "address", "zip", "logistic_name")


def _cj_status_map(cj_status: str, current: str) -> str:
    st = (cj_status or "").upper()
    if st in ("SHIPPED",):
        return "shipped"
    if st in ("DELIVERED",):
        return "delivered"
    if st in ("CANCELLED", "CANCELED"):
        return "cancelled"
    if st in ("UNPAID", "UNSHIPPED", "PENDING", "PROCESSING"):
        return "confirmed"
    return current if current in ("sent", "confirmed") else "sent"


def _record_cj_cost(user_id, order_id, amount):
    """Custo real retornado pela CJ entra no lucro e prejuízo, uma vez
    só por pedido (external_ref único)."""
    if amount is None:
        return
    try:
        amount = float(amount)
    except (TypeError, ValueError):
        return
    if amount <= 0:
        return
    with db.conn() as c:
        c.execute(
            "INSERT OR IGNORE INTO money_movements"
            " (user_id, kind, amount, currency, description, external_ref,"
            "  created_at) VALUES (?,?,?,?,?,?,?)",
            (user_id, "supplier_cost", -amount, "USD",
             f"Custo do pedido #{order_id} no fornecedor",
             f"cj-order-{order_id}", db.now_iso()))


@app.post("/orders/cj/draft")
def cj_draft(request: Request, candidate_id: int = Form(...),
             quantity: int = Form(1), variant_id: str = Form(""),
             sku: str = Form("")):
    user, redirect = require_user(request)
    if redirect:
        return redirect
    with db.conn() as c:
        cand = c.execute(
            "SELECT * FROM candidates WHERE id=? AND user_id=?",
            (candidate_id, user["id"])).fetchone()
        if not cand:
            return RedirectResponse("/dashboard?msg=Produto+nao+encontrado.",
                                    status_code=303)
        qty = max(quantity, 1)
        c.execute(
            "INSERT INTO purchase_orders"
            " (user_id, candidate_id, supplier, quantity, unit_cost, status,"
            "  variant_id, sku, estimated_cost, created_at, updated_at)"
            " VALUES (?,?, 'cj', ?, ?, 'draft', ?, ?, ?, ?, ?)",
            (user["id"], candidate_id, qty, cand["cost"],
             variant_id.strip(), sku.strip(), qty * cand["cost"],
             db.now_iso(), db.now_iso()),
        )
    return RedirectResponse(
        "/dashboard?msg=" + quote_plus(
            "Pedido guardado. Complete a entrega e confirme para enviar "
            "ao fornecedor."), status_code=303)


@app.post("/orders/{order_id}/confirm")
def cj_confirm(request: Request, order_id: int,
               variant_id: str = Form(""), sku: str = Form(""),
               customer_name: str = Form(""),
               customer_email: str = Form(""), phone: str = Form(""),
               country_code: str = Form(""), country: str = Form(""),
               province: str = Form(""), city: str = Form(""),
               address: str = Form(""), address2: str = Form(""),
               zip: str = Form(""), logistic_name: str = Form(""),
               from_country_code: str = Form("CN")):
    user, redirect = require_user(request)
    if redirect:
        return redirect
    from app import cj as cj_mod
    values = {k: (v or "").strip() for k, v in locals().items()
              if k in CJ_FIELDS}
    with db.conn() as c:
        row = c.execute(
            "SELECT * FROM purchase_orders WHERE id=? AND user_id=?",
            (order_id, user["id"])).fetchone()
        if not row:
            return RedirectResponse("/dashboard?msg=Pedido+invalido.",
                                    status_code=303)
        order = dict(row)
        # Idempotência: já enviado nunca envia de novo.
        if order["status"] in ("sending", "sent", "confirmed", "shipped",
                               "delivered") or order.get("external_id"):
            return RedirectResponse("/dashboard?msg=" + quote_plus(
                "Este pedido já foi enviado ao fornecedor. Nada foi "
                "enviado de novo."), status_code=303)
        # Dados do formulário completam o rascunho (não apaga o que já tem).
        for k in CJ_FIELDS:
            if values.get(k):
                order[k] = values[k]
        sets = ", ".join(f"{k}=?" for k in CJ_FIELDS)
        c.execute(f"UPDATE purchase_orders SET {sets}, updated_at=? WHERE id=?",
                  [order.get(k) or "" for k in CJ_FIELDS]
                  + [db.now_iso(), order_id])

    missing = [k for k in CJ_REQUIRED if not order.get(k)]
    if not (order.get("variant_id") or order.get("sku")):
        missing.append("variant_id")
    if missing:
        return RedirectResponse("/dashboard?msg=" + quote_plus(
            "Faltam dados da entrega ou do produto no fornecedor. "
            "Complete e confirme de novo — nada foi enviado."),
            status_code=303)
    if not cj_mod.configured():
        return RedirectResponse("/dashboard?msg=" + quote_plus(
            "Fornecedor ainda não conectado nesta conta. Seu pedido "
            "ficou guardado e nada foi comprado."), status_code=303)
    plan = plan_of(user)
    if db.usage_count(user["id"], "cj_order") >= \
            plan.get("supplier_orders_month", 10):
        return RedirectResponse("/dashboard?msg=" + quote_plus(
            "Você atingiu o limite de pedidos ao fornecedor do seu "
            "plano neste mês. Nada foi enviado."), status_code=303)

    # Trava anti-duplo-clique: só um envio por pedido.
    with db.conn() as c:
        cur = c.execute(
            "UPDATE purchase_orders SET status='sending',"
            " attempts=attempts+1, error_message='', updated_at=?"
            " WHERE id=? AND status IN ('draft','error')",
            (db.now_iso(), order_id))
        claimed = cur.rowcount == 1
    if not claimed:
        return RedirectResponse("/dashboard?msg=" + quote_plus(
            "Este pedido já está sendo enviado. Nada foi enviado de novo."),
            status_code=303)

    order["order_number"] = f"dc-{user['id']}-{order_id}"
    try:
        data = cj_mod.get_client().create_order(order)
    except cj_mod.CJNotConfigured:
        with db.conn() as c:
            c.execute("UPDATE purchase_orders SET status='draft',"
                      " updated_at=? WHERE id=?", (db.now_iso(), order_id))
        return RedirectResponse("/dashboard?msg=" + quote_plus(
            "Fornecedor ainda não conectado nesta conta. Seu pedido "
            "ficou guardado e nada foi comprado."), status_code=303)
    except Exception as e:  # erro não perde o rascunho; pode tentar de novo
        msg = str(e) if isinstance(e, cj_mod.CJError) else (
            "Não conseguimos falar com o fornecedor agora. Seu pedido "
            "ficou guardado; tente de novo em alguns minutos.")
        log.exception("envio CJ pedido %s falhou", order_id)
        with db.conn() as c:
            c.execute("UPDATE purchase_orders SET status='error',"
                      " error_message=?, updated_at=? WHERE id=?",
                      (msg, db.now_iso(), order_id))
        return RedirectResponse("/dashboard?msg=" + quote_plus(msg),
                                status_code=303)

    cj_id = str(data.get("orderId") or data.get("cjOrderId")
                or data.get("orderNum") or "")
    cj_status = str(data.get("orderStatus") or "")
    actual = data.get("orderAmount")
    status = _cj_status_map(cj_status, "sent")
    with db.conn() as c:
        c.execute(
            "UPDATE purchase_orders SET status=?, external_id=?,"
            " cj_status=?, actual_cost=?, tracking_number=?,"
            " tracking_url=?, sent_at=?, updated_at=? WHERE id=?",
            (status, cj_id, cj_status,
             float(actual) if actual is not None else None,
             str(data.get("trackNumber") or ""),
             str(data.get("trackingUrl") or ""),
             db.now_iso(), db.now_iso(), order_id))
    db.record_usage(user["id"], "cj_order")
    _record_cj_cost(user["id"], order_id, actual)
    return RedirectResponse("/dashboard?msg=" + quote_plus(
        "Pedido enviado ao fornecedor. O pagamento lá é um passo "
        "separado; acompanhe a situação e o rastreio aqui."),
        status_code=303)


@app.post("/orders/{order_id}/refresh")
def cj_refresh(request: Request, order_id: int):
    user, redirect = require_user(request)
    if redirect:
        return redirect
    from app import cj as cj_mod
    with db.conn() as c:
        row = c.execute(
            "SELECT * FROM purchase_orders WHERE id=? AND user_id=?",
            (order_id, user["id"])).fetchone()
    if not row or not row["external_id"]:
        return RedirectResponse("/dashboard?msg=Pedido+invalido.",
                                status_code=303)
    if not cj_mod.configured():
        return RedirectResponse("/dashboard?msg=" + quote_plus(
            "Fornecedor ainda não conectado nesta conta."),
            status_code=303)
    try:
        data = cj_mod.get_client().get_order(row["external_id"])
    except Exception as e:
        msg = str(e) if isinstance(e, cj_mod.CJError) else (
            "Não conseguimos falar com o fornecedor agora. Tente de novo "
            "em alguns minutos.")
        return RedirectResponse("/dashboard?msg=" + quote_plus(msg),
                                status_code=303)
    cj_status = str(data.get("orderStatus") or "")
    actual = data.get("orderAmount")
    with db.conn() as c:
        c.execute(
            "UPDATE purchase_orders SET status=?, cj_status=?,"
            " actual_cost=COALESCE(?, actual_cost), tracking_number=?,"
            " tracking_url=?, updated_at=? WHERE id=?",
            (_cj_status_map(cj_status, row["status"]), cj_status,
             float(actual) if actual is not None else None,
             str(data.get("trackNumber") or row["tracking_number"] or ""),
             str(data.get("trackingUrl") or row["tracking_url"] or ""),
             db.now_iso(), order_id))
    _record_cj_cost(user["id"], order_id, actual)
    return RedirectResponse("/dashboard?msg=" + quote_plus(
        "Situação do pedido atualizada."), status_code=303)


# ---------------------------------------------------------------- admin
@app.get("/admin", response_class=HTMLResponse)
def admin(request: Request):
    user, redirect = require_user(request)
    if redirect:
        return redirect
    if not user.get("is_admin"):
        return page("Admin", "<h1>Sem acesso</h1>")
    with db.conn() as c:
        users = [dict(r) for r in c.execute(
            "SELECT id, email, name, plan, plan_status, is_admin, created_at"
            " FROM users ORDER BY id DESC LIMIT 100")]
        totals = c.execute(
            "SELECT (SELECT COUNT(*) FROM users) AS users,"
            " (SELECT COUNT(*) FROM users WHERE plan!='free') AS paid,"
            " (SELECT COUNT(*) FROM candidates) AS candidates,"
            " (SELECT COUNT(*) FROM stores) AS stores").fetchone()
    rows = "".join(
        f"<tr><td>{u['id']}</td><td>{html.escape(u['email'])}</td>"
        f"<td>{html.escape(u['plan'])}</td><td>{html.escape(u['plan_status'])}</td>"
        f"<td>{'admin' if u['is_admin'] else ''}</td></tr>" for u in users)
    return page("Admin", f"""
    <h1>Admin DropCruner</h1>
    <p>Usuários <b>{totals['users']}</b> · Pagantes <b>{totals['paid']}</b> ·
    Candidatos <b>{totals['candidates']}</b> · Lojas <b>{totals['stores']}</b></p>
    <div class="card"><table><tr><th>#</th><th>E-mail</th><th>Plano</th><th>Status</th><th></th></tr>
    {rows}</table></div>""")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0",
                port=int(os.getenv("DROPCRUNER_PORT", "8790")))
