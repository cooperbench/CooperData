import os
import re
from typing import Any, Dict

from ruamel.yaml import YAML

from marble.llms.model_prompting import model_prompting


def create_solution_handler(
    env, task_description: str, model_name: str, file_path: str = "solution.py"
) -> Dict[str, Any]:
    """
    Creates solution.py file and generates content based on task description.

    The generated code will include inline comments explaining the file,
    and the final output will be enclosed in a Markdown code block with the language
    specified as python. Only the code within the code block (without the markdown markers)
    will be stored in the file.

    Args:
        env: The environment instance.
        task_description (str): Task description.
        model_name (str): Name of the LLM model to use.
        file_path (str): File path, defaults to solution.py.

    Returns:
        Dict[str, Any]: Result of the operation.
    """
    file_path = "solution.py"
    full_path = os.path.join(env.workspace_dir, file_path)
    print("SOLUTION_FILE_PATH:", full_path)
    if os.path.exists(full_path):
        return {
            "success": False,
            "error-msg": f"Solution file already exists at {full_path}. Operation aborted.",
        }

    config_path = "marble/configs/coding_config/coding_config.yaml"
    if not os.path.exists(config_path):
        return {
            "success": False,
            "error-msg": f"Config file not found at {config_path}",
        }

    yaml = YAML()
    with open(config_path, "r", encoding="utf-8") as f:
        config = yaml.load(f)

    full_task_description = config["task"]["content"]

    requirements_start = "1. Implementation requirements:\n"
    requirements_end = "\n\n2. Project structure:"
    requirements = full_task_description[
        full_task_description.find(requirements_start)
        + len(requirements_start) : full_task_description.find(requirements_end)
    ].strip()

    os.makedirs(env.workspace_dir, exist_ok=True)

    system_prompt = (
        "You are a Python developer. Create a solution based on the following task description.\n"
        "Your code should be clean, well-documented, and follow Python best practices.\n"
        "Include explanations of the code and its functionality as inline comments within the code.\n"
        "Your final output must be enclosed in a markdown code block with the language specified as python.\n"
        "Ensure that nothing besides the code is inside the markdown code block.\n"
        f"Task Description:\n{full_task_description}\n\n"
        f"Implementation Requirements:\n{requirements}\n"
    )

    user_prompt = "Please write the complete Python code for this task."

    response = model_prompting(
        model_name,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        return_num=1,
        max_token_num=4096,
        temperature=0.0,
    )[0]

    code_content = response.content

    code_block_match = re.search(r"```python(.*?)```", code_content, re.DOTALL)
    if code_block_match:
        code_content = code_block_match.group(1).strip()
    else:
        code_content = code_content.strip()

    with open(full_path, "w") as file:
        file.write(code_content)

    return {
        "success": True,
        "message": f"Solution file created at {full_path}",
        "code": code_content,
    }


def register_coder_actions(env):
    """
    Register coding-related actions in the environment.
    """
    env.register_action(
        "create_solution",
        handler=lambda **kwargs: create_solution_handler(env, **kwargs),
        description={
            "type": "function",
            "function": {
                "name": "create_solution",
                "description": "Creates solution.py file and generates content based on task description",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "task_description": {
                            "type": "string",
                            "description": "Description of the task (will be read from config file)",
                        },
                        "model_name": {
                            "type": "string",
                            "description": "Name of the LLM model to use",
                            "default": "gpt-3.5-turbo",
                        },
                    },
                    "required": ["task_description", "model_name"],
                    "additionalProperties": False,
                },
            },
        },
    )