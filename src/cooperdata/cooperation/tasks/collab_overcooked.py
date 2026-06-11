"""Collab-Overcooked task harness.

This harness adapts the existing Collab-Overcooked runtime
(``Collab-Overcooked/src/main.py``) into the cooperation framework.

Unlike ``asym_grid`` and ``name_game``, rollout here is delegated to
the external game loop. We then translate the produced statistics JSON
into the shared :class:`Trajectory` format.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from cooperdata.cooperation.harness import TaskHarness
from cooperdata.cooperation.registry import register_task
from cooperdata.cooperation.task import CoopTask
from cooperdata.cooperation.rollouts import turn_taking
from cooperdata.cooperation.trajectory import Trajectory, Turn
import datetime
import os
import sys
print(sys.path)
sys.path.append(str(Path(__file__).parent / "collab_overcooked_utils"))

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent.parent.parent.parent / ".env")
#print("OPENAI_API_KEY:", os.environ.get("OPENAI_API_KEY"))

from collab.modules import Module #, statistics_dict, turn_statistics_dict
from collab.collab import LLMAgents

from overcooked_ai_py.mdp.actions import Direction, Action
from overcooked_ai_py.planning.planners import MediumLevelPlanner, NO_COUNTERS_PARAMS
from overcooked_ai_py.utils import load_dict_from_file, load_pickle
from overcooked_ai_py.mdp.overcooked_mdp import OvercookedGridworld, OvercookedState
from overcooked_ai_py.mdp.overcooked_env import OvercookedEnv
from overcooked_ai_py.agents.agent import AgentGroup
import os

ORDER_FILES = ['4_sliced_eggplant_and_chickpea_stew.txt', '2_baked_pumpkin_slices.txt', '5_mashed_potato_and_pea_patty.txt', '1_boiled_egg.txt', '5_mashed_sweet_potato_and_bean_patty.txt', '5_mashed_cauliflower_and_lentil_patty.txt', '6_romaine_lettuce_pea_and_tomato_patty.txt', '5_mashed_carrot_and_chickpea_patty.txt', '3_baked_pumpkin_soup.txt', '6_taro_bean_and_bell_pepper_patty.txt', '2_boiled_corn_slices.txt', '6_potato_carrot_and_onion_patty.txt', '1_boiled_sweet_potato.txt', '2_boiled_potato_slices.txt', '4_sliced_bell_pepper_and_corn_stew.txt', '2_boiled_green_bean_slices.txt', '5_mashed_broccoli_and_bean_patty.txt', '6_sweet_potato_spinach_and_mushroom_patty.txt', '3_baked_potato_soup.txt', '4_sliced_bell_pepper_and_lentil_stew.txt', '2_baked_potato_slices.txt', '1_boiled_mushroom.txt', '3_baked_carrot_soup.txt', '3_baked_mushroom_soup.txt', '3_baked_bell_pepper_soup.txt', '1_baked_sweet_potato.txt', '1_baked_bell_pepper.txt', '6_zucchini_green_pea_and_onion_patty.txt', '4_sliced_pumpkin_and_chickpea_stew.txt', '4_sliced_zucchini_and_chickpea_stew.txt']
ORDERS = [f[2:-4] for f in ORDER_FILES]
PROMPT_DIR = os.path.join(Path(__file__).parent, "collab_overcooked_utils/prompts")

def combine_statistic_dict(dict1, dict2, map, score):
    # use yellow to print
    # print("[yellow]" + str(dict1["full_traj"]))
    # print("[blue]" + str(dict2["full_traj"]))
    rs = dict1
    rs["actions"].append(dict2["actions"][0])
    rs["map"] = map
    rs["statistical_data"]["score"] = score
    rs["statistical_data"]["communication"][1] = dict2["statistical_data"]["communication"][1]
    rs["statistical_data"]["error"][1] = dict2["statistical_data"]["error"][1]
    rs["statistical_data"]["error_correction"][1] = dict2["statistical_data"]["error_correction"][1]
    rs["content"]["observation"][1] = dict2["content"]["observation"][1]
    rs["content"]["reflection"][1] = dict2["content"]["reflection"][1]
    rs["content"]["content"][1] = dict2["content"]["content"][1]
    rs["content"]["action_list"][1] = dict2["content"]["action_list"][1]
    rs["partner_full_traj"] = dict2["full_traj"].copy()
    return rs

def make_agent(alg: str, mdp, layout, **gptargs):
    MLAM_PARAMS = {
        "start_orientations": False,
        "wait_allowed": True,
        "counter_goals": [],
        "counter_drop": [],
        "counter_pickup": [],
        "same_motion_goals": True,
    }
    counter_locations = mdp.get_counter_locations()
    MLAM_PARAMS["counter_goals"] = counter_locations
    MLAM_PARAMS["counter_drop"] = counter_locations
    MLAM_PARAMS["counter_pickup"] = counter_locations
    mlam = MediumLevelPlanner.from_pickle_or_compute(mdp, MLAM_PARAMS, force_compute=True).ml_action_manager
    agent = LLMAgents(mlam, layout, **gptargs)
    agent.set_mdp(mdp)
    return agent


def check_recipe_parse(order):
    recipe_name_list = os.listdir(PROMPT_DIR+'/recipe/') 
    for r in recipe_name_list:
        if order in r.lower():
            return True
    return False

def _repo_root() -> Path:
	# src/cooperdata/cooperation/tasks/collab_overcooked.py -> repo root
	return Path(__file__).resolve().parents[4]


def _collab_src() -> Path:
	return _repo_root() / "Collab-Overcooked" / "src"

@register_task("collab_overcooked")
class CollabOvercookedHarness(TaskHarness):
    """Adapter harness for Collab-Overcooked's `main.py` runtime."""

    def __init__(self) -> None:
        pass

    def generate(self, *, seed: int = 0, instance_id: str | None = None, **_: Any) -> CoopTask:
        # main.py does not currently expose a seed knob; we still keep it in
        # metadata for reproducible instance bookkeeping at the framework level.
        order = ORDERS[seed % len(ORDERS)]
        layout = "new_env"

        return CoopTask(
            instance_id=instance_id or f"instance_{seed:04d}",
            task_name=self.task_name,
            agents=["chef", "assistant"],
            system_prompts={
                "chef": "",
                "assistant": "",
            },
            public_obs={
                "layout": layout,
                "order": order,
            },
            solution={},
            metadata={},
        )

    def grade(self, task: CoopTask, proposal: Any) -> tuple[bool, float]:
        return proposal["success"], proposal["turns"]

    def rollout(
        self,
        task: CoopTask,
        *,
        models: dict[str, str],
        max_turns: int = 16,
        **_: Any,
    ) -> Trajectory:
        statistics_dict = {
            "total_timestamp": [],
            "total_order_finished": [],
            "total_score": 0,
            "total_action_list": [[], []],
            "content": [],
        }

        layout = task.public_obs["layout"]
        order = task.public_obs["order"]
        mdp = OvercookedGridworld.from_layout_name(layout)
        if check_recipe_parse(order):
            mdp.start_order_list = [order]
            mdp.one_task_mode = True

        actor_list = ['chef','assistant']       
        agents_list = []
        stop_reason = "max_turns"
        for i in range(2):
            agent = make_agent("LLMPair", mdp, layout, model=models[actor_list[i]], retrival_method="recent_k", K=0,actor=actor_list[i])
            agents_list.append(agent)

        team = AgentGroup(*agents_list)
        team.reset()
        r_total = 0

        current_time = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        save_dir = f"logs/collab_overcooked/{task.instance_id}"
        if not os.path.exists(save_dir):
            os.makedirs(save_dir)
        filename = f"{save_dir}/original.json"

        traj = Trajectory.new(
            task_name=task.task_name,
            instance_id=task.instance_id,
            agents=task.agents,
            models=models,
        )

        env = OvercookedEnv(mdp, horizon=100)
        env.reset()

        for t in range(max_turns):
            s_t = env.state
            # print(s_t.timestep, env.t)
            print(f'\n>>>>>>>>>>>>>time: {t}<<<<<<<<<<<<<<<<<<<<<\n')
            map = env.mdp.state_string(s_t).replace('ø', 'o')
            print(map)   
            a_t, ingredient_for_pickup = team.joint_action(s_t) 
            print(a_t)
            dialogue_t = team.reset_dialogue()
            print(f"\n-----------Controller-----------\n")    
            print(f"action: P0 {Action.to_char(a_t[0])} | P1 {Action.to_char(a_t[1])}")
            parm = ingredient_for_pickup
            obs, reward, done, env_info = env.step(a_t, parm)
            ml_actions = obs.ml_actions
            skills = f""
            for i, ml_action in enumerate(ml_actions):
                if ml_action == None:
                    continue
                skills += f"P{i} finished <{ml_action}>. "
            print(skills)

            r_total += reward
            if reward>0:
                statistics_dict['total_order_finished'].append(s_t.current_k_order[0])
                team.agents[1].teammate_ml_actions.append({'timestamp':t,'action':"deliver_soup()"})
            print("[red]" + f'r: {reward} | total: {r_total}\n\n')
            print(f"P0's real behavior: {team.agents[1].teammate_ml_actions}")
            print(f"P1's real behavior: {team.agents[0].teammate_ml_actions}")


            #save statistics 
            turn_statistics_dict_agent0 = team.agents[0].turn_statistics_dict
            turn_statistics_dict_agent1 = team.agents[1].turn_statistics_dict

            turn_statistics_dict_both = combine_statistic_dict(turn_statistics_dict_agent0, turn_statistics_dict_agent1, map, reward)

            statistics_dict['total_timestamp'].append(t)
            statistics_dict['total_score'] = r_total
            statistics_dict['total_action_list'][0] = team.agents[1].teammate_ml_actions
            statistics_dict['total_action_list'][1] = team.agents[0].teammate_ml_actions
            statistics_dict['content'].append(turn_statistics_dict_both)
            #statistics_dict['end_time'] = time.strftime("%Y-%m-%d %H:%M:%S")
            with open(filename, 'w') as f:
                json.dump(statistics_dict, f, indent=4)
            
            if reward != 0:
