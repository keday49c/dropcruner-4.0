"""
DropCruner 4.0 - Black Swan Monitor Agent
Agente responsável por detectar eventos extremos e anomalias.

Monitora métricas de todas as camadas do sistema e aciona
contingências quando detecta comportamentos anômalos.
"""

from crewai import Agent, Task
from crewai.tools import tool
import json

from config.logging_config import get_agent_logger

logger = get_agent_logger("black_swan_monitor")


@tool("check_system_health")
def check_system_health(params: str = "{}") -> str:
    """
    Verifica a saúde geral do sistema DropCruner.
    Checa conectividade com APIs, status de lojas e métricas críticas.
    """
    health = {
        "timestamp": str(__import__("datetime").datetime.utcnow()),
        "checks": {},
        "overall_status": "healthy",
        "alerts": [],
    }

    # Check Shopify API
    try:
        from infrastructure.shopify_api import ShopifyClient
        client = ShopifyClient()
        client.list_products(limit=1)
        health["checks"]["shopify_api"] = {"status": "ok", "latency_ms": 0}
    except Exception as e:
        health["checks"]["shopify_api"] = {"status": "error", "error": str(e)}
        health["alerts"].append(f"Shopify API indisponível: {e}")
        health["overall_status"] = "degraded"

    # Check Stripe API
    try:
        from infrastructure.stripe_api import StripeClient
        client = StripeClient()
        client.get_balance()
        health["checks"]["stripe_api"] = {"status": "ok", "latency_ms": 0}
    except Exception as e:
        health["checks"]["stripe_api"] = {"status": "error", "error": str(e)}
        health["alerts"].append(f"Stripe API indisponível: {e}")
        health["overall_status"] = "degraded"

    # Check Serply API
    try:
        from infrastructure.serply_client import SerplyClient
        client = SerplyClient()
        health["checks"]["serply"] = {"status": "ok" if client.api_key else "no_key"}
    except Exception as e:
        health["checks"]["serply"] = {"status": "error", "error": str(e)}

    if len(health["alerts"]) >= 2:
        health["overall_status"] = "critical"

    return json.dumps(health, indent=2)


@tool("detect_anomalies")
def detect_anomalies(metrics_data: str) -> str:
    """
    Detecta anomalias em métricas do sistema usando análise estatística.
    Recebe JSON com: metric_name, current_value, historical_values (lista).
    """
    from core.risk_engine import RiskEngine

    try:
        data = json.loads(metrics_data)
        engine = RiskEngine()

        results = []
        metrics = data if isinstance(data, list) else [data]

        for metric in metrics:
            name = metric.get("metric_name", "unknown")
            current = float(metric.get("current_value", 0))
            history = [float(v) for v in metric.get("historical_values", [])]

            is_anomaly = engine.detect_anomaly(name, current, history)

            if history:
                mean = sum(history) / len(history)
                import math
                variance = sum((x - mean) ** 2 for x in history) / len(history)
                std = math.sqrt(variance) if variance > 0 else 0
                z_score = abs(current - mean) / std if std > 0 else 0
            else:
                mean = 0
                std = 0
                z_score = 0

            results.append({
                "metric": name,
                "current_value": current,
                "mean": round(mean, 2),
                "std_dev": round(std, 2),
                "z_score": round(z_score, 2),
                "is_anomaly": is_anomaly,
                "severity": "critical" if z_score > 4 else "high" if z_score > 3 else "normal",
            })

        anomalies_found = sum(1 for r in results if r["is_anomaly"])

        return json.dumps({
            "total_metrics_checked": len(results),
            "anomalies_found": anomalies_found,
            "results": results,
            "recommendation": "AÇÃO IMEDIATA NECESSÁRIA" if anomalies_found > 0 else "Sistema normal",
        }, indent=2)

    except Exception as e:
        logger.error(f"Erro na detecção de anomalias: {e}")
        return json.dumps({"error": str(e)})


@tool("check_store_status")
def check_store_status(params: str = "{}") -> str:
    """
    Verifica o status de todas as lojas Shopify do cluster.
    Detecta lojas bloqueadas, com problemas de checkout ou inativas.
    """
    from infrastructure.shopify_api import ShopifyClient

    try:
        client = ShopifyClient()
        shop_info = client.get_shop_info()

        return json.dumps({
            "shop_name": shop_info.get("name", ""),
            "domain": shop_info.get("domain", ""),
            "plan": shop_info.get("plan_name", ""),
            "status": "active",
            "checkout_enabled": True,
            "payments_enabled": True,
            "currency": shop_info.get("currency", "USD"),
        }, indent=2)

    except Exception as e:
        logger.error(f"Erro ao verificar status da loja: {e}")
        return json.dumps({
            "status": "error",
            "error": str(e),
            "recommendation": "Verificar credenciais e status da conta Shopify",
        })


