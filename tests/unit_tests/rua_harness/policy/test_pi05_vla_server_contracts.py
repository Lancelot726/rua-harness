# SPDX-License-Identifier: Apache-2.0

"""验证π0.5 服务端模型配置、CLI、预测与 RPC 约定。"""

import numpy as np
import pytest
from rua_harness.policy.am_facade_base import BaseVLAFacade
from rua_harness.policy.pi05_vla_server import PI05_EMBODIMENTS, Pi05VLAFacade, build_model_cfg


def test_vla_prediction_follows_shared_component_rpc_contract(monkeypatch):
    import sys
    from types import ModuleType
    import torch

    calls = []

    class Model:
        def cuda(self):
            return self

        def eval(self):
            return self

        def predict_action_batch(self, obs, mode):
            calls.append(mode)
            return torch.ones((1, 5, 7)), None

    def get_model(cfg, torch_dtype):
        assert cfg.openpi_data.repo_id == "test/dataset"
        assert cfg.pi05 is True
        assert cfg.openpi.task == "eval"
        assert cfg.openpi.model_action_dim == 32
        assert cfg.openpi.paligemma_variant == "gemma_2b"
        assert cfg.openpi.action_expert_variant == "gemma_300m"
        assert cfg.action_dim == 7 and cfg.num_action_chunks == 5
        assert cfg.openpi.config_name == "pi05_libero"
        assert cfg.openpi.num_images_in_input == 2
        return Model()

    loader = ModuleType("rlinf.models.embodiment.openpi")
    loader.get_model = get_model
    monkeypatch.setitem(sys.modules, loader.__name__, loader)
    facade = Pi05VLAFacade(model_path="/unused/checkpoint", embodiment="libero", repo_id="test/dataset")
    try:
        assert calls == []
        actions = facade._dispatch("vla.predict", ({},), {"options": {"mode": "eval"}})
        assert actions.shape == (1, 5, 7) and actions.dtype == np.float32
        assert calls == ["eval"]
    finally:
        facade.close()


def test_cli_forwards_model_configuration(monkeypatch):
    import sys
    from types import SimpleNamespace
    from rua_harness.policy import pi05_vla_server as server

    received = {}
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "pi05_vla_server",
            "--embodiment",
            "libero",
            "--model-path",
            "/checkpoint",
            "--repo-id",
            "test/dataset",
            "--norm-stats-path",
            "/stats",
            "--port",
            "6000",
        ],
    )

    def facade(**kwargs):
        received.update(kwargs)
        return SimpleNamespace(serve=lambda **options: received.update(options))

    monkeypatch.setattr(server, "Pi05VLAFacade", facade)
    server.main()
    assert received["embodiment"] == "libero"
    assert received["repo_id"] == "test/dataset"
    assert received["norm_stats_path"] == "/stats"
    assert received["port"] == 6000


def test_libero_preset_keeps_existing_defaults():
    model_cfg = build_model_cfg("/checkpoint", PI05_EMBODIMENTS["libero"])
    assert model_cfg.pi05 is True
    assert model_cfg.openpi.task == "eval"
    assert model_cfg.openpi.config_name == "pi05_libero"
    assert model_cfg.action_dim == 7
    assert model_cfg.num_action_chunks == model_cfg.openpi.action_chunk == 5
    assert model_cfg.openpi.num_images_in_input == 2
    assert model_cfg.openpi.model_action_dim == 32
    assert model_cfg.openpi.paligemma_variant == "gemma_2b"
    assert model_cfg.openpi.action_expert_variant == "gemma_300m"
    assert model_cfg.openpi.train_expert_only is True
    assert model_cfg.openpi.detach_critic_input is None
    assert "openpi_data" not in model_cfg


def test_shared_pi05_health_and_model_metadata_are_separate():
    facade = Pi05VLAFacade.__new__(Pi05VLAFacade)
    facade._embodiment = "libero"
    BaseVLAFacade.__init__(facade)
    assert facade._dispatch("healthz", (), {}) == {"status": "ok"}
    with pytest.raises(ValueError, match="unknown RPC method"):
        facade._dispatch("vla.get_model_meta", (), {})
