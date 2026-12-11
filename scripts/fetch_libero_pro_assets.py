"""Fetch the 16 LIBERO-PRO perturbation suites' BDDL and pruned init files."""

import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from liberopro.liberopro.benchmark import task_maps

BASES = ("libero_spatial", "libero_object", "libero_goal", "libero_10")
SUFFIXES = ("task", "swap", "lan", "object")
REPO = "datasets/zhouxueyang/LIBERO-Pro/resolve/main"

endpoint = os.environ.get("HF_ENDPOINT", "https://hf-mirror.com").rstrip("/")
root = Path(os.environ.get("LIBERO_PRO_ASSET_PATH", "/root/autodl-tmp/libero_pro_assets"))
WORKERS = int(os.environ.get("LIBERO_PRO_DOWNLOAD_WORKERS", "10"))


def fetch(item):
    target = root / item
    if target.is_file() and target.stat().st_size > 0:
        return "skip"
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".part")
    url = f"{endpoint}/{REPO}/{item}"
    for attempt in range(4):
        code = subprocess.run(
            ["curl", "-sSL", "--fail", "--max-time", "90", "-o", str(tmp), url],
            capture_output=True,
        ).returncode
        if code == 0 and tmp.is_file() and tmp.stat().st_size > 0:
            tmp.replace(target)
            return "ok"
        time.sleep(1 + attempt)
    return f"FAIL {item}"


def main():
    items = []
    for base in BASES:
        names = [task.bddl_file for task in task_maps[base].values()]
        for suffix in SUFFIXES:
            suite = f"{base}_{suffix}"
            for name in names:
                stem = name[:-5] if name.endswith(".bddl") else name
                items.append(f"bddl_files/{suite}/{stem}.bddl")
                items.append(f"init_files/{suite}/{stem}.pruned_init")
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        results = list(pool.map(fetch, items))
    ok = sum(r == "ok" for r in results)
    skip = sum(r == "skip" for r in results)
    bad = [r for r in results if r.startswith("FAIL")]
    print(f"fetched={ok} skipped={skip} failed={len(bad)} total={len(items)}", flush=True)
    for row in bad[:10]:
        print(row, flush=True)
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
