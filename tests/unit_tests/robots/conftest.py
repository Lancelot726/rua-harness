# SPDX-License-Identifier: Apache-2.0

"""为本目录的测试提供 fake_single_arm_primitives 等夹具。"""

from __future__ import annotations
import sys
import types
from dataclasses import make_dataclass
from typing import Any
import pytest
from rua_harness.tools import Tool, ToolResult


class FakeSingleArmPrimitives:
    """提供 LIBERO 和 RoboCasa 共用的无运行时原语接口。"""

    instances: list[FakeSingleArmPrimitives] = []

    def __init__(self, **kwargs: Any) -> None:
        self.kwargs = kwargs
        self.reset_calls = 0
        self.recording_started = False
        type(self).instances.append(self)

    def reset(self) -> dict[str, Any]:
        self.reset_calls += 1
        return {"success": True}

    def reset_episode(self, reason: str) -> dict[str, Any]:
        return {"success": True, "reason": reason}

    def start_recording(self) -> None:
        self.recording_started = True

    def recorded_frame_count(self) -> int:
        return 0

    def frame_slice(self, start: int) -> list[Any]:
        del start
        return []

    def stop_recording(self) -> list[Any]:
        return []

    def dump_success_criteria(self) -> str:
        return "offline success criteria"

    def segment(self, **kwargs: Any) -> dict[str, Any]:
        return {"segment": kwargs}

    @classmethod
    def for_robot(cls, primitives_type):
        """保留真实工具声明，仅替换物理执行。"""

        def operation(name):
            def handler(self, **kwargs):
                if name == "reset":
                    self.reset_calls += 1
                    return ToolResult(data={"success": True})
                return ToolResult(data={"operation": name, "arguments": kwargs})

            return handler

        declarations = {
            name: definition.with_handler(operation(definition.name)) for name, definition in vars(primitives_type).items() if isinstance(definition, Tool)
        }
        return type("Fake" + primitives_type.__name__, (cls,), {**declarations, "instances": []})


class FakeRealSenseCamera:
    """替代真实 RealSense 类，不访问硬件。"""


@pytest.fixture
def fake_single_arm_primitives() -> type[FakeSingleArmPrimitives]:
    FakeSingleArmPrimitives.instances.clear()
    return FakeSingleArmPrimitives


def fake_module(name: str, **attrs: Any) -> types.ModuleType:
    module = types.ModuleType(name)
    for key, value in attrs.items():
        setattr(module, key, value)
    return module


