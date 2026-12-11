# SPDX-License-Identifier: Apache-2.0

"""通过实际服务验证环境、感知、动作模型等真实组件。"""

import pytest
from tests.e2e_tests.environment_test_helpers import publish_check
from tests.e2e_tests.libero.libero_test_scenario import LiberoScenario


def test_environment_component(libero_scenario: LiberoScenario) -> None:
    _, result = libero_scenario.environment
    publish_check("libero_environment_component", result)


def test_environment_action(libero_scenario: LiberoScenario) -> None:
    publish_check("libero_environment_action", libero_scenario.environment_action)


def test_pi05_component(libero_scenario: LiberoScenario) -> None:
    if libero_scenario.variant != "pro":
        pytest.skip("shared Pi0.5 component is covered by LIBERO-PRO")
    _, result = libero_scenario.pi05
    publish_check("pi05_component", result)


def test_sam3_component(libero_scenario: LiberoScenario) -> None:
    if libero_scenario.variant != "pro":
        pytest.skip("shared SAM3 component is covered by LIBERO-PRO")
    publish_check("sam3_component", libero_scenario.sam3)


def test_move_to_yaw_component(libero_scenario: LiberoScenario) -> None:
    publish_check("libero_move_to_yaw", libero_scenario.move_to_yaw)
