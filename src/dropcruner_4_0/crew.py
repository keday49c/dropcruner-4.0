"""
DropCruner 4.0 - Crew Configuration (CrewAI Standard Format)
Configuração e orquestração da Crew de agentes usando @CrewBase decorator.
"""

from crewai import Agent, Crew, Process, Task
from crewai.project import CrewBase, agent, crew, task
from crewai.agents.agent_builder.base_agent import BaseAgent
from typing import List


@CrewBase
class DropcrunerCrew:
    """DropCruner 4.0 - E-Commerce Quant Hedge Fund Autônomo"""

    agents: List[BaseAgent]
    tasks: List[Task]

    agents_config = "config/agents.yaml"
    tasks_config = "config/tasks.yaml"

    # =============================================
    # Agents
    # =============================================

    @agent
    def alpha_hunter(self) -> Agent:
        return Agent(
            config=self.agents_config["alpha_hunter"],  # type: ignore[index]
            verbose=True,
        )

    @agent
    def risk_quant(self) -> Agent:
        return Agent(
            config=self.agents_config["risk_quant"],  # type: ignore[index]
            verbose=True,
        )

    @agent
    def portfolio_manager(self) -> Agent:
        return Agent(
            config=self.agents_config["portfolio_manager"],  # type: ignore[index]
            verbose=True,
        )

    @agent
    def store_deployment(self) -> Agent:
        return Agent(
            config=self.agents_config["store_deployment"],  # type: ignore[index]
            verbose=True,
        )

    @agent
    def pricing_arbitrage(self) -> Agent:
        return Agent(
            config=self.agents_config["pricing_arbitrage"],  # type: ignore[index]
            verbose=True,
        )

    @agent
    def conversion_optimization(self) -> Agent:
        return Agent(
            config=self.agents_config["conversion_optimization"],  # type: ignore[index]
            verbose=True,
        )

    @agent
    def finance_controller(self) -> Agent:
        return Agent(
            config=self.agents_config["finance_controller"],  # type: ignore[index]
            verbose=True,
        )

    @agent
    def black_swan_monitor(self) -> Agent:
        return Agent(
            config=self.agents_config["black_swan_monitor"],  # type: ignore[index]
            verbose=True,
        )

    # =============================================
    # Tasks
    # =============================================

    @task
    def alpha_hunt_task(self) -> Task:
        return Task(
            config=self.tasks_config["alpha_hunt_task"],  # type: ignore[index]
        )

    @task
    def risk_analysis_task(self) -> Task:
        return Task(
            config=self.tasks_config["risk_analysis_task"],  # type: ignore[index]
        )

    @task
    def portfolio_allocation_task(self) -> Task:
        return Task(
            config=self.tasks_config["portfolio_allocation_task"],  # type: ignore[index]
        )

    @task
    def store_deployment_task(self) -> Task:
        return Task(
            config=self.tasks_config["store_deployment_task"],  # type: ignore[index]
        )

    @task
    def pricing_optimization_task(self) -> Task:
        return Task(
            config=self.tasks_config["pricing_optimization_task"],  # type: ignore[index]
        )

    @task
    def conversion_optimization_task(self) -> Task:
        return Task(
            config=self.tasks_config["conversion_optimization_task"],  # type: ignore[index]
        )

    @task
    def finance_control_task(self) -> Task:
        return Task(
            config=self.tasks_config["finance_control_task"],  # type: ignore[index]
        )

    @task
    def system_monitoring_task(self) -> Task:
        return Task(
            config=self.tasks_config["system_monitoring_task"],  # type: ignore[index]
        )

    # =============================================
    # Crew
    # =============================================

    @crew
    def crew(self) -> Crew:
        """Creates the DropCruner 4.0 crew"""
        return Crew(
            agents=self.agents,
            tasks=self.tasks,
            process=Process.sequential,
            verbose=True,
        )
