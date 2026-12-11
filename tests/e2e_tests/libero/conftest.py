# SPDX-License-Identifier: Apache-2.0

"""为本目录的测试提供 libero_scenario 夹具。"""

import os
from pathlib import Path
import pytest
from tests.e2e_tests.libero.libero_test_scenario import LiberoScenario


@pytest.fixture(scope="session")
def libero_scenario() -> LiberoScenario:
    return LiberoScenario(variant=os.environ["RUA_LIBERO_VARIANT"], output_dir=Path(os.environ["RUA_E2E_OUTPUT_DIR"]))
