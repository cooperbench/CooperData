# marble/engine/engine_planner.py

"""
Engine Planner module responsible for task assignment and scheduling.
"""

import json
import re
from typing import Any, Dict, List

from litellm import token_counter
from litellm.types.utils import Message

from marble.graph.agent_graph import AgentGraph
from marble.llms.model_prompting import model_prompting
from marble.utils.logger import get_logger


def json_parse(input_str: str) -> Dict[str, Any]:
    """
    Extracts the JSON part from a string that contains a JSON block and parses it into a dictionary.

    Args:
        input_str (str): A string that includes a JSON block, for example:
            Final Output:
            ```json
            {
              "tasks": {
                "agent1": "Lead the literature review.",
                "agent2": "Contribute to brainstorming potential research ideas.",
                "agent3": "Lead the summarization of collective ideas.",
                "agent4": "Formulate a new research idea in the '5q' format.",
                "agent5": "Contribute to brainstorming potential research ideas."
              },
              "chain_of_thought": "Assign tasks based on agents' expertise and backgrounds to ensure effective collaboration and utilization of diverse skill sets.",
              "continue": true
            }
            ```

    Returns:
        Dict[str, Any]: The parsed JSON data as a dictionary.

    Raises:
        ValueError: If JSON parsing fails due to invalid format.
    """
    # Regular expression to match the content between ```json and ```
    pattern = r"```json\s*(\{.*?\})\s*```"
    match = re.search(pattern, input_str, re.DOTALL)

    if match:
        json_str = match.group(1)
    else:
        # If no code block is found, try to extract a JSON substring by looking for the first '{' and the last '}'
        start = input_str.find("{")
        end = input_str.rfind("}")
        if start != -1 and end != -1 and end > start:
            json_str = input_str[start : end + 1]
        else:
            # Fallback: use the entire string as JSON
            json_str = input_str

    try:
        data = json.loads(json_str)
    except json.JSONDecodeError as e:
        raise ValueError("JSON parsing failed. Please check the input format.") from e

    return data


class EnginePlanner:
    """
    The EnginePlanner class handles task assignment and scheduling for agents.
    """

    def __init__(
        self,
        agent_graph: AgentGraph,
        memory: Any,
        config: Dict[str, Any],
        task: str,
        model: str = "gpt-3.5-turbo",
    ):
        """
        Initialize the EnginePlanner.

        Args:
            agent_graph (AgentGraph): The graph of agents.
            memory (Any): Shared memory instance (an instance of SharedMemory).
            config (Dict[str, Any]): Configuration parameters.
            task (str): The overall task description.
            model (str, optional): The LLM model to use. Defaults to "gpt-3.5-turbo".
        """
        self.agent_graph = agent_graph
        self.memory = memory  # Expected to be an instance of SharedMemory.
        self.logger = get_logger(self.__class__.__name__)
        self.config = config
        self.current_progress = config.get("initial_progress", "")
        self.task = task
        self.model = model
        self.token_usage = 0
        self.logger.info("EnginePlanner initialized.")

    def create_prompt(self) -> str:
        """
        Create a base prompt for the LLM to assign tasks to agents.

        Returns:
            str: The base prompt string.
        """
        agent_profiles = self.agent_graph.get_agent_profiles()
        prompt = (
            "You are an orchestrator assigning tasks to a group of agents based on their profiles, current progress, and task description.\n\n"
            f"Task Description:\n{self.task}\n\n"
            f"Current Progress:\n{self.current_progress}\n\n"
            "Agent Profiles:\n"
        )
        for agent_id, profile in agent_profiles.items():
            prompt += f"- Agent ID: {agent_id}\n"
            prompt += f"  Relationships: {profile['relationships']}\n"
            prompt += f"  Profile: {profile['profile']}\n"

        # (The final JSON output instructions will be appended in each planning method.)
        return prompt


    def update_progress(self, summary: str) -> None:
        """
        Update the current progress based on the agents' outputs.

        Args:
            summary (str): Summary of the latest iteration.
        """
        self.current_progress += f"\n{summary}"
        self.logger.debug(f"Updated progress: {self.current_progress}")

    def summarize_output(self, summary: str, task: str, output_format: str) -> Message:
        """
        Summarize the output of the agents.

        Args:
            summary (str): Summary of the latest iteration.

        Returns:
            str: The summarized output.
        """
        response, _ = model_prompting(
            llm_model=self.model,
            messages=[
                {
                    "role": "user",
                    "content": f"Summarize the output of the agents for the task: {task}\n\nNow here is some result of thr agent: {summary}, please analyze it. Return the final output into a json following the format: {output_format}",
                }
            ],
            return_num=1,
            max_token_num=2048,
            temperature=0.0,
            top_p=None,
            stream=None,
        )
        self.token_usage += token_counter(
            model=self.model,
            messages=[
                {
                    "role": "user",
                    "content": f"Summarize the output of the agents for the task: {task}\n\nNow here is some result of thr agent: {summary}, please analyze it. Return the final output into a json following the format: {output_format}",
                },
                {"role": "assistant", "content": response.content},
            ],
        )
        return response

    def decide_next_step(self, agents_results: List[Dict[str, Any]]) -> bool:
        """
        Decide whether to continue or terminate the simulation based on agents' results.

        Args:
            agents_results (List[Dict[str, Any]]): The results from all agents.

        Returns:
            bool: True to continue, False to terminate.
        """
        prompt = (
            "Based on the following agents' results, determine whether the overall task is completed.\n\n"
            f"Task Description:\n{self.task}\n\n"
            "Agents' Results:\n"
        )
        for result in agents_results:
            prompt += f"- {result}\n"[:500]

        prompt += (
            "\nRespond with a JSON object containing a single key 'continue' set to true or false.\n"
            "Sometimes the results may include a key 'success' with a value of true, but that only indicates the tool executed successfully, "
            "not that the task is complete.\n"
            "If there meets an error of the results and unfinished, please respond with a JSON object containing a single key 'continue' set to True.\n"
            "Analyze the results and decide whether the task should continue or be terminated.\n"
            "Example:\n"
            "{\n"
            '  "continue": true\n'
            "}"
        )

        messages = [{"role": "system", "content": prompt}]
        response = model_prompting(
            llm_model=self.model,
            messages=messages,
            return_num=1,
            max_token_num=256,
            temperature=0.3,
            top_p=1.0,
        )
        messages_for_token = messages + [
            {"role": "assistant", "content": response[0].content}
        ]
        self.token_usage += token_counter(model=self.model, messages=messages_for_token)
        try:
            # decision = json.loads(response[0].content if response[0].content else "")
            decision = json_parse(response[0].content)
            self.logger.debug(f"Received continuation decision: {decision}")
            return decision.get("continue", False)
        except json.JSONDecodeError as e:
            self.logger.error(f"Failed to parse JSON decision response: {e}")
            return False
