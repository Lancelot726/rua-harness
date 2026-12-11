"""Summarize LIBERO-PRO results: rates, Wilson intervals, paired McNemar."""

from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path

ARMS = ("vla", "scripted", "harness")
LABELS = {"vla": "纯 VLA", "scripted": "脚本 harness", "harness": "LLM harness"}
PAIRS = (("vla", "scripted"), ("vla", "harness"), ("scripted", "harness"))


def wilson(successes: int, total: int, z: float = 1.96) -> list[float]:
    if total <= 0:
        return [0.0, 0.0]
    p = successes / total
    denom = 1 + z * z / total
    center = (p + z * z / (2 * total)) / denom
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    return [round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)]


def mcnemar_exact(b: int, c: int) -> float:
    n = b + c
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, k) for k in range(0, min(b, c) + 1)) / (2 ** n)
    return round(min(1.0, 2 * tail), 4)


def load_rows(raw_dir: Path, arm: str) -> list[dict]:
    path = raw_dir / f"{arm}.jsonl"
    if not path.is_file():
        return []
    rows: list[dict] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if arm == "harness" and row.get("planner_error"):
            continue
        rows.append(row)
    return rows


def arm_stats(rows: list[dict]) -> dict:
    total = len(rows)
    successes = sum(1 for row in rows if row.get("success"))
    steps = [int(row.get("steps") or 0) for row in rows]
    elapsed = [float(row.get("elapsed_s") or 0.0) for row in rows]
    success_steps = [int(row.get("steps") or 0) for row in rows if row.get("success")]
    tokens = [int(row.get("input_tokens") or 0) for row in rows if row.get("input_tokens") is not None]
    calls = [int(row.get("tool_calls") or 0) for row in rows if row.get("tool_calls") is not None]
    return {
        "n": total,
        "successes": successes,
        "rate": round(successes / total, 4) if total else 0.0,
        "wilson95": wilson(successes, total),
        "mean_steps": round(sum(steps) / total, 1) if total else 0.0,
        "mean_steps_success": round(sum(success_steps) / len(success_steps), 1) if success_steps else 0.0,
        "mean_elapsed_s": round(sum(elapsed) / total, 1) if total else 0.0,
        "mean_input_tokens": round(sum(tokens) / len(tokens), 0) if tokens else None,
        "mean_output_tokens": round(
            sum(int(row.get("output_tokens") or 0) for row in rows if row.get("output_tokens") is not None)
            / max(1, len([row for row in rows if row.get("output_tokens") is not None])),
            0,
        )
        if any(row.get("output_tokens") is not None for row in rows)
        else None,
        "mean_tool_calls": round(sum(calls) / len(calls), 1) if calls else None,
    }


