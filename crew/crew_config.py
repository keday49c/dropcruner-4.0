"""
DropCruner 4.0 - Crew Configuration
Configuração e orquestração da Crew de agentes.

Define a estrutura hierárquica dos agentes, o fluxo de tarefas
e os parâmetros de execução da automação.
"""

from crewai import Crew, Process

from agents.alpha_hunter_agent import create_alpha_hunter_agent, create_alpha_hunter_task
from agents.risk_quant_agent import create_risk_quant_agent, create_risk_quant_task
from agents.portfolio_manager_agent import create_portfolio_manager_agent, create_portfolio_manager_task
from agents.store_deployment_agent import create_store_deployment_agent, create_store_deployment_task
from agents.pricing_arbitrage_agent import create_pricing_arbitrage_agent, create_pricing_arbitrage_task
from agents.conversion_optimization_agent import create_conversion_optimization_agent, create_conversion_optimization_task
from agents.finance_controller_agent import create_finance_controller_agent, create_finance_controller_task
from agents.black_swan_monitor_agent import create_black_swan_monitor_agent, create_black_swan_monitor_task

from config.logging_config import get_agent_logger

logger = get_agent_logger("crew_config")


class DropCrunerCrew:
    """
    Orquestrador principal da Crew DropCruner 4.0.

    Gerencia a criação, configuração e execução de todos os agentes
    em um fluxo sequencial otimizado para o ciclo de dropshipping.
    """

    def __init__(self):
        self.agents = {}
        self.tasks = {}
        self.crew = None
        logger.info("Inicializando DropCruner Crew...")

    def setup(self):
        """Configura todos os agentes e tarefas."""
        self._create_agents()
        self._create_tasks()
        self._create_crew()
        logger.info("DropCruner Crew configurada com sucesso")

    def _create_agents(self):
        """Instancia todos os 8 agentes."""
        self.agents = {
            "alpha_hunter": create_alpha_hunter_agent(),
            "risk_quant": create_risk_quant_agent(),
            "portfolio_manager": create_portfolio_manager_agent(),
            "store_deployment": create_store_deployment_agent(),
            "pricing_arbitrage": create_pricing_arbitrage_agent(),
            "conversion_optimization": create_conversion_optimization_agent(),
            "finance_controller": create_finance_controller_agent(),
            "black_swan_monitor": create_black_swan_monitor_agent(),
        }
        logger.info(f"Agentes criados: {len(self.agents)}")

    def _create_tasks(self):
        """Cria todas as tarefas com dependências corretas."""

        # Fase 1: Detecção de oportunidades
        task_alpha = create_alpha_hunter_task(
            self.agents["alpha_hunter"]
        )

        # Fase 2: Análise de risco (depende do Alpha Hunter)
        task_risk = create_risk_quant_task(
            self.agents["risk_quant"],
            context_tasks=[task_alpha],
        )

        # Fase 3: Alocação de capital (depende do Risk Quant)
        task_portfolio = create_portfolio_manager_task(
            self.agents["portfolio_manager"],
            context_tasks=[task_risk],
        )

        # Fase 4: Deploy em lojas (depende do Portfolio Manager)
        task_deploy = create_store_deployment_task(
            self.agents["store_deployment"],
            context_tasks=[task_portfolio],
        )

        # Fase 5: Otimização de preços (depende do Deploy)
        task_pricing = create_pricing_arbitrage_task(
            self.agents["pricing_arbitrage"],
            context_tasks=[task_deploy],
        )

        # Fase 6: Otimização de conversão (depende do Pricing)
        task_conversion = create_conversion_optimization_task(
            self.agents["conversion_optimization"],
            context_tasks=[task_pricing],
        )

        # Fase 7: Controle financeiro (depende da Conversão)
        task_finance = create_finance_controller_task(
            self.agents["finance_controller"],
            context_tasks=[task_conversion],
        )

        # Fase 8: Monitoramento (depende de todas as fases anteriores)
        task_monitor = create_black_swan_monitor_task(
            self.agents["black_swan_monitor"],
            context_tasks=[task_finance],
        )

        self.tasks = {
            "alpha_hunt": task_alpha,
            "risk_analysis": task_risk,
            "portfolio_allocation": task_portfolio,
            "store_deployment": task_deploy,
            "pricing_optimization": task_pricing,
            "conversion_optimization": task_conversion,
            "finance_control": task_finance,
            "system_monitoring": task_monitor,
        }

        logger.info(f"Tarefas criadas: {len(self.tasks)}")

    def _create_crew(self):
        """Cria a Crew com todos os agentes e tarefas."""
        self.crew = Crew(
            agents=list(self.agents.values()),
            tasks=list(self.tasks.values()),
            process=Process.sequential,
            verbose=True,
            memory=True,
            max_rpm=30,
            full_output=True,
        )
        logger.info("Crew criada com processo sequencial")

    def run(self) -> dict:
        """Executa o ciclo completo da Crew."""
        if not self.crew:
            self.setup()

        logger.info("=" * 60)
        logger.info("INICIANDO CICLO DROPCRUNER 4.0")
        logger.info("=" * 60)

        try:
            result = self.crew.kickoff()

            logger.info("=" * 60)
            logger.info("CICLO DROPCRUNER 4.0 CONCLUÍDO COM SUCESSO")
            logger.info("=" * 60)

            return {
                "status": "success",
                "result": str(result),
                "tasks_completed": len(self.tasks),
            }

        except Exception as e:
            logger.error(f"ERRO NO CICLO: {e}")
            return {
                "status": "error",
                "error": str(e),
            }

    def run_specific_phase(self, phase_name: str) -> dict:
        """Executa apenas uma fase específica da Crew."""
        if phase_name not in self.tasks:
            return {"error": f"Fase '{phase_name}' não encontrada"}

        task = self.tasks[phase_name]
        agent_name = list(self.agents.keys())[list(self.tasks.keys()).index(phase_name)]
        agent = self.agents[agent_name]

        mini_crew = Crew(
            agents=[agent],
            tasks=[task],
            process=Process.sequential,
            verbose=True,
        )

        try:
            result = mini_crew.kickoff()
            return {"status": "success", "phase": phase_name, "result": str(result)}
        except Exception as e:
            return {"status": "error", "phase": phase_name, "error": str(e)}
