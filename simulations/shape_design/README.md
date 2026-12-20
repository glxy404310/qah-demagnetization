# 第二阶段形状优化仿真

[设计结果](DESIGN_RESULTS.md) · [实验方案](../../refine-logs/PHASE2_DESIGN_PLAN.md) · [验收记录](../../refine-logs/PHASE2_TRACKER.md)

本阶段比较等厚薄膜的宽度、连通方式和探针几何如何影响面外磁化。M2-0 校验求解器，M2-1 至 M2-5 对应 A–E 组。2026-12-09 主批次共 67 例，分组计数为 7、12、3、26、19。后续补充检查单列。Group F 的真实低温材料参数和边缘粗糙度测试未开展。

## 目录与结果

| 组别 | 计算内容与运行目录 | 汇总数据 | 图 |
|---|---|---|---|
| A | 等面积宽度扫描，`runs/` | [CSV](analysis/group_a_summary.csv) · [JSON](analysis/group_a_summary.json) | [宽度与翻转场](figures/group_a_width_scan.png) |
| B | 孤立条、阵列、圆环与开槽膜，`runs/` | [CSV](analysis/group_b_summary.csv) · [JSON](analysis/group_b_summary.json) | [紧凑结构对比](figures/group_b_compact_comparison.png) |
| C | 六端 Hall bar，`runs/` | [CSV](analysis/group_c_summary.csv) · [JSON](analysis/group_c_summary.json) | [交叉区与成核](figures/group_c_hallbar_comparison.png) |
| D | 弱各向异性扫描，`runs_group_d/` | [CSV](analysis/group_d_summary.csv) · [JSON](analysis/group_d_summary.json) | [剩磁与矫顽场](figures/group_d_ku_phase_diagram.png) |
| E | 网格、阈值、微扰与 CPU 复核，`runs_group_e/`、`runs_group_e_oommf/` | [CSV](analysis/group_e_summary.csv) · [JSON](analysis/group_e_summary.json) | [数值复核](figures/group_e_verification.png) |

[geometries.py](geometries.py) 定义几何和掩膜，[runner.py](runner.py) 实现静态计算、正反向扫场、临界区加密与成核重放。每例先查 `summary.json`，再按需查 `config.json`、`static.json`、`hysteresis_coarse.json` 和 `refine_*.json`。`archive_temp/` 只存本机调试与中断记录。

**只读查阅**可直接使用上表。Git 省略场快照、轨迹、日志和 OOMMF 原始输出。仅有汇总数据时无法完整重绘，例如 C 组需要 `static_hd_z_mT_2d.npy` 和 `nuc_first_reverse.npy`。

**独立复算**请在单独的项目副本中进行，保留源码和目录层级，将副本中四个运行目录的旧结果另存后，从空运行目录开始。脚本检测到 `summary.json` 会跳过对应算例，即使原始场文件缺失也会跳过。基准、验收和分析命令会写入固定路径。下列 PowerShell 命令均从副本的项目根目录执行。

## 环境准备

[环境记录](env-spec.json) 与 [依赖锁清单](requirements-gpu.txt) 取自 2026-12-20 的 Windows 11 x64 主机。RTX 5070 报告 12,227 MiB 显存，驱动 610.62。正式计算使用 Python 3.13.9、PyTorch 2.11.0+cu128（随包 CUDA 12.8）、magnum.np 2.2.0（包名 `magnumnp`）、`cuda:0` 和 `torch.float64`。

```powershell
$sd = 'simulations/shape_design'
$gpu = './.venv-gpu/Scripts/python.exe'
$cpu = './.venv/Scripts/python.exe'
$env:TORCH_COMPILE_DISABLE = '1'
# 仅在新环境中创建并安装
py -3.13 -m venv .venv-gpu
& $gpu -m pip install 'torch==2.11.0+cu128' --index-url https://download.pytorch.org/whl/cu128
& $gpu -m pip install -r "$sd/requirements-gpu.txt"
& $gpu -m pip check
nvidia-smi --query-gpu=name,driver_version,memory.total,compute_cap --format=csv
& $gpu -c "import sys,torch,importlib.metadata as m; print(sys.version,torch.__version__,torch.version.cuda,m.version('magnumnp'),torch.cuda.get_device_name(0))"
```

CPU 交叉验收使用独立的 `.venv`。按[一阶段环境说明](../shape_comparison/ENVIRONMENT.md)和[环境清单](../shape_comparison/env-spec.json)准备 OOMMF 2.0b0、Tcl 8.6 和 `.tools/oommf-runtime/`。新 CPU 环境执行以下命令。

```powershell
py -3.13 -m venv .venv
& $cpu -m pip install -r simulations/shape_comparison/requirements.txt
& $cpu -m pip check
Test-Path 'D:/Git/mingw64/bin/tclsh.exe'
Test-Path '.tools/oommf20b0/oommf/oommf.tcl'
```

[CPU 入口](run_group_e_oommf.py) 复用一阶段的 [runtime.py](../shape_comparison/runtime.py)、[simulate.py](../shape_comparison/simulate.py) 和[基准输出解析器](../baseline/analyze.py)。保留[长方体解析校验模块](../../理论学习资料/辅助文件/output/demag-learning/rectangular_demag.py)。OOMMF 使用 8 线程和 `-kill all`，同一用户下应串行运行，避免终止其他 OOMMF 作业。

## M2-0 校验

```powershell
& $gpu "$sd/benchmark_magnumnp.py"
& $gpu "$sd/verify_m20.py"
```

