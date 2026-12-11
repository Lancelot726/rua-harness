"""Port robosuite>=1.5 API changes into an installed liberopro package."""

import sys
from pathlib import Path

root = Path(sys.argv[1])

EDITS = [
    (
        "envs/bddl_base_domain.py",
        "from robosuite.environments.manipulation.single_arm_env import SingleArmEnv",
        "from robosuite.environments.manipulation.manipulation_env import ManipulationEnv",
    ),
    (
        "envs/bddl_base_domain.py",
        "class BDDLBaseDomain(SingleArmEnv):",
        "class BDDLBaseDomain(ManipulationEnv):",
    ),
    (
        "envs/robots/__init__.py",
        "from robosuite.robots.single_arm import SingleArm",
        "from robosuite.robots import FixedBaseRobot",
    ),
    ("envs/robots/__init__.py", ": SingleArm,", ": FixedBaseRobot,"),
    ("envs/robots/__init__.py", ": SingleArm}", ": FixedBaseRobot}"),
    ("envs/bddl_base_domain.py", 'mount_types="default",', 'base_types="default",'),
    (
        "envs/env_wrapper.py",
        "        self.env.seed(seed)",
        "        # robosuite 1.5 takes the seed in the constructor and exposes it as an attribute.\n"
        "        if callable(getattr(self.env, \"seed\", None)):\n"
        "            self.env.seed(seed)\n"
        "            return\n"
        "        import numpy as _np\n"
        "\n"
        "        self.env.seed = seed\n"
        "        self.env.rng = _np.random.default_rng(seed)",
    ),
    (
        "envs/env_wrapper.py",
        "        controller_configs = suite.load_controller_config(default_controller=controller)",
        "        # robosuite 1.5 nests the arm controller inside a composite config.\n"
        "        robot_name = robots[0] if isinstance(robots, (list, tuple)) else robots\n"
        "        controller_configs = suite.load_composite_controller_config(\n"
        "            controller=None, robot=robot_name\n"
        "        )\n"
        "        if controller is not None:\n"
        "            for part_cfg in controller_configs.get(\"body_parts\", {}).values():\n"
        "                part_cfg[\"type\"] = controller",
    ),
]

for rel, old, new in EDITS:
    path = root / rel
    text = path.read_text()
    if old in text:
        path.write_text(text.replace(old, new))
        print("patched", rel, "|", old.splitlines()[0][:60])
    else:
        print("skip  ", rel, "|", old.splitlines()[0][:60])
