# SPDX-License-Identifier: Apache-2.0

"""验证APX 模型服务与动作推理接口。

Offline contracts for APXInf policy selection and RUA-Harness RPC."""

import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from types import ModuleType, SimpleNamespace
import numpy as np
import pytest
from rua_harness.policy.apxinf_vla_server import ApxInfVLAFacade
from rua_harness.policy.pi05_vla_client import Pi05VLAClient
from rua_harness.utils.manage_background_processes import pick_free_port
from rua_harness.utils.rpc import RpcError, make_rpc_client, wait_for_ready


@pytest.fixture
def loaded_facade(monkeypatch, tmp_path):
    (tmp_path / "norm_stats.json").write_text("{}")
    calls = []
    policy = SimpleNamespace(
        image_keys=("base", "wrist"),
        prompt_key="prompt",
        state_key=None,
        action_dim=7,
        action_horizon=10,
        infer=lambda obs: calls.append(obs) or {"actions": np.ones((10, 7))},
        close=lambda: calls.append("closed"),
    )
    loader = ModuleType("apxinf_robo.presets")

    def load(robot, path, **kwargs):
        assert robot == "franka_libero"
        calls.append((path, kwargs))
        return policy

    loader.build_robot_policy = load
    monkeypatch.setitem(sys.modules, loader.__name__, loader)
    facade = ApxInfVLAFacade(model_path=str(tmp_path), embodiment="libero")
    yield facade, policy, calls
    facade.close()


def test_client_server_returns_five_actions_with_explicit_stats(loaded_facade):
    facade, _, calls = loaded_facade
    path, kwargs = calls[0]
    assert kwargs["norm_stats"] == path + "/norm_stats.json"
    assert kwargs["action_horizon"] == 10
    assert kwargs["num_flow_steps"] == 5
    assert kwargs["num_views"] == 2
    assert kwargs["discrete_state"] is False

    class Rpc:
        def call(self, method, args=(), timeout_s=None):
            return facade._dispatch(method, args, {})

    image = np.zeros((16, 16, 3), dtype=np.uint8)
    pi05_vlaclient = Pi05VLAClient(Rpc(), embodiment="libero")
    actions = pi05_vlaclient.predict({
        "main_images": image,
        "wrist_images": image.copy(),
        "states": np.zeros(8),
        "task_descriptions": "put the soup in the basket",
    })
    assert actions.shape == (5, 7)
    assert actions.dtype == np.float32
    assert calls[-1]["prompt"] == "put the soup in the basket"
    np.testing.assert_array_equal(calls[-1]["base"], image)
    assert facade._dispatch("vla.status", (), {}) == {"action_chunk": 5}


@pytest.mark.parametrize("shape", [(7,), (10, 6), (4, 7), (11, 7), (1, 10, 7)])
def test_invalid_action_shape_is_rejected(loaded_facade, shape):
    facade, policy, _ = loaded_facade
    policy.infer = lambda obs: {"actions": np.zeros(shape)}
    with pytest.raises(ValueError, match="invalid APXInf actions"):
        facade.predict({})


@pytest.mark.parametrize("value", [np.nan, np.inf, -np.inf])
def test_nonfinite_actions_are_rejected(loaded_facade, value):
    facade, policy, _ = loaded_facade
    policy.infer = lambda obs: {"actions": np.full((10, 7), value)}
    with pytest.raises(ValueError, match="invalid APXInf actions"):
        facade.predict({})


def test_missing_stats_fail_before_loading_engine(tmp_path):
    with pytest.raises(FileNotFoundError, match="normalization statistics"):
        ApxInfVLAFacade(model_path=str(tmp_path), embodiment="libero")


def test_training_mode_is_rejected(loaded_facade):
    facade, _, _ = loaded_facade
    with pytest.raises(ValueError, match="eval mode only"):
        facade.predict({}, {"mode": "train"})


def test_close_is_idempotent(loaded_facade):
    facade, _, calls = loaded_facade
    facade.close()
    facade.close()
    assert calls.count("closed") == 1


@pytest.mark.parametrize("transport", ["http", "socket"])
def test_rpc_predict_stays_on_loading_thread_and_closes(loaded_facade, transport):
    facade, policy, calls = loaded_facade
    owner = threading.get_ident()
    expected = np.arange(70, dtype=np.float32).reshape(10, 7)
    main = np.arange(48, dtype=np.uint8).reshape(4, 4, 3)
    wrist = main + 50

    def infer(obs):
        assert threading.get_ident() == owner
        np.testing.assert_array_equal(obs["base"], main)
        np.testing.assert_array_equal(obs["wrist"], wrist)
        assert obs["prompt"] == "pick the can"
        return {"actions": expected}

    def close():
        assert threading.get_ident() == owner
        calls.append("closed")

    policy.infer = infer
    policy.close = close
    port = pick_free_port()

    def request():
        rpc_client = make_rpc_client(f"{transport}://127.0.0.1:{port}")
        try:
            wait_for_ready(rpc_client, timeout_s=5)
            pi05_vlaclient = Pi05VLAClient(rpc_client, embodiment="libero")
            assert pi05_vlaclient.status() == {"action_chunk": 5}
            observation = {"main_images": main, "wrist_images": wrist, "states": np.zeros(8), "task_descriptions": "pick the can"}
            with pytest.raises(RpcError, match="eval mode only"):
                pi05_vlaclient.predict(observation, {"mode": "train"})
            actions = pi05_vlaclient.predict(observation)
            np.testing.assert_array_equal(actions, expected[:5])
            assert actions.dtype == np.float32
        finally:
            try:
                rpc_client.call("shutdown", timeout_s=2)
            except Exception:
                # Also release serve if the transport failed before readiness.
                facade._shutdown_event.set()
                raise
            finally:
                rpc_client.close()

    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(request)
        facade.serve(transport=transport, host="127.0.0.1", port=port)
        future.result(timeout=10)
    assert calls.count("closed") == 1


def test_help_and_discovery_do_not_import_apxinf():
    code = """
import importlib.abc
import runpy
import sys

class RejectApxInf(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] in {"apxinf", "apxinf_py", "apxinf_robo"}:
            raise AssertionError("unexpected optional import: " + fullname)

sys.meta_path.insert(0, RejectApxInf())
import rua_harness
from rua_harness.cli.run_planner_session import build_argument_parser
build_argument_parser()
sys.argv = ["apxinf_vla_server", "--help"]
runpy.run_module("rua_harness.policy.apxinf_vla_server", run_name="__main__")
"""
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "--embodiment" in result.stdout


