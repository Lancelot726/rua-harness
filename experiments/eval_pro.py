"""LIBERO-PRO evaluation: pure VLA, scripted harness, LLM harness."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any

import imageio.v2 as imageio
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

try:
    import _ds_patch  # noqa: F401,E402
except ModuleNotFoundError:
    pass

from environments.simulation.libero.planner_tools import arm_actions_and_observations as libero_tools
from environments.simulation.libero.register_robot_environment import get_toolkit, initialize_robot_runtime
from rua_harness.cli.run_planner_session import build_argument_parser
from rua_harness.dashboard.dashboard_events import NullDashboardEventSink
from rua_harness.environment_runtime import get_robot_spec
from rua_harness.planner.planner_interface import build_planner
from rua_harness.utils.run_logging import init_output_dir
from rua_harness.verification.retry import RetryPolicy
from rua_harness.verification.tools import VerificationTools

ARMS = ("vla", "scripted", "harness")
CLAUSE_SPLIT = re.compile(
    r"\s+(?:and|then)\s+(?=(?:put|place|pick|move|open|close|turn|push|stack|insert|lift)\b)",
    re.IGNORECASE,
)


class CountingEnv:
    """Forward the env client API while counting executed control steps."""

    def __init__(self, env: Any) -> None:
        self._env = env
        self.steps = 0

    def __getattr__(self, name: str) -> Any:
        return getattr(self._env, name)

    def reset(self, *args: Any, **kwargs: Any):
        self.steps = 0
        return self._env.reset(*args, **kwargs)

    def step(self, action: Any):
        result = self._env.step(action)
        self.steps += 1
        return result

    def chunk_step(self, actions: Any, *, return_all_frames: bool | None = None):
        want_all = self._env.return_all_frames if return_all_frames is None else return_all_frames
        observations, rewards, terminated, truncated, info = self._env.chunk_step(actions, return_all_frames=True)
        self.steps += len(observations)
        observation = observations if want_all else (observations[-1] if observations else self._env.last_obs)
        return observation, rewards, terminated, truncated, info


def parse_seeds(text: str | None, start: int, count: int) -> list[int]:
    if not text:
        return list(range(start, start + count))
    seeds: list[int] = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            low, high = part.split("-", 1)
            seeds.extend(range(int(low), int(high) + 1))
        else:
            seeds.append(int(part))
    return seeds


def split_clauses(text: str) -> list[str]:
    parts = [part.strip(" .") for part in CLAUSE_SPLIT.split(text) if part.strip(" .")]
    return parts or [text.strip()]


def safe_call(handler: Any, **kwargs: Any) -> dict:
    try:
        return dict(handler(**kwargs).data)
    except Exception as exception:
        return {"error": f"{type(exception).__name__}: {exception}"}


def save_video(path: Path, frames: list[Any], fps: int) -> None:
    if not frames:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    size = int(np.asarray(frames[0]).shape[0])
    imageio.mimsave(
        path,
        [np.asarray(frame)[..., :3] for frame in frames],
        fps=fps,
        codec="libx264",
        quality=7,
        pixelformat="yuv420p",
        macro_block_size=2 if size % 2 == 0 else 1,
    )


def load_suite(suite_name: str):
    from rua_harness.robot_runtime import libero_benchmark

    return libero_benchmark.get_benchmark(suite_name)()


def suite_language(suite: Any, task: int) -> str:
    try:
        return str(suite.get_task(task).language)
    except Exception:
        return ""


def run_vla(primitives: Any, env: CountingEnv, instruction: str, budget: int) -> dict:
    events: list[list[Any]] = []
    while env.steps < budget and not (env.terminated or env.truncated):
        result = safe_call(primitives.pi0_doubled, prompt=instruction, max_chunks=1)
        if result.get("error"):
            events.append([env.steps, f"vla error: {result['error']}"])
            break
    return {
        "plan": [instruction],
        "reached_step": 1 if env.terminated else 0,
        "events": events,
        "step_outcomes": [],
        "success": bool(env.terminated),
        "steps": env.steps,
    }


def run_scripted(
    primitives: Any,
    verification: VerificationTools,
    env: CountingEnv,
    instruction: str,
    budget: int,
    policy: RetryPolicy,
    recovery_steps: int,
) -> dict:
    plan = split_clauses(instruction)
    events: list[list[Any]] = []
    outcomes: list[dict] = []
    reached = 0
    safe_call(verification.capture_start_pose)
    check = safe_call(verification.check_start_state)
    if check.get("ok") is False:
        recovered = safe_call(verification.recover_start, max_steps=recovery_steps)
        events.append([env.steps, f"start state recovered in {int(recovered.get('steps_used', 0))} steps"])

    for index, clause in enumerate(plan):
        if env.terminated or env.truncated or env.steps >= budget:
            break
        retries = 0
        done = False
        while True:
            step_start = env.steps
            timed_out = False
            while True:
                if env.terminated or env.truncated:
                    done = bool(env.terminated)
                    break
                if env.steps >= budget or env.steps - step_start >= policy.step_timeout:
                    timed_out = True
                    break
                result = safe_call(primitives.pi0_doubled, prompt=clause, max_chunks=1)
                if result.get("error"):
                    events.append([env.steps, f"step {index}: vla error ({result['error']})"])
                    timed_out = True
                    break
            if done or env.terminated or env.truncated:
                break
            remaining = budget - env.steps
            if timed_out and policy.should_retry(env.steps - step_start, retries, remaining):
                retries += 1
                events.append([env.steps, f"step {index} timed out, retry {retries}"])
                recovered = safe_call(verification.recover_start, max_steps=recovery_steps)
                events.append([env.steps, f"recovered in {int(recovered.get('steps_used', 0))} steps"])
                continue
            events.append([env.steps, f"step {index} timed out, no retry"])
            break
        outcomes.append({"step": index, "done": bool(done), "attempts": retries})
        if done:
            reached = index + 1
            events.append([env.steps, f"step {index} done"])

    return {
        "plan": plan,
        "reached_step": reached,
        "events": events,
        "step_outcomes": outcomes,
        "success": bool(env.terminated),
        "steps": env.steps,
    }


def run_harness(
    *,
    args: argparse.Namespace,
    robot_spec: Any,
    env: CountingEnv,
    model: Any,
    episode_dir: Path,
    sink: Any,
    task: int,
    seed: int,
) -> dict:
    ep_args = argparse.Namespace(**vars(args))
    ep_args.task = task
    ep_args.seed = seed
    ep_args.output_dir = str(episode_dir)
    episode_dir.mkdir(parents=True, exist_ok=True)
    init_output_dir(episode_dir, verbose=False)
    toolkit = None
    result = None
    error = None
    started = time.time()
    try:
        config = robot_spec.parse_config(ep_args)
        toolkit = get_toolkit(
            runtime_kwargs={"env": env, "model": model, "sam3_client": None},
            dashboard_events=sink,
            config=config,
            mode="evaluation",
            state_output_dir=episode_dir,
        )
        prompt_vars = {**config.prompt_vars, "output_dir": episode_dir}
        system_prompt = robot_spec.prompts.render("system", variables=prompt_vars)
        user_message = robot_spec.prompts.render("user", variables=prompt_vars)
        planner = build_planner(
            args.planner,
            output_dir=episode_dir,
            recipe_tag=config.recipe_tag,
            robot_name="libero",
            base_url=args.base_url,
            model=args.model,
            memory_dir=config.prompt_vars.get("memory_dir"),
            max_tokens=args.max_tokens,
            planner_timeout_s=args.planner_timeout_s,
            reasoning_effort=args.reasoning_effort,
            codex_sandbox=args.codex_sandbox,
            claude_code_max_budget_usd=args.claude_code_max_budget_usd,
            dashboard_events=sink,
            no_images=args.no_images,
            interactive=False,
        )
        result = planner.solve(
            system_prompt=system_prompt,
            user_message=user_message,
            toolkit=toolkit,
            max_turns=args.max_turns,
            input_queue=None,
        )
        error = result.error
    except Exception as exception:
        error = f"{type(exception).__name__}: {exception}"
    finally:
        if toolkit is not None:
            try:
                toolkit.close()
            except Exception as exception:
                error = error or f"close failed: {type(exception).__name__}: {exception}"
    success = bool(env.terminated) or bool(toolkit.solved()) if toolkit is not None else bool(env.terminated)
    stats = result.stats if result is not None and isinstance(result.stats, dict) else {}
    finish_status = None
    if result is not None and isinstance(result.finish_result, dict):
        finish_status = result.finish_result.get("status")
    return {
        "plan": [],
        "reached_step": None,
        "events": [],
        "step_outcomes": [],
        "success": success,
        "steps": env.steps,
        "elapsed_s": round(time.time() - started, 1),
        "tool_calls": stats.get("tool_calls"),
        "input_tokens": stats.get("total_input_tokens"),
        "output_tokens": stats.get("total_output_tokens"),
        "finish_status": finish_status,
        "planner_error": error,
        "model": args.model,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = build_argument_parser()
    get_robot_spec("libero").add_cli_args(parser, use_dashboard=True)
    parser.add_argument("-h", "--help", action="help", default=argparse.SUPPRESS)
    group = parser.add_argument_group("LIBERO-PRO grid")
    group.add_argument("--suites", default="libero_object_swap,libero_10_task")
    group.add_argument("--tasks", default="0,1,2,3,4,5,6,7,8,9")
    group.add_argument("--seeds", default=None, help="e.g. 1000,1001")
    group.add_argument("--episodes-per-task", type=int, default=1)
    group.add_argument("--seed-start", type=int, default=1000)
    group.add_argument("--arms", default="vla,scripted,harness")
    group.add_argument("--episode-budget", type=int, default=520)
    group.add_argument("--step-timeout", type=int, default=160)
    group.add_argument("--recovery-steps", type=int, default=80)
    group.add_argument("--max-retries", type=int, default=1)
    group.add_argument("--video", action=argparse.BooleanOptionalAction, default=True)
    group.add_argument("--video-fps", type=int, default=20)
    group.add_argument("--resume", action=argparse.BooleanOptionalAction, default=True)
    group.add_argument("--shard-index", type=int, default=0)
    group.add_argument("--shard-count", type=int, default=1)
    return parser


def recorded_cells(raw_dir: Path, arms: list[str]) -> dict[str, set[tuple[str, int, int]]]:
    """Return the (suite, task, seed) cells already recorded per arm."""
    done: dict[str, set[tuple[str, int, int]]] = {}
    for arm in arms:
        cells: set[tuple[str, int, int]] = set()
        path = raw_dir / f"{arm}.jsonl"
        if path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if arm == "harness" and row.get("planner_error"):
                    continue
                cells.add((str(row.get("suite")), int(row.get("task_id", -1)), int(row.get("seed", -1))))
        done[arm] = cells
    return done


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.robot_name = "libero"
    if args.env_name is None:
        args.env_name = "libero"
    shard_count = max(1, args.shard_count)
    shard_index = args.shard_index % shard_count
    if args.reasoning_effort == "none" and args.planner == "api":
        args.reasoning_effort = "high"
    if args.max_episode_steps == 10000:
        args.max_episode_steps = args.episode_budget

    suites = [part.strip() for part in args.suites.split(",") if part.strip()]
    tasks = [int(part) for part in args.tasks.split(",") if part.strip()]
    seeds = parse_seeds(args.seeds, args.seed_start, args.episodes_per_task)
    arms = [part.strip().lower() for part in args.arms.split(",") if part.strip()]
    for arm in arms:
        if arm not in ARMS:
            parser.error(f"unknown arm {arm!r}; choose from {ARMS}")

    from environments.simulation.libero.robot_tasks.select_task_suite import resolve_libero_type

    os.environ.setdefault("LIBERO_TYPE", resolve_libero_type(suites[0], args.libero_type))
    out_root = Path(args.output_dir) if args.output_dir else ROOT / "results" / "pro_eval"
    sink = NullDashboardEventSink()
    robot_spec = get_robot_spec("libero")

    shard_tag = "" if shard_count == 1 else f"_s{shard_index}"
    out_root.mkdir(parents=True, exist_ok=True)
    vla_server_dir = out_root / f"vla_server{shard_tag}"
    vla_server_dir.mkdir(parents=True, exist_ok=True)
    vla_args = argparse.Namespace(**vars(args))
    vla_args.suite = suites[0]
    vla_args.task = tasks[0]
    vla_args.seed = seeds[0]
    vla_args.output_dir = str(vla_server_dir)
    policy_daemons, policy_kwargs = initialize_robot_runtime(vla_args, vla_server_dir, sink, {"vla"})
    model = policy_kwargs["model"]
    policy = RetryPolicy(step_timeout=args.step_timeout, max_retries=args.max_retries, min_budget=args.step_timeout)
    started = time.time()
    handles: dict[Path, Any] = {}
    cell_cursor = 0

    try:
        for suite_name in suites:
            suite_root = out_root / suite_name
            raw_dir = suite_root / "raw"
            raw_dir.mkdir(parents=True, exist_ok=True)
            (suite_root / "videos").mkdir(parents=True, exist_ok=True)
            done = recorded_cells(raw_dir, arms) if args.resume else {}
            handles = {arm: (raw_dir / f"{arm}.jsonl").open("a", encoding="utf-8") for arm in arms}
            suite = load_suite(suite_name)
            try:
                for seed in seeds:
                    for task in tasks:
                        instruction = suite_language(suite, task)
                        cell_index = cell_cursor
                        cell_cursor += 1
                        if cell_index % shard_count != shard_index:
                            continue
                        cell_done = all((suite_name, task, seed) in done.get(arm, set()) for arm in arms)
                        if args.resume and cell_done:
                            print(f"{suite_name} t{task} s{seed} skip (done)", flush=True)
                            continue
                        episode_dir = suite_root / "logs" / f"t{task}_s{seed}"
                        episode_dir.mkdir(parents=True, exist_ok=True)
                        ep_args = argparse.Namespace(**vars(args))
                        ep_args.suite = suite_name
                        ep_args.task = task
                        ep_args.seed = seed
                        ep_args.output_dir = str(episode_dir)
                        daemons, env_kwargs = initialize_robot_runtime(
                            ep_args, episode_dir, sink, {"env"}
                        )
                        env = CountingEnv(env_kwargs["env"])
                        try:
                            for arm in arms:
                                if args.resume and (suite_name, task, seed) in done.get(arm, set()):
                                    continue
                                arm_dir = episode_dir / arm
                                arm_dir.mkdir(parents=True, exist_ok=True)
                                arm_args = argparse.Namespace(**vars(args))
                                arm_args.suite = suite_name
                                arm_args.task = task
                                arm_args.seed = seed
                                arm_args.output_dir = str(arm_dir)
                                episode_started = time.time()
                                frames: list[Any] = []
                                if arm == "harness":
                                    row = run_harness(
                                        args=arm_args,
                                        robot_spec=robot_spec,
                                        env=env,
                                        model=model,
                                        episode_dir=arm_dir,
                                        sink=sink,
                                        task=task,
                                        seed=seed,
                                    )
                                    video = arm_dir / "episode.mp4"
                                    tag = "ok" if row["success"] else "fail"
                                    if video.is_file() and args.video:
                                        video.replace(suite_root / "videos" / f"t{task}_s{seed}_harness_{tag}.mp4")
                                else:
                                    primitives = libero_tools.LiberoPrimitives(
                                        env=env,
                                        model=model,
                                        sam3_client=None,
                                        check_cancelled=lambda: None,
                                        policy_kind="vla",
                                    )
                                    primitives.reset()
                                    if args.video:
                                        primitives.start_recording()
                                    if arm == "vla":
                                        row = run_vla(primitives, env, instruction, args.episode_budget)
                                    else:
                                        row = run_scripted(
                                            primitives,
                                            VerificationTools(primitives),
                                            env,
                                            instruction,
                                            args.episode_budget,
                                            policy,
                                            args.recovery_steps,
                                        )
                                    frames = primitives.stop_recording() if args.video else []
                                    if frames:
                                        tag = "ok" if row["success"] else "fail"
                                        try:
                                            save_video(
                                                suite_root / "videos" / f"t{task}_s{seed}_{arm}_{tag}.mp4",
                                                frames,
                                                args.video_fps,
                                            )
                                        except Exception as exception:
                                            print(f"[warn] video failed: {exception}", file=sys.stderr)
                                record = {
                                    **row,
                                    "suite": suite_name,
                                    "task_id": task,
                                    "seed": seed,
                                    "arm": arm,
                                    "instruction": instruction,
                                    "elapsed_s": round(time.time() - episode_started, 1),
                                }
                                handles[arm].write(json.dumps(record, ensure_ascii=False) + "\n")
                                handles[arm].flush()
                                print(
                                    f"{suite_name} t{task} s{seed} {arm} success={row['success']} "
                                    f"steps={row['steps']} elapsed={record['elapsed_s']}s "
                                    f"total={time.time() - started:.0f}s",
                                    flush=True,
                                )
                        finally:
                            for daemon in daemons:
                                daemon.stop()
            finally:
                for handle in handles.values():
                    handle.close()
                handles = {}
    finally:
        for handle in handles.values():
            handle.close()
        for daemon in policy_daemons:
            daemon.stop()

    print(f"wrote {out_root}")


if __name__ == "__main__":
    main()
