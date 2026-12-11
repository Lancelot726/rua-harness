# SPDX-License-Identifier: Apache-2.0

"""Retry and budget policy for verified steps."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RetryPolicy:
    """Decide when a stalled step is retried from its start state."""

    step_timeout: int = 160
    max_retries: int = 1
    min_budget: int = 160

    def should_retry(self, elapsed: int, used: int, remaining_budget: int) -> bool:
        """Retry only after a timeout, while retries and budget remain."""
        return elapsed >= self.step_timeout and used < self.max_retries and remaining_budget >= self.min_budget
