# SPDX-License-Identifier: Apache-2.0

"""Example step plans for LIBERO-Long tasks.

Each step carries a BDDL goal predicate used by the verifier. These are
control examples; the LLM planner can emit the same structure at runtime.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PlanStep:
    instruction: str
    predicate: tuple | None = None


PLANS: dict[int, list[PlanStep]] = {
    0: [
        PlanStep("pick up the alphabet soup and place it in the basket", ("in", "alphabet_soup_1", "basket_1_contain_region")),
        PlanStep("pick up the tomato sauce and place it in the basket", ("in", "tomato_sauce_1", "basket_1_contain_region")),
    ],
    2: [
        PlanStep("turn on the stove", ("turnon", "flat_stove_1")),
        PlanStep("put the moka pot on the stove", ("on", "moka_pot_1", "flat_stove_1_cook_region")),
    ],
    8: [
        PlanStep("put the moka pot on the stove", ("on", "moka_pot_1", "flat_stove_1_cook_region")),
        PlanStep("put the black bowl on the stove", ("on", "akita_black_bowl_1", "flat_stove_1_cook_region")),
    ],
}