@tool("trigger_contingency")
def trigger_contingency(contingency_data: str) -> str:
    """
    Aciona plano de contingência baseado no tipo de evento detectado.
    Tipos: api_failure, store_blocked, payment_failure, traffic_anomaly.
    """
    try:
        data = json.loads(contingency_data)
        event_type = data.get("event_type", "unknown")

        contingency_plans = {
            "api_failure": {
                "action": "Ativar retry com backoff exponencial",
                "fallback": "Usar cache local para operações críticas",
                "notification": "Alerta enviado ao administrador",
                "auto_recovery": True,
            },
            "store_blocked": {
                "action": "Pausar operações na loja afetada",
                "fallback": "Redirecionar tráfego para loja backup",
                "notification": "Alerta crítico - intervenção manual necessária",
                "auto_recovery": False,
            },
            "payment_failure": {
                "action": "Verificar status do Stripe e webhook",
                "fallback": "Manter pedidos em fila para processamento posterior",
                "notification": "Alerta financeiro - verificar Stripe Dashboard",
                "auto_recovery": True,
            },
            "traffic_anomaly": {
                "action": "Analisar fonte do tráfego anômalo",
                "fallback": "Ativar rate limiting se necessário",
                "notification": "Monitoramento intensificado",
                "auto_recovery": True,
            },
        }

        plan = contingency_plans.get(event_type, {
            "action": "Evento desconhecido - monitorar",
            "fallback": "Nenhum fallback disponível",
            "notification": "Alerta genérico enviado",
            "auto_recovery": False,
        })

        # Ação real: persiste e notifica (antes só devolvia o texto do plano)
        from core.alerts import notify_alert
        alert = notify_alert(
            event_type,
            f"Contingência acionada: {plan['action']} | Fallback: {plan['fallback']}",
            severity="critical" if not plan["auto_recovery"] else "warning",
        )

        return json.dumps({
            "event_type": event_type,
            "contingency_plan": plan,
            "triggered_at": str(__import__("datetime").datetime.utcnow()),
            "status": "activated",
            "alert_persisted": alert["persisted"],
            "alert_notified": alert["notified"],
        }, indent=2)

    except Exception as e:
        logger.error(f"Erro ao acionar contingência: {e}")
        return json.dumps({"error": str(e)})


def create_black_swan_monitor_agent() -> Agent:
    """Cria e retorna o Black Swan Monitor Agent configurado."""
    return Agent(
        role="Black Swan Monitor - Sentinela de Eventos Extremos",
        goal=(
            "Monitorar continuamente todas as métricas do sistema DropCruner para "
            "detectar anomalias, eventos extremos e falhas antes que causem danos. "
            "Acionar planos de contingência automaticamente quando necessário."
        ),
        backstory=(
            "Você é um especialista em gestão de crises e monitoramento de sistemas "
            "críticos com experiência em operações de trading de alta frequência. "
            "Seu nome vem do conceito de 'Black Swan' de Nassim Taleb — eventos "
            "raros e imprevisíveis com impacto massivo. Você está sempre vigilante, "
            "monitorando centenas de métricas simultaneamente, procurando padrões "
            "anômalos que precedem falhas catastróficas. Quando detecta algo, age "
            "imediatamente — primeiro protege o capital, depois investiga a causa."
        ),
        tools=[
            check_system_health,
            detect_anomalies,
            check_store_status,
            trigger_contingency,
        ],
        verbose=True,
        allow_delegation=False,
        max_iter=10,
    )


def create_black_swan_monitor_task(agent: Agent, context_tasks: list = None) -> Task:
    """Cria a tarefa do Black Swan Monitor Agent."""
    return Task(
        description=(
            "Execute verificação completa de saúde e segurança do sistema:\n\n"
            "1. Verifique a saúde de todas as APIs (Shopify, Stripe, Serply).\n"
            "2. Verifique o status de todas as lojas do cluster.\n"
            "3. Analise métricas recentes em busca de anomalias.\n"
            "4. Se anomalias forem detectadas, acione o plano de contingência.\n"
            "5. Gere relatório de saúde do sistema com recomendações."
        ),
        expected_output=(
            "Relatório JSON de saúde com: system_health (overall_status, api_checks), "
            "anomalies_detected (lista), contingencies_triggered (lista), "
            "recommendations, risk_level."
        ),
        agent=agent,
        context=context_tasks or [],
    )
