#!/usr/bin/env bash
# robosuite>=1.5 removed SingleArmEnv; liberopro still imports it.
# Standard libero already uses ManipulationEnv, so map one to the other.
set -euo pipefail

PY=${PY:-python}
PKG_ROOT=$("$PY" -c 'import os, liberopro.liberopro as core; print(os.path.dirname(os.path.abspath(core.__file__)))' | tail -n 1)
F="$PKG_ROOT/envs/bddl_base_domain.py"

if grep -q "single_arm_env" "$F"; then
  sed -i 's|from robosuite.environments.manipulation.single_arm_env import SingleArmEnv|from robosuite.environments.manipulation.manipulation_env import ManipulationEnv|' "$F"
  sed -i 's|class BDDLBaseDomain(SingleArmEnv):|class BDDLBaseDomain(ManipulationEnv):|' "$F"
  rm -rf "$PKG_ROOT/envs/__pycache__"
  echo "patched $F"
else
  echo "env compat already applied"
fi

R="$PKG_ROOT/envs/robots/__init__.py"
if grep -q "robosuite.robots.single_arm" "$R"; then
  sed -i 's|from robosuite.robots.single_arm import SingleArm|from robosuite.robots import FixedBaseRobot|' "$R"
  sed -i 's|: SingleArm|: FixedBaseRobot|g' "$R"
  rm -rf "$PKG_ROOT/envs/robots/__pycache__"
  echo "patched $R"
else
  echo "robots compat already applied"
fi
