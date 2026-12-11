# SPDX-License-Identifier: Apache-2.0

"""按需加载仿真和动作模型使用的第三方接口。"""

from typing import Any

runtime_interfaces = {
    "Camera": ("rlinf.robotics.parts.cameras", "Camera"),
    "CameraInfo": ("rlinf.robotics.parts.cameras", "CameraInfo"),
    "Cluster": ("rlinf.scheduler", "Cluster"),
    "ComponentPlacement": ("rlinf.scheduler", "ComponentPlacement"),
    "InferenceHTTPClient": ("rlinf.utils.http_client", "InferenceHTTPClient"),
    "LiberoEnv": ("rlinf.envs.sim.libero.libero_env", "LiberoEnv"),
    "Worker": ("rlinf.scheduler", "Worker"),
    "convert_llm": ("rlinf.utils.ckpt_convertor.openpi.jax_to_openpi", "convert_llm"),
    "convert_projections": ("rlinf.utils.ckpt_convertor.openpi.jax_to_openpi", "convert_projections"),
    "convert_siglip": ("rlinf.utils.ckpt_convertor.openpi.jax_to_openpi", "convert_siglip"),
    "copy_norm_stats": ("rlinf.utils.ckpt_convertor.openpi._core", "copy_norm_stats"),
    "libero_benchmark": ("rlinf.envs.sim.libero.utils", "benchmark"),
    "load_jax_parameters": ("rlinf.utils.ckpt_convertor.openpi.jax_to_openpi", "_load_jax_params"),
    "load_openpi_model": ("rlinf.models.embodiment.openpi", "get_model"),
    "prepare_actions_for_libero": ("rlinf.envs.action_utils", "prepare_actions_for_libero"),
    "save_safetensors": ("rlinf.utils.ckpt_convertor.openpi._core", "save_safetensors"),
    "write_config_json": ("rlinf.utils.ckpt_convertor.openpi._core", "write_config_json"),
}


def __getattr__(name: str) -> Any:
    """仅在调用方请求接口时导入对应后端。"""
    if name not in runtime_interfaces:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    module_name, attribute = runtime_interfaces[name]
    module = __import__(module_name, fromlist=[attribute])
    return getattr(module, attribute)
