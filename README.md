# RUA-Harness

**面向机器人长任务的 Agent 执行框架。**

## 功能一览

| 功能 | 说明 | 代码位置 |
| :--- | :--- | :--- |
| 任务规划 | 把一句话任务拆成多个步骤 | `rua_harness/planner/` |
| 工具调用 | 统一注册工具，支持外部工具接入 | `rua_harness/tools/` |
| 技能库 | 把视觉-语言-动作模型（VLA）和基础动作当作可调用技能 | `rua_harness/policy/`、`environments/simulation/libero/planner_tools/` |
| 记忆 | 保存任务计划和每轮执行记录 | `rua_harness/memory/` |
| 执行验证 | 检查技能起点、检查步骤目标是否达成 | `rua_harness/verification/` |
| 失败恢复 | 回到技能起点、超时重试、控制剩余步数 | `rua_harness/verification/` |
| 观测 | 相机画面、深度图、物体定位 | `environments/simulation/libero/robot_observations/`、`toolkits/` |
| 记录 | 保存执行过程，可在网页中回放 | `rua_harness/dashboard/`、`rua_harness/session/` |
| 环境 | LIBERO、MuJoCo（仿真） | `environments/simulation/libero/` |

## 运行范围

本项目只做 MuJoCo 与 LIBERO 系列（含 LIBERO-PRO 扰动集）的仿真评测。仓库中的环境接入只有 LIBERO 一套，评测流程、结果文件与演示均围绕它展开。

## 整体流程

```mermaid
flowchart LR
    U[任务指令] --> P[规划器<br/>拆分步骤]
    P --> T[工具调度<br/>调用工具]
    T --> S[技能层<br/>VLA/基础动作]
    S --> E[仿真器<br/>MuJoCo/LIBERO]
    E --> O[观测<br/>画面/关节状态]
    O --> V[验证<br/>起点 + 目标]
    V -->|通过| N[进入下一步]
    V -->|失败| R[恢复<br/>回起点/重试]
    R --> T
    N --> P
    O --> M[记忆与执行记录]
```

### 一个步骤如何执行

每一步都按以下顺序处理，不能只发送动作就判定完成：

1. **检查起点**：机械臂的末端位置、姿态和夹爪开合，需要符合技能训练时的起始状态。
2. **执行动作**：调用 VLA 或基础动作完成这一步。
3. **检查结果**：在仿真器中检查目标条件是否成立，例如“物体已经在篮子里”。条件需要连续保持若干控制步，才认为完成。
4. **失败处理**：超过规定步数仍未完成时，按剩余步数决定重试或放弃。重试前先把机械臂带回起点。

恢复动作由机械臂自身的控制器完成，不瞬移，也不重置整个场景。恢复消耗的步数计入本回合总步数。

## 快速开始

运行环境：Linux、Python 3.10 至 3.12、NVIDIA GPU（LIBERO 仿真需要）。

```bash
uv venv --python 3.11
source .venv/bin/activate
uv pip install -e ".[libero]"
rua --env libero --help
```

LIBERO-PRO 评测还需要安装扰动集，步骤见 `experiments/README_pro.md`。配置规划模型和 LIBERO 资源后启动：

```bash
export OPENAI_API_KEY='<密钥>'
rua --env libero --libero-type pro --suite libero_object_swap --task 0 --seed 1000 \
  --planner api --model openai-chat:deepseek-flash \
  --base-url https://api.deepseek.com/v1 \
  --output-dir logs/task0
```

带网页监控界面启动：

```bash
rua --env libero --libero-type pro --suite libero_object_swap --task 0 --seed 1000 \
  --planner api --model openai-chat:deepseek-flash \
  --base-url https://api.deepseek.com/v1 \
  --dashboard --dashboard-language zh-cn
```

`claude_code`、`codex` 等命令行规划器也可以使用，替换 `--planner` 和 `--model` 即可。

### 验证工具的用法

LIBERO 环境会自动注册以下工具，规划器可以直接调用：

| 工具 | 是否移动机械臂 | 说明 |
| :--- | :---: | :--- |
| `capture_start_pose` | 否 | 记录当前末端位置、姿态和夹爪开度，作为本回合的技能起点 |
| `check_start_state` | 否 | 检查机械臂是否在起点附近（位置误差 2 厘米、姿态误差 0.10 弧度、夹爪张开） |
| `recover_start` | 是 | 回到记录的起点并张开夹爪，默认最多 80 步 |
| `verify_goal` | 否 | 检查任务目标条件是否成立 |
| `verification_status` | 否 | 汇总当前位置、起点误差和回合状态 |

推荐顺序：回合开始时记录起点；每个技能执行前检查起点，不符合就先恢复；技能结束后检查目标；超时则重试。

LIBERO 环境同时注册 `view_env_state`、`view_camera_meta`、`back_project`、`segment` 等感知工具。规划器可以从相机图像和深度图定位物体，不需要读取仿真器中的物体坐标。

## 参考结果

