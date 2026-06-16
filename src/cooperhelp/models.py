from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel


class FailurePoint(BaseModel):
    last_received_message: str | None
    final_edit_path: str | None
    turn_index: int


class RegressionCase(BaseModel):
    repo: str
    task_id: int
    feature1_id: int
    feature2_id: int
    model: str
    run_name: str
    agent1_traj_path: Path
    agent2_patch_path: Path
    failure_point: FailurePoint | None = None
    agent2_traj_path: Path | None = None
    agent2_failure_point: FailurePoint | None = None


class Memo(BaseModel):
    case: RegressionCase
    content: str
    model_used: str
    error_category: str | None = None


class RerunResult(BaseModel):
    case: RegressionCase
    memo: str
    agent1_patch: str
    agent2_patch: str
    traj_path: Path
    cost: float
    status: str


class SynthesisResult(BaseModel):
    case: RegressionCase
    memo: str
    traj_path: Path
    trim_turn: int
    edit_turns_added: int
    status: str
