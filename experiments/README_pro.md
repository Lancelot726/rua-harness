# LIBERO-PRO 评测说明

本目录下的评测只做推理，不训练、不改动 π0.5 权重。评测集采用 LIBERO-PRO 扰动版本，共三组：

| 组名 | 含义 |
|---|---|
| vla | 纯 VLA。π0.5 直接读取扰动后的任务语言并执行，不使用大模型与 harness。 |
| scripted | 脚本 harness。按语言把任务拆成若干子句，逐句调用 VLA，带起点检查、恢复与一次重试。不使用大模型。 |
| harness | 完整 harness。DeepSeek 规划器在环内规划，VLA 作为工具，可调用图像、反投影、校验、记忆等工具。 |

## 一、服务器准备

一条命令完成安装、补丁、数据集与自检：

```bash
cd /root/autodl-tmp/work/rua-harness
export LIBERO_TYPE=pro
export LIBERO_PRO_ASSET_PATH=/root/autodl-tmp/libero_pro_assets
bash scripts/install_libero_pro_plus.sh
```

脚本做四件事：

1. 安装 `rlinf-liberopro==0.1.3`（清华镜像，`--no-deps`，不改动已装的 `libero`）。
2. 打补丁 `scripts/liberopro_register_perturbations.patch`，注册 16 个扰动套件（spatial/object/goal/10 各乘 task/swap/lan/object），任务语言读取 BDDL 的 `:language`。
3. 用 HF 镜像下载数据集 `zhouxueyang/LIBERO-Pro` 的 bddl_files 与 init_files。
4. 把资源并入安装包，并打印四个套件的任务数、初始状态数与首条语言，用于自检。

补丁按安装位置（site-packages 下的 `liberopro/liberopro`）应用；重装 `rlinf-liberopro` 后需重跑本脚本。

## 二、运行评测

```bash
cd /root/autodl-tmp/work/rua-harness
export MUJOCO_GL=egl LIBERO_TYPE=pro LIBERO_PRO_ASSET_PATH=/root/autodl-tmp/libero_pro_assets
bash run_pro.sh
```

默认规模：两个套件（libero_object_swap、libero_10_task），每个套件 10 个任务、1 个种子（1000），三组共 60 个回合。仓库保存的评测记录把 `libero_object_swap` 扩到每个任务 3 个种子（30 个回合），`libero_10_task` 保持每个任务 1 个种子（10 个回合），每组 40 个回合；两个套件可以分别指定 `--suites` 和 `--episodes-per-task` 运行。可用参数调整：

- `--suites` 套件列表，逗号分隔。
- `--tasks` 任务号，默认 0 到 9。
- `--seeds` 或 `--episodes-per-task`，默认种子 1000。
- `--arms` 默认三组全跑，可只跑 `vla,harness`。
- `--episode-budget` 每回合控制步上限，默认 520。
- `--no-video` 关闭录像。

评测支持断点续跑：默认 `--resume`，已写入 JSONL 的（套件、任务、种子、组）会跳过。

## 三、输出结构

```
results/pro_eval/
├── <套件>/
│   ├── raw/{vla,scripted,harness}.jsonl   每组逐回合记录
│   ├── videos/t*_s*_<组>_ok|fail.mp4      每组逐回合录像
│   └── logs/t*_s*/                         回合工件、harness 推理日志
├── summary.json
├── summary.csv
└── pro_eval.md                             中文汇总报告
```

汇总：

```bash
python experiments/summarize_pro.py --root results/pro_eval
```

## 四、注意事项

1. DeepSeek 余额不足时 harness 组会写入 `planner_error`，汇总时自动剔除，不计入成功率。充值后用同样的命令重跑即可补齐。
2. 关闭图像输入用 `--no-images`，仅影响 harness 组，可用于对照实验。
3. 两个套件的物理桌面不同：`libero_object_swap` 为低桌（eef 高度约 0.26），`libero_spatial_swap` 为厨房桌（约 1.17）。当前两套件为 object 与 10_task，环境服务会按套件自动切换。
4. VLA 服务只启动一次并跨回合复用；每个回合单独启动环境服务，三组共用同一初始状态，保证配对可比。
