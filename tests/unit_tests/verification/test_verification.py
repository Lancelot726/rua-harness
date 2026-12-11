import numpy as np

from rua_harness.verification import contract
from rua_harness.verification.recovery import RecoveryPose
from rua_harness.verification.retry import RetryPolicy


def test_start_state_accepts_open_gripper_at_start():
    rot = np.eye(3)
    ok, message = contract.check(np.zeros(3), rot, 0.0775, np.zeros(3), rot)
    assert ok, message


def test_start_state_rejects_closed_gripper():
    rot = np.eye(3)
    ok, message = contract.check(np.zeros(3), rot, 0.0, np.zeros(3), rot)
    assert not ok
    assert "gripper" in message


def test_recovery_action_is_bounded_and_opens_gripper():
    action = RecoveryPose(np.zeros(3), np.eye(3)).act(np.array([0.4, 0.0, 0.2]), np.eye(3))
    assert action.shape == (7,)
    assert np.all(np.abs(action[:6]) <= 1.0)
    assert action[6] == -1.0


def test_retry_policy_requires_timeout_retries_and_budget():
    policy = RetryPolicy(step_timeout=160, max_retries=1, min_budget=160)
    assert not policy.should_retry(159, 0, 1000)
    assert not policy.should_retry(160, 1, 1000)
    assert not policy.should_retry(160, 0, 159)
    assert policy.should_retry(160, 0, 160)
