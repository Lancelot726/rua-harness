#!/usr/bin/env bash
# Install LIBERO-PRO (rlinf-liberopro), register the 16 perturbation suites,
# and sync the authoritative HF bddl/init files. Idempotent.
set -euo pipefail

PY=${PY:-python}
PKG=${LIBERO_PRO_PACKAGE:-rlinf-liberopro==0.1.3}
ASSET=${LIBERO_PRO_ASSET_PATH:-/root/autodl-tmp/libero_pro_assets}
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

"$PY" -m pip install -q --no-deps -i https://pypi.tuna.tsinghua.edu.cn/simple "$PKG" \
  || "$PY" -m pip install -q --no-deps "$PKG"

PKG_ROOT=$("$PY" -c 'import os, liberopro.liberopro as core; print(os.path.dirname(os.path.abspath(core.__file__)))' | tail -n 1)
SITE_ROOT=$(dirname "$(dirname "$PKG_ROOT")")
echo "liberopro: $PKG_ROOT"

if ! grep -q "perturbation suites" "$PKG_ROOT/benchmark/__init__.py"; then
  rm -f "$PKG_ROOT/benchmark/pro_suites.py"
  ( cd "$SITE_ROOT" && patch -p1 --forward < "$HERE/liberopro_register_perturbations.patch" )
else
  echo "patch already applied"
fi

LIBERO_ROOT=$("$PY" -c 'import os, libero.libero as core; print(os.path.dirname(os.path.abspath(core.__file__)))' | tail -n 1)

bash "$HERE/patch_robosuite_compat.sh"
"$PY" "$HERE/patch_robosuite_compat.py" "$PKG_ROOT"

cp "$LIBERO_ROOT/envs/robots/mounted_panda.py" "$PKG_ROOT/envs/robots/"
cp "$LIBERO_ROOT/envs/robots/on_the_ground_panda.py" "$PKG_ROOT/envs/robots/"
rm -rf "$PKG_ROOT/envs/__pycache__" "$PKG_ROOT/envs/robots/__pycache__"
ln -sfn "$(readlink -f "$LIBERO_ROOT/assets")" "$PKG_ROOT/assets"

HF_ENDPOINT=${HF_ENDPOINT:-https://hf-mirror.com} LIBERO_PRO_ASSET_PATH="$ASSET" \
  "$PY" "$HERE/fetch_libero_pro_assets.py"

cp -a "$ASSET/bddl_files/." "$PKG_ROOT/bddl_files/"
cp -a "$ASSET/init_files/." "$PKG_ROOT/init_files/"

LIBERO_TYPE=pro "$PY" - <<'EOF'
import liberopro.liberopro.benchmark as bench
for name in ("libero_object_swap", "libero_object_task", "libero_10_swap", "libero_10_task"):
    suite = bench.get_benchmark(name)()
    print(name, "tasks=", suite.get_num_tasks(), "init=", len(suite.get_task_init_states(0)),
          "lang=", repr(suite.get_task(0).language))
EOF
