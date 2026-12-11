# 演示流程

演示按“问题、方法、代码、结果”的顺序进行，不使用时间限制。

## 1. 说明问题

打开 `README.md` 的整体流程图，说明两点：

- 单个 VLA 技能的成功率较高，但把多个技能直接连接后，完整任务的成功率会明显下降。
- 原因不是模型能力不足，而是两个环节没有处理：技能开始时的位置，以及步骤是否完成。

## 2. 说明方法

打开 `docs/design.md` 的执行流程，依次说明：

1. `capture_start_pose` 记录技能起点。
2. 每一步执行前用 `check_start_state` 检查位置，不符合要求就调用 `recover_start`。
3. 执行后用 `verify_goal` 检查目标条件，连续多个控制步成立才算完成。
4. 超过规定步数时，按 `RetryPolicy` 的规则决定是否重试。剩余步数不足时停止重试。

需要强调：恢复由机械臂控制器完成，不瞬移，也不重置场景。恢复使用的步数计入本回合总数。

在 LIBERO-PRO 的感知隔离设置下，规划器先用 `view_env_state` 读取任务语言和机械臂状态，再用 `back_project` 和 `segment` 从图像和深度定位物体。π0.5 只负责抓取，移动和放置由规划器逐步调用工具完成。

## 3. 查看代码

依次打开以下文件：

- `rua_harness/verification/tools.py`：5 个验证与恢复工具的实现。
- `rua_harness/verification/contract.py`：起点检查的规则和误差范围。
- `rua_harness/verification/recovery.py`：回到起点的动作生成方法。
- `environments/simulation/libero/planner_tools/planner_tool_registration.py`：工具如何注册到 LIBERO 环境。

说明工具的参数说明由函数类型自动生成。规划器不需要修改主流程，就可以调用这些工具。

## 4. 运行演示

在 Linux 和 NVIDIA GPU 环境中，先按 `experiments/README_pro.md` 安装 LIBERO-PRO 资源。运行单个回合：

```bash
export OPENAI_API_KEY='<密钥>'
rua --env libero --libero-type pro --suite libero_object_swap --task 0 --seed 1000 \
  --planner api --model openai-chat:deepseek-flash \
  --base-url https://api.deepseek.com/v1 \
  --output-dir logs/demo
```

运行完整评测并汇总：

```bash
bash run_pro.sh
python experiments/summarize_pro.py --root results/pro_eval
```

展示 `results/pro_eval/` 中的逐回合记录、录像和 `pro_eval.md` 汇总。没有 GPU 时，可以直接展示已保存的评测汇总和网页监控界面截图。

## 5. 说明结果

打开 `README.md` 的参考结果一节，说明三种配置：

- 纯 VLA：成功率 22.5%，40 个回合中成功 9 个。
- 脚本 Harness：成功率 32.5%，40 个回合中成功 13 个。
- LLM Harness：成功率 70.0%，40 个回合中成功 28 个。

三种配置使用相同的初始状态，按回合配对比较。LLM Harness 与纯 VLA、脚本 Harness 的差异都通过了 McNemar 精确检验；脚本 Harness 与纯 VLA 的差异不显著。

提升主要出现在 `libero_object_swap`。`libero_10_task` 每个任务只有 1 个种子，样本较少，结果只作参考。

## 常见问题

**为什么只在仿真中评测？** 本项目只做 MuJoCo + LIBERO 系列评测。仿真可以稳定重现初始状态，也便于检查目标条件。真机需要替换检查方式，不在本项目范围内。

**为什么恢复时不重置环境？** 重置会清除已经完成的步骤，长任务无法继续。恢复只调整机械臂的位置和姿态。

**VLA 模型有没有修改？** 没有。模型权重保持不变，所有提升都来自执行框架。

**为什么脚本 Harness 的提升有限？** 脚本 Harness 只按子句调用 VLA，并做起点检查与恢复，不会根据观测调整计划。任务受到较强扰动时，仅靠固定拆句不足以纠正错误。
