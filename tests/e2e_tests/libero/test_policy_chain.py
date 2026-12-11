# SPDX-License-Identifier: Apache-2.0

"""通过实际服务验证公开 CLI 到动作执行、记录和退出的完整链路。"""

import pytest
from tests.e2e_tests.environment_test_helpers import publish_check
from tests.e2e_tests.libero.libero_test_scenario import LiberoScenario


def test_policy_chain(libero_scenario: LiberoScenario) -> None:
    if libero_scenario.variant != "pro":
        pytest.skip("shared LIBERO policy chain is covered by LIBERO-PRO")
    publish_check("libero_policy_chain", libero_scenario.policy_chain)
