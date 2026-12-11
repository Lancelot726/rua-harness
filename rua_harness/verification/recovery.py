# SPDX-License-Identifier: Apache-2.0

"""Scripted recovery to the skill's start pose.

The move goes through the robot's own operational-space controller: open the
gripper, rise to the start height, then return to the start position and
orientation. Every step counts against the episode budget.
"""

from __future__ import annotations

import numpy as np
from scipy.spatial.transform import Rotation

POS_TOL = 0.01  # m
ROT_TOL = 0.05  # rad
MAX_STEPS = 80
OPEN = -1.0  # LIBERO gripper command: -1 open, +1 close
OPEN_WIDTH_OPEN = 0.07


class RecoveryPose:
    """Relative 7-d actions that return the hand to a recorded pose."""

    def __init__(self, target_pos, target_rot):
        self.target_pos = np.asarray(target_pos, dtype=np.float64)
        self.target_rot = np.asarray(target_rot, dtype=np.float64)
        self.steps = 0
        self.phase = "rise"

    def act(self, pos, rot) -> np.ndarray:
        pos = np.asarray(pos, dtype=np.float64)
        if self.phase == "rise":
            goal = np.array([pos[0], pos[1], max(pos[2], self.target_pos[2])])
            if goal[2] - pos[2] < POS_TOL:
                self.phase = "return"
        if self.phase == "return":
            goal = self.target_pos
        dp = np.clip((goal - pos) / 0.05, -1, 1)
        drot = np.clip(Rotation.from_matrix(self.target_rot @ np.asarray(rot).T).as_rotvec() / 0.5, -1, 1)
        self.steps += 1
        return np.concatenate([dp, drot, [OPEN]]).astype(np.float32)

    def done(self, pos, rot, width) -> bool:
        pos_err = float(np.linalg.norm(self.target_pos - np.asarray(pos)))
        rot_err = float(np.linalg.norm(Rotation.from_matrix(self.target_rot @ np.asarray(rot).T).as_rotvec()))
        at_pose = pos_err < POS_TOL and rot_err < ROT_TOL and width >= OPEN_WIDTH_OPEN
        return (self.phase == "return" and at_pose) or self.steps >= MAX_STEPS
