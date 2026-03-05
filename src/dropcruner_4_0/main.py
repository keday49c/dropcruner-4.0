#!/usr/bin/env python
"""
DropCruner 4.0 - Main Entry Point (CrewAI Standard Format)
Ponto de entrada principal do sistema de automação de dropshipping.
"""

from dropcruner_4_0.crew import DropcrunerCrew


def run():
    """Run the DropCruner 4.0 crew."""
    inputs = {}
    result = DropcrunerCrew().crew().kickoff(inputs=inputs)
    return result


def train():
    """Train the crew for a given number of iterations."""
    inputs = {}
    try:
        DropcrunerCrew().crew().train(
            n_iterations=int(input("How many iterations? ")),
            filename="trained_agents_data.pkl",
            inputs=inputs,
        )
    except Exception as e:
        raise Exception(f"An error occurred while training the crew: {e}")


def replay():
    """Replay the crew execution from a specific task."""
    try:
        DropcrunerCrew().crew().replay(
            task_id=input("Enter task ID to replay: ")
        )
    except Exception as e:
        raise Exception(f"An error occurred while replaying: {e}")


def test():
    """Test the crew execution and returns the results."""
    inputs = {}
    try:
        DropcrunerCrew().crew().test(
            n_iterations=int(input("How many iterations? ")),
            openai_model_name="gpt-4o-mini",
            inputs=inputs,
        )
    except Exception as e:
        raise Exception(f"An error occurred while testing the crew: {e}")


if __name__ == "__main__":
    run()