def paired(rows_by_arm: dict[str, dict[tuple[str, int, int], bool]], left: str, right: str, suite: str | None) -> dict:
    keys = set(rows_by_arm.get(left, {})) & set(rows_by_arm.get(right, {}))
    if suite is not None:
        keys = {key for key in keys if key[0] == suite}
    b = sum(1 for key in keys if not rows_by_arm[left][key] and rows_by_arm[right][key])
    c = sum(1 for key in keys if rows_by_arm[left][key] and not rows_by_arm[right][key])
    return {"pairs": len(keys), left: b, right: c, "p": mcnemar_exact(b, c)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Summarize LIBERO-PRO evaluation records")
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[1] / "results" / "pro_eval"))
    parser.add_argument("--out", default=None)
    parser.add_argument("--arms", default=",".join(ARMS))
    args = parser.parse_args()
    root = Path(args.root)
    out = Path(args.out) if args.out else root
    out.mkdir(parents=True, exist_ok=True)
    arms = [part.strip() for part in args.arms.split(",") if part.strip()]
    suites = sorted(part.name for part in root.iterdir() if (part / "raw").is_dir())
    if not suites:
        raise SystemExit(f"no suites with raw records under {root}")

    summary: dict = {"root": str(root), "arms": arms, "suites": {}, "overall": {}}
    boolean_by_arm: dict[str, dict[tuple[str, int, int], bool]] = {arm: {} for arm in arms}
    all_rows: dict[str, list[dict]] = defaultdict(list)
    csv_lines = ["suite,arm,n,successes,rate,wilson_low,wilson_high,mean_steps,mean_steps_success,mean_elapsed_s,mean_input_tokens,mean_tool_calls"]

    for suite in suites:
        rows_by_arm = {arm: load_rows(root / suite / "raw", arm) for arm in arms}
        suite_stats = {}
        for arm in arms:
            rows = rows_by_arm[arm]
            stats = arm_stats(rows)
            suite_stats[arm] = stats
            all_rows[arm].extend(rows)
            for row in rows:
                boolean_by_arm[arm][(suite, int(row["task_id"]), int(row["seed"]))] = bool(row.get("success"))
            csv_lines.append(
                f"{suite},{arm},{stats['n']},{stats['successes']},{stats['rate']},"
                f"{stats['wilson95'][0]},{stats['wilson95'][1]},{stats['mean_steps']},"
                f"{stats['mean_steps_success']},{stats['mean_elapsed_s']},"
                f"{stats['mean_input_tokens'] if stats['mean_input_tokens'] is not None else ''},"
                f"{stats['mean_tool_calls'] if stats['mean_tool_calls'] is not None else ''}"
            )
        suite_stats["paired"] = {
            f"{left}_vs_{right}": paired(boolean_by_arm, left, right, suite) for left, right in PAIRS if left in arms and right in arms
        }
        per_task: dict[str, dict[str, dict]] = {}
        for task in sorted({int(row["task_id"]) for arm in arms for row in rows_by_arm[arm]}):
            per_task[str(task)] = {
                arm: {
                    "n": sum(1 for row in rows_by_arm[arm] if int(row["task_id"]) == task),
                    "successes": sum(1 for row in rows_by_arm[arm] if int(row["task_id"]) == task and row.get("success")),
                }
                for arm in arms
            }
        suite_stats["per_task"] = per_task
        summary["suites"][suite] = suite_stats

    for arm in arms:
        stats = arm_stats(all_rows[arm])
        summary["overall"][arm] = stats
        csv_lines.append(
            f"all,{arm},{stats['n']},{stats['successes']},{stats['rate']},"
            f"{stats['wilson95'][0]},{stats['wilson95'][1]},{stats['mean_steps']},"
            f"{stats['mean_steps_success']},{stats['mean_elapsed_s']},"
            f"{stats['mean_input_tokens'] if stats['mean_input_tokens'] is not None else ''},"
            f"{stats['mean_tool_calls'] if stats['mean_tool_calls'] is not None else ''}"
        )
    summary["overall"]["paired"] = {
        f"{left}_vs_{right}": paired(boolean_by_arm, left, right, None) for left, right in PAIRS if left in arms and right in arms
    }

    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "summary.csv").write_text("\n".join(csv_lines) + "\n", encoding="utf-8")

    lines = ["# LIBERO-PRO 评测汇总", ""]
    lines.append("成功率、Wilson 95% 区间、平均步数与配对 McNemar 精确检验。harness 组含 DeepSeek 规划器在环调用。")
    lines.append("")
    for suite in suites:
        lines.append(f"## 套件 {suite}")
        lines.append("")
        lines.append("| 组 | 回合 | 成功 | 成功率 | Wilson 95% | 平均步数 | 成功回合步数 | 平均耗时(s) | 平均输入token | 平均工具调用 |")
        lines.append("|---|---|---|---|---|---|---|---|---|---|")
        for arm in arms:
            s = summary["suites"][suite][arm]
            lines.append(
                f"| {LABELS.get(arm, arm)} | {s['n']} | {s['successes']} | {s['rate']:.1%} | "
                f"[{s['wilson95'][0]:.1%}, {s['wilson95'][1]:.1%}] | {s['mean_steps']} | "
                f"{s['mean_steps_success']} | {s['mean_elapsed_s']} | "
                f"{'-' if s['mean_input_tokens'] is None else int(s['mean_input_tokens'])} | "
                f"{'-' if s['mean_tool_calls'] is None else s['mean_tool_calls']} |"
            )
        lines.append("")
        lines.append("| 配对 | 对数 | 前组失败/后组成功 | 前组成功/后组失败 | McNemar p |")
        lines.append("|---|---|---|---|---|")
        for name, result in summary["suites"][suite]["paired"].items():
            left, right = name.split("_vs_")
            lines.append(f"| {name} | {result['pairs']} | {result[left]} | {result[right]} | {result['p']:.4f} |")
        lines.append("")
        lines.append("| 任务 | " + " | ".join(LABELS.get(arm, arm) for arm in arms) + " |")
        lines.append("|---|" + "---|" * len(arms))
        for task, stats in summary["suites"][suite]["per_task"].items():
            cells = [f"{stats[arm]['successes']}/{stats[arm]['n']}" for arm in arms]
            lines.append(f"| t{task} | " + " | ".join(cells) + " |")
        lines.append("")
    lines.append("## 全部套件合计")
    lines.append("")
    lines.append("| 组 | 回合 | 成功 | 成功率 | Wilson 95% | 平均步数 | 平均耗时(s) |")
    lines.append("|---|---|---|---|---|---|---|")
    for arm in arms:
        s = summary["overall"][arm]
        lines.append(
            f"| {LABELS.get(arm, arm)} | {s['n']} | {s['successes']} | {s['rate']:.1%} | "
            f"[{s['wilson95'][0]:.1%}, {s['wilson95'][1]:.1%}] | {s['mean_steps']} | {s['mean_elapsed_s']} |"
        )
    lines.append("")
    for name, result in summary["overall"]["paired"].items():
        left, right = name.split("_vs_")
        lines.append(
            f"- {name}：配对 {result['pairs']} 对，{result[left]} 个回合仅 {left} 成功，"
            f"{result[right]} 个回合仅 {right} 成功，McNemar 精确检验 p={result['p']:.4f}。"
        )
    lines.append("")
    lines.append("说明：harness 组若出现接口错误（如余额不足），该回合写入 planner_error，不计入统计。")
    (out / "pro_eval.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"wrote {out / 'summary.json'}")
    print(f"wrote {out / 'summary.csv'}")
    print(f"wrote {out / 'pro_eval.md'}")


if __name__ == "__main__":
    main()