本节结果来自 `results/pro_eval/` 中保存的评测记录，由 `experiments/eval_pro.py` 生成、`experiments/summarize_pro.py` 汇总。评测只做推理，不训练，不修改 π0.5 权重。

评测设置：

- 测试集：LIBERO-PRO 扰动版本，包含两个套件。`libero_object_swap` 有 10 个任务，每个任务 3 个种子，共 30 个回合；`libero_10_task` 有 10 个任务，每个任务 1 个种子，共 10 个回合。两个套件合计 40 个回合。
- 策略：冻结的 π0.5（`pi05_libero_conv` 检查点）。
- 三组对照使用相同的初始状态，按回合配对比较。
  - 纯 VLA：π0.5 直接执行任务指令，不使用大模型和 Harness。
  - 脚本 Harness：按语言把任务拆成子句，逐句调用 VLA，并带起点检查、恢复和一次重试，不使用大模型。
  - LLM Harness：DeepSeek（`deepseek-flash`）规划器在环内规划，VLA 作为可调用工具，可使用图像、反投影、校验和记忆等工具。
- 每回合控制步上限为 520 步。LLM Harness 组出现接口错误时记录 `planner_error`，该回合不计入统计。

| 组 | 回合 | 成功 | 成功率 | Wilson 95% 区间 | 平均步数 | 平均耗时（秒） |
| :--- | ---: | ---: | ---: | :---: | ---: | ---: |
| 纯 VLA | 40 | 9 | 22.5% | 12.3%–37.5% | 451.2 | 58.3 |
| 脚本 Harness | 40 | 13 | 32.5% | 20.1%–48.0% | 394.7 | 50.8 |
| LLM Harness | 40 | 28 | 70.0% | 54.6%–81.9% | 316.4 | 229.9 |

分套件结果：

| 套件 | 每组回合 | 纯 VLA | 脚本 Harness | LLM Harness |
| :--- | ---: | ---: | ---: | ---: |
| `libero_object_swap` | 30 | 23.3%（7/30） | 43.3%（13/30） | 90.0%（27/30） |
| `libero_10_task` | 10 | 20.0%（2/10） | 0.0%（0/10） | 10.0%（1/10） |
| 合计 | 40 | 22.5%（9/40） | 32.5%（13/40） | 70.0%（28/40） |

配对检验使用 McNemar 精确检验。两个套件合计 40 对回合，结果如下：

- 纯 VLA 与脚本 Harness：仅纯 VLA 成功 6 个回合，仅脚本 Harness 成功 2 个回合，p=0.2891。
- 纯 VLA 与 LLM Harness：仅纯 VLA 成功 21 个回合，仅 LLM Harness 成功 2 个回合，p=0.0001。
- 脚本 Harness 与 LLM Harness：仅脚本 Harness 成功 16 个回合，仅 LLM Harness 成功 1 个回合，p=0.0003。

结果说明：

- 在 LIBERO-PRO 扰动集上，LLM Harness 的成功率明显高于纯 VLA 和脚本 Harness。
- 脚本 Harness 与纯 VLA 的差异不显著（p=0.2891）。脚本 Harness 只按子句调用 VLA 并做起点检查与恢复，对扰动较强的任务改善有限。
- 提升主要出现在 `libero_object_swap`：纯 VLA 为 23.3%，脚本 Harness 为 43.3%，LLM Harness 为 90.0%。`libero_10_task` 三组均较低，且每个任务只有 1 个种子，样本较少，结果只作参考。
- LLM Harness 的平均耗时为 229.9 秒，明显高于纯 VLA 的 58.3 秒和脚本 Harness 的 50.8 秒。LLM Harness 平均每回合输入约 165 万 token，工具调用 62 次。

复现需要 GPU、LIBERO-PRO 环境和 π0.5 的 LIBERO 权重。安装与运行步骤见 `experiments/README_pro.md`，启动评测与汇总的命令如下：

```bash
bash run_pro.sh
python experiments/summarize_pro.py --root results/pro_eval
```

## 目录结构

```text
rua-harness/
├── rua_harness/            # Agent 核心：规划、工具、记忆、验证、记录、监控界面
│   ├── verification/       # 起点检查、恢复、重试、步骤计划
│   ├── planner/            # 规划器与提示词
│   ├── tools/              # 工具注册、外部工具接入、调度
│   └── memory/             # 任务记忆与记录检索
├── environments/           # 仿真环境接入
│   └── simulation/libero/  # LIBERO 工具、服务端、观测
├── experiments/            # LIBERO-PRO 评测脚本与说明
├── scripts/                # 环境安装与补丁脚本
├── toolkits/               # 视觉定位与几何工具
├── docs/                   # 设计、演示
├── results/                # 评测输出（运行 run_pro.sh 时生成）
├── tests/                  # 单元测试与端到端测试
└── pyproject.toml
```

## 文档

- [设计说明](docs/design.md)
- [LIBERO-PRO 评测说明](experiments/README_pro.md)
- [演示流程](docs/demo.md)

## 许可

Apache License 2.0，见 [LICENSE](LICENSE)。