#                print("Task successed!")
                stop_reason = "solved"
                break
        # #Human-eval: set task failed message
        # if variant['gpt_model'] == "human":
        #     for a in range(len(team.agents)):
        #         output_to_port(f"agent{a}","Fail to finish task in time!",mission="fail",port=variant['local_server_api'])
        # print(f"Episode {i+1}/{episode}: {r_total}\n====\n\n")
        # results.append(r_total)
        all_trajs = []
        for content in statistics_dict['content']:
            all_trajs.extend(content["full_traj"].copy())
            all_trajs.extend(content["partner_full_traj"].copy())
        # sort all_trajs by timestamp
        all_trajs.sort(key=lambda x: x["Timestamp"])
        for turn in all_trajs:
            traj.turns.append(
                Turn(speaker=turn["Agent_id"].lower(), content=turn["Messages"][-1]["content"], action=turn["action"].copy(), cost_usd=turn["costss_num"])
            )
            traj.total_cost_usd += turn["costss_num"]

        traj.stop_reason = stop_reason
        last_proposal = {"success": r_total > 0, "turns": 1 - (t + 1) / max_turns}
        traj.correct, traj.score = self.grade(task, last_proposal)
        # Hand each agent's full message history to the writer so it can emit
        # cooperbench-shaped per-agent traj files.
        # Chef history
        traj.histories = {
            "chef": [],
            "assistant": [],
        }
        for agent_role in task.agents:
            for turn in all_trajs:
                if turn["Agent_id"].lower() != agent_role:
                    continue
                if traj.histories[agent_role] == []:
                    traj.histories[agent_role].append(turn["Messages"][0].copy())
                turn["Messages"][1]["content"] = turn["Messages"][1]["content"].replace("<input>", "")
                traj.histories[agent_role].append(turn["Messages"][1].copy())
                turn["Messages"][2]["timestamp"] = turn["Timestamp"]
                traj.histories[agent_role].append(turn["Messages"][2].copy())
        return traj