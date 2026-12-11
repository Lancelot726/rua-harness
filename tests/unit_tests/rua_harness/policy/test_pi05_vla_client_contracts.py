# SPDX-License-Identifier: Apache-2.0

"""验证π0.5 LIBERO 观测编码、相机及状态约定。"""

import numpy as np
import pytest
from rua_harness.policy.pi05_vla_client import Pi05VLAClient


@pytest.fixture
def observation():
    return {
        "main_images": np.full((4, 5, 3), 1, dtype=np.uint8),
        "wrist_images": np.full((4, 5, 3), 2, dtype=np.uint8),
        "states": np.arange(7, dtype=np.float32),
        "task_descriptions": "pick the bowl",
    }


def test_libero_wire_keys_views_and_state(observation):
    encoded = Pi05VLAClient(None, embodiment="libero").encode_obs(observation)
    assert set(encoded) == {"main_images", "wrist_images", "extra_view_images", "states", "task_descriptions"}
    np.testing.assert_array_equal(encoded["main_images"], np.full((1, 4, 5, 3), 1))
    np.testing.assert_array_equal(encoded["wrist_images"], np.full((1, 4, 5, 3), 2))
    assert encoded["extra_view_images"] is None
    assert encoded["states"].dtype == np.float32
    np.testing.assert_array_equal(encoded["states"], [list(range(7))])
    assert encoded["task_descriptions"] == ["pick the bowl"]


@pytest.mark.parametrize("instruction,expected", [(None, ""), ("", ""), (123, "123")])
def test_libero_instruction_conversion(observation, instruction, expected):
    observation["task_descriptions"] = instruction
    assert Pi05VLAClient(None, embodiment="libero").encode_obs(observation)["task_descriptions"] == [expected]
    del observation["task_descriptions"]
    assert Pi05VLAClient(None, embodiment="libero").encode_obs(observation)["task_descriptions"] == [""]


@pytest.mark.parametrize("shape", [(4, 5), (1, 4, 5, 3)])
def test_libero_rejects_non_single_rgb_main_image(observation, shape):
    observation["main_images"] = np.zeros(shape, dtype=np.uint8)
    with pytest.raises(ValueError, match="expected"):
        Pi05VLAClient(None, embodiment="libero").encode_obs(observation)


def test_unknown_embodiment_is_rejected():
    with pytest.raises(ValueError, match="unknown pi05 client embodiment"):
        Pi05VLAClient(None, embodiment="unknown")
