# SPDX-License-Identifier: Apache-2.0

"""将 LIBERO 观测编码为 π0.5 输入，发送预测请求并移除返回的批次维度。"""

from __future__ import annotations
from typing import Any
import numpy as np
from rua_harness.policy.am_client_base import BaseVLAClient

# Obs encoder registry


def batch_views(views: Any, *, allow_multiple: bool = False) -> np.ndarray | None:
    """将可选相机图像转换为 uint8 并添加批次维度。"""
    if views is None:
        return None
    array = np.asarray(views)
    valid_ndims = (3, 4) if allow_multiple else (3,)
    if array.ndim not in valid_ndims:
        expected = "[H,W,3] or [N,H,W,3]" if allow_multiple else "[H,W,3]"
        raise ValueError(f"expected {expected} image, got shape {array.shape}")
    return array.astype(np.uint8)[None]


def encode_obs_libero(env_obs: dict) -> dict:
    """将单环境 LIBERO 观测编码为 OpenPI 批量输入。"""

    main = np.asarray(env_obs["main_images"])
    if main.ndim != 3:
        raise ValueError(f"expected [H,W,3] image, got shape {main.shape}")
    return {
        "main_images": main.astype(np.uint8)[None],
        "wrist_images": batch_views(env_obs.get("wrist_images")),
        "extra_view_images": batch_views(env_obs.get("extra_view_images")),
        "states": np.asarray(env_obs["states"], dtype=np.float32)[None],
        "task_descriptions": [str(env_obs.get("task_descriptions") or "")],
    }


# 客户端与服务端必须注册相同的机器人编码和平台。
_ENCODE_OBS: dict[str, Any] = {
    "libero": encode_obs_libero,
}


# Client


class Pi05VLAClient(BaseVLAClient):
    """通过 RPC 调用 Pi0.5，并按机器人类型编码观测。"""

    def __init__(self, client, *, embodiment: str):
        super().__init__(client)
        if embodiment not in _ENCODE_OBS:
            raise ValueError(f"unknown pi05 client embodiment: {embodiment!r}; registered={list(_ENCODE_OBS)}")
        self._embodiment = embodiment

    def encode_obs(self, env_obs: dict) -> dict:
        """选择机器人对应的观测编码器。"""
        return _ENCODE_OBS[self._embodiment](env_obs)

    def status(self, *, timeout_s: float = 10) -> dict[str, Any]:
        """通过模型状态接口读取预测动作块长度。"""
        return self._client.call("vla.status", timeout_s=timeout_s)

    def predict(self, env_obs: dict, options: dict | None = None) -> np.ndarray:
        """编码观测并请求预测，移除批次维度后返回动作。"""
        openpi_obs = self.encode_obs(env_obs)
        actions = np.asarray(super().predict(openpi_obs, options))
        return actions[0]
