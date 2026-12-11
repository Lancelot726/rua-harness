"""Instantiate one LIBERO-PRO env without the VLA server for fast debugging."""

import os

os.environ.setdefault("MUJOCO_GL", "egl")
os.environ.setdefault("LIBERO_TYPE", "pro")

import liberopro.liberopro as core  # noqa: E402

from liberopro.liberopro.envs.env_wrapper import ControlEnv  # noqa: E402

bddl = os.path.join(
    core.get_libero_path("bddl_files"),
    "libero_object_swap",
    "pick_up_the_alphabet_soup_and_place_it_in_the_basket.bddl",
)
env = ControlEnv(bddl, camera_heights=256, camera_widths=256)
env.seed(1000)
obs = env.reset()
print("ENV_OK obs_keys=", sorted(obs.keys())[:6], "step", env.env.timestep if hasattr(env.env, "timestep") else "?")
env.close()
print("DONE")