- [基准输出](benchmark_magnumnp.json) 包含不同截断值和精度的对照。基准中的单精度测试仅供比较。核对方形 2 nm、`p=100` 的双精度 $N_z$ 约为 0.940862174。
- [验收输出](runs/m20_verify_report.json) 检查掩膜、采样区、场能自洽与一阶段零场参考值。原批次 90/90 通过，复算应检查退出码为 0 和 `all_passed=true`。
- 正式计算取三个网格维度的最大格数，≤256 时 `p=100`，>256 时 `p=50`。[长条独立校验](runs/m20_strip_p_check.json)中，20 nm 宽条在 2 nm、1 nm 网格下两种截断的三轴最大差分别为 1.36×10⁻¹¹、1.79×10⁻¹⁰。
- 历史翻转记录见 [m20_reversal](runs/m20_reversal/) 与 [1 nm 完整翻转](runs/fullflip_20261207_101705/RESULTS.md)。后者依赖本机 `runs/tolerance_20261125_225314/preflip_-180mT.pt`。如需在副本中重建前驱并复核，使用两个未占用的输出目录。

```powershell
New-Item -ItemType Directory -Path "$sd/runs/repro_pre"
& $gpu "$sd/m20_tolerance_probe.py" "$sd/runs/repro_pre" prepare
& $gpu "$sd/m20_tolerance_probe.py" "$sd/runs/repro_full" full "$sd/runs/repro_pre/preflip_-180mT.pt"
```

## A–E 复算与汇总

A–C 默认采用 2 nm 网格、$K_u=8×10^4$ J/m³、微扰幅度 0.001、停止阈值 0.01 °/ns。`full` 模式会保存临界场重放快照。D 组显式加入 80,000 J/m³ 基准，最低一档仍有高剩磁时自动向下延伸，原批次仅 20 nm 条带延伸到 44,000 J/m³。

```powershell
# A
& $gpu "$sd/runner.py" --mode full --shapes ref_square ref_rect4 strip_w80 strip_w50 strip_w40 strip_w32 strip_w20
# B
& $gpu "$sd/runner.py" --mode full --shapes iso_400x20 array_5x400x20_g10 array_5x400x20_g20 array_5x400x20_g40 iso_200x50 array_4x200x50_g10 array_4x200x50_g20 array_4x200x50_g40 ref_circle ring_w58 ring_w40 slotted_frame
# C
& $gpu "$sd/runner.py" --mode full --shapes hallbar_sharp hallbar_fillet hallbar_narrow_probe
# D
& $gpu "$sd/run_group_d.py" --shapes ref_square ref_rect4 hallbar_narrow_probe ring_w40 strip_w20 --ku-list 80000 60000 56000 52000 48000
# E
& $gpu "$sd/run_group_e_gpu.py" --only all
& $cpu "$sd/run_group_e_oommf.py" --shapes ref_square strip_w20 ring_w40
```

E 组 GPU 默认对四种几何分别执行 1 nm 网格、2 nm 严格阈值 0.005 °/ns、2 nm 微扰 0.0001 和 0.01，共 16 例。CPU 仅对方形、20 nm 条带和约 40 nm 宽圆环执行 2 nm 静态与降场支路复核。

**补充复核**依赖 B、E 的原始场文件，结果以报告实际记录为准。

- [阵列支路延伸](extend_array_4x200x50.py) 检查两类阵列的三档间距，按需读取 `down_preflip_1mT.npy` 和 `sat_neg.npy`，将 1 mT 双支延伸至 100% 完全翻转（共追加 45 个场点），更新加密记录与汇总。
- [1 nm 成核重放](run_group_e_1nm_nuc.py) 读取 20 nm 条带、圆环和窄探针的 `down_preflip_1mT.npy`，先在首次反向场基础上加深 5 mT 计时 10 步，随后在 −250（条带，Δb=18 mT）、−225（圆环，Δb=18 mT）和 −212 mT（窄探针 Hall bar，Δb=15 mT）以 `LLGSolver(no_precession=True, atol=1e-8, rtol=1e-8, dt=10 ps)` 执行完整重放（圆环和 Hall bar 采用通过总场机器精度核验的开放边界平面 FFT 零填充加速），更新 `nuc_summary.json`、`summary.json` 与 [integrity_audit.json](analysis/integrity_audit.json)。重放场用于观察成核区域，不参与 $H_c$ 估计。

```powershell
& $gpu "$sd/extend_array_4x200x50.py"
& $gpu "$sd/run_group_e_1nm_nuc.py" --only both
```

最后执行 `& $gpu "$sd/analyze.py"`，生成 `analysis/` 中的 CSV、JSON、[自动化完整性审计](analysis/integrity_audit.json)（67/67 通过）和 `figures/` 中的 PNG。该步骤不启动求解器。核对每组几何、场区间、收敛标志与上表产物，报告正文单独维护。

## 结果适用范围

模型为 4 nm 厚、开放边界、零温、无缺陷、无 DMI 的理想薄膜，$M_s=3×10^5$ A/m，交换刚度 $A=5×10^{-12}$ J/m。主几何目标面积 40,000 nm²，孤立单条按阵列单元尺寸设置。场值用 $μ_0 H$ 表示，单位 mT。阵列的首次局部反向与整体平均磁化过零应分别报告，CPU 降场区间也应与双支矫顽场区分。零温剩磁和翻转结果不能直接推出热稳定寿命、实际器件矫顽场或 QAH 输运量子化。
