# SPDX-License-Identifier: Apache-2.0

"""Agent tools for step verification and recovery."""

from __future__ import annotations

from typing import Annotated, Any

import numpy as np
from pydantic import Field

from rua_harness.tools.declare_planner_tools import ToolResult, tool
from rua_harness.verification import contract
from rua_harness.verification.recovery import RecoveryPose


class VerificationTools:
    """Expose start-state, recovery and goal verification as planner tools."""

    def __init__(self, primitives: Any):
        self._primitives = primitives
        self._start: tuple[np.ndarray, np.ndarray, float] | None = None

    def _pose(self):
        raw = self._primitives.env.raw_obs()
        return (
            np.asarray(raw["robot0_eef_pos"], dtype=np.float64),
            contract.rotation_matrix(raw["robot0_eef_quat"]),
            contract.gripper_opening(raw["robot0_gripper_qpos"]),
        )

    @tool(readonly=True)
    def capture_start_pose(self) -> ToolResult:
        """Record the current hand pose and gripper opening as this episode's start state (recovery target)."""
        pos, rot, width = self._pose()
        self._start = (pos, rot, width)
        return ToolResult(data={"captured": True, "eef_pos": pos.round(4).tolist(), "gripper_opening": round(width, 4)})

    @tool(readonly=True)
    def check_start_state(self) -> ToolResult:
        """Check whether the hand is at the captured start pose with the gripper open."""
        if self._start is None:
            return ToolResult(data={"error": "no start pose captured; call capture_start_pose first"})
        pos, rot, width = self._pose()
        ok, message = contract.check(pos, rot, width, self._start[0], self._start[1])
        return ToolResult(
            data={
                "ok": ok,
                "message": message,
                "eef_pos": pos.round(4).tolist(),
                "gripper_opening": round(width, 4),
                "tolerances": {"pos_m": contract.POS_TOL, "rot_rad": contract.ROT_TOL, "open_width_m": contract.OPEN_WIDTH},
            }
        )

    @tool
    def recover_start(self, *, max_steps: Annotated[int, Field(ge=1, le=200)] = 80) -> ToolResult:
        """Drive the hand back to the captured start pose and open the gripper. Counts against the episode budget.

        Args:
            max_steps: Step budget for the recovery move (default 80).
        """
        if self._start is None:
            return ToolResult(data={"error": "no start pose captured; call capture_start_pose first"})
        start_pos, start_rot, _ = self._start
        move = RecoveryPose(start_pos, start_rot)
        steps = 0
        while steps < max_steps:
            pos, rot, width = self._pose()
            if move.done(pos, rot, width):
                break
            action = move.act(pos, rot)
            observation = self._primitives.env.step(action.tolist())[0]
            self._primitives.set_obs(observation)
            steps += 1
            if self._primitives.env.terminated or self._primitives.env.truncated:
                break
        pos, rot, width = self._pose()
        ok, message = contract.check(pos, rot, width, start_pos, start_rot)
        return ToolResult(
            data={
                "recovered": ok,
                "message": message,
                "steps_used": steps,
                "eef_pos": pos.round(4).tolist(),
                "gripper_opening": round(width, 4),
            }
        )

    @tool(readonly=True)
    def verify_goal(self, predicate: Annotated[list[str], Field(min_length=1)]) -> ToolResult:
        """Evaluate a LIBERO BDDL goal predicate on the simulator state.

        Args:
            predicate: Predicate terms, e.g. ["in","bowl_1","basket_1_contain_region"].
        """
        terms = [str(term) for term in predicate]
        try:
            result = self._primitives.env.eval_predicate(terms)
        except Exception as exception:
            return ToolResult(
                data={
                    "error": f"predicate verification unavailable: {exception}",
                    "fallback": "Use native termination (terminated=true) or image evidence.",
                    "terminated": self._primitives.env.terminated,
                }
            )
        return ToolResult(data={"predicate": terms, **result})

    @tool(readonly=True)
    def verification_status(self) -> ToolResult:
        """Report the current hand pose, start-state error and native episode status."""
        pos, rot, width = self._pose()
        data = {
            "eef_pos": pos.round(4).tolist(),
            "gripper_opening": round(width, 4),
            "terminated": bool(self._primitives.env.terminated),
            "truncated": bool(self._primitives.env.truncated),
        }
        if self._start is not None:
            ok, message = contract.check(pos, rot, width, self._start[0], self._start[1])
            data.update({"start_state_ok": ok, "start_state_message": message})
        return ToolResult(data=data)
