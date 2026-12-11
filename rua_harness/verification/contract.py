# SPDX-License-Identifier: Apache-2.0

"""Start-state contract for a VLA skill.

A VLA skill is trained to start from the scene's initial pose (hand at the
episode start pose, gripper open). The harness checks this contract before a
step and recovers only when it fails.
"""

from __future__ import annotations

import numpy as np
from scipy.spatial.transform import Rotation

POS_TOL = 0.02  # m
ROT_TOL = 0.10  # rad
OPEN_WIDTH = 0.07  # m, sum of finger joint displacements (fully open ~0.0775)


def rotation_matrix(quat_xyzw) -> np.ndarray:
    """Convert an xyzw quaternion to a 3x3 rotation matrix."""
    return Rotation.from_quat(np.asarray(quat_xyzw, dtype=np.float64)).as_matrix()


def gripper_opening(qpos) -> float:
    """Finger opening from the gripper joint positions."""
    return float(np.abs(np.asarray(qpos, dtype=np.float64)).sum())


def check(pos, rot, width, start_pos, start_rot) -> tuple[bool, str]:
    """Compare the current pose with the recorded start pose."""
    pos_err = float(np.linalg.norm(np.asarray(pos) - np.asarray(start_pos)))
    rot_err = float(np.linalg.norm(Rotation.from_matrix(np.asarray(start_rot) @ np.asarray(rot).T).as_rotvec()))
    problems = []
    if pos_err > POS_TOL:
        problems.append(f"hand {100 * pos_err:.1f} cm from start pose")
    if rot_err > ROT_TOL:
        problems.append(f"hand turned {rot_err:.2f} rad from start pose")
    if width < OPEN_WIDTH:
        problems.append(f"gripper not open ({1000 * width:.0f} mm)")
    return not problems, "; ".join(problems)
