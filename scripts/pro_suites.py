"""Register the 16 LIBERO-PRO perturbation suites on the installed liberopro benchmark.

The PyPI package ``rlinf-liberopro`` only registers the original LIBERO suites.
This module adds ``{spatial,object,goal,10} x {task,swap,lan,object}`` and reads
each task's perturbed instruction from the BDDL ``:language`` tag, so the
perturbed prompt reaches both the env and the evaluator.
"""

import os
import re
import sys

_pkg = sys.modules[__package__]

_PERTURBATIONS = ("task", "swap", "lan", "object")
_BASES = ("libero_spatial", "libero_object", "libero_goal", "libero_10")
_LANGUAGE = re.compile(r"\(:language\s+(.+?)\)", re.S)


def _read_language(path):
    try:
        with open(path, encoding="utf-8") as handle:
            match = _LANGUAGE.search(handle.read())
    except OSError:
        return None
    return match.group(1).strip() if match else None


def _suite_tasks(suite, base_tasks):
    root = _pkg.get_libero_path("bddl_files")
    tasks = {}
    for task in base_tasks.values():
        language = _read_language(os.path.join(root, suite, task.bddl_file)) or task.language
        tasks[task.name] = _pkg.Task(
            name=task.name,
            language=language,
            problem=task.problem,
            problem_folder=suite,
            bddl_file=task.bddl_file,
            init_states_file=task.init_states_file,
        )
    return tasks


def _register(suite):
    base = suite.rsplit("_", 1)[0]
    base_tasks = _pkg.task_maps.get(base, {})
    if not base_tasks:
        return
    _pkg.task_maps[suite] = _suite_tasks(suite, base_tasks)

    def __init__(self, task_order_index=0, _name=suite):
        _pkg.Benchmark.__init__(self, task_order_index=task_order_index)
        self.name = _name
        self._make_benchmark()

    name = "LIBERO_" + suite[len("libero_"):].upper()
    cls = type(name, (_pkg.Benchmark,), {"__init__": __init__, "__module__": __name__})
    _pkg.register_benchmark(cls)


for _base in _BASES:
    for _suffix in _PERTURBATIONS:
        _suite = f"{_base}_{_suffix}"
        if _suite not in _pkg.BENCHMARK_MAPPING:
            _register(_suite)
