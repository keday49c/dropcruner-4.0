"""
DropCruner 4.0 - Alertas reais

Antes, a "contingência" do Black Swan só devolvia um texto com o plano:
nenhuma ação, nenhum aviso. Agora todo alerta é persistido e, se
ALERT_WEBHOOK_URL estiver configurada (Slack/Discord/Telegram bridge/
endpoint próprio), é enviado por POST JSON.
"""

import requests

from config.settings import settings
from config.logging_config import get_agent_logger
from core.persistence import Persistence

logger = get_agent_logger("alerts")


def notify_alert(event_type: str, message: str, severity: str = "info") -> dict:
    """Persiste o alerta e notifica o webhook configurado, se houver."""
    result = {"event_type": event_type, "severity": severity, "persisted": False,
              "notified": False}
    try:
        Persistence(settings.system.db_path or None).save_alert(
            event_type, message, severity
        )
        result["persisted"] = True
    except Exception as e:
        logger.error(f"Erro ao persistir alerta: {e}")

    url = settings.system.alert_webhook_url
    if url:
        try:
            resp = requests.post(
                url,
                json={
                    "source": "dropcruner-4.0",
                    "event_type": event_type,
                    "severity": severity,
                    "message": message,
                },
                timeout=10,
            )
            result["notified"] = resp.status_code < 300
            if not result["notified"]:
                logger.error(f"Alert webhook respondeu {resp.status_code}")
        except Exception as e:
            logger.error(f"Erro ao enviar alerta: {e}")
    else:
        logger.warning(
            f"ALERTA [{severity}] {event_type}: {message} "
            "(ALERT_WEBHOOK_URL não configurada — só persistido)"
        )
    return result
