# 基于微磁学模拟探讨量子反常霍尔效应的退磁场效应

> **南京大学物理学院电磁学课程研究项目 · 两阶段仿真、独立审计与完整结题交付均已完成（2026-12-20）**

本项目通过微磁学模拟系统研究铁磁薄膜几何形状如何通过退磁场调控面外磁化稳定性，并面向**量子反常霍尔效应（QAH）**磁性器件给出经多求解器与跨网格验证的几何设计方案。在相同材料参数、膜厚（$4\ \mathrm{nm}$）与面积（$40{,}000\ \mathrm{nm}^2$）约束下，我们揭示了“**仅拉长长宽比几乎无法提升矫顽场，而将侧边压近成核核心区可使双支矫顽场提升 +51 mT（+28.3%）**”的物理机制，设计出紧凑单片连通结构与低交叉弱点六端 Hall bar，并在弱各向异性临界区将近饱和剩磁稳定窗口向下显著拓宽。

**快速入口**：[完整结题报告（Word）](结题报告/基于微磁学模拟探讨量子反常霍尔效应的退磁场效应_结题报告.docx) ｜ [结题报告（Markdown）](结题报告/基于微磁学模拟探讨量子反常霍尔效应的退磁场效应_结题报告.md) ｜ [结题答辩 PPT & 讲稿](汇报PPT/README.md) ｜ [一阶段结果报告](simulations/shape_comparison/RESULTS.md) ｜ [二阶段设计结果](simulations/shape_design/DESIGN_RESULTS.md) ｜ [完整性审计](simulations/shape_design/analysis/integrity_audit.json)

---

## 一、核心成果速览

在基准教学参数（$M_s = 3\times10^5\ \mathrm{A/m}$，$A = 5\times10^{-12}\ \mathrm{J/m}$，$K_u = 8\times10^4\ \mathrm{J/m^3}$，交换长度 $\ell_{\mathrm{ex}} \approx 9.40\ \mathrm{nm}$）及弱各向异性扫描下，基准几何与代表性优化方案的定量对比如下（2 nm 网格，翻转区 1 mT 加密）：

| 几何方案 | 外框尺寸 (nm) | 全片 $N_z$ | 关键局域 $\mu_0 H_{d,z}$ (mT) | 双支矫顽场 $H_c$ (mT) | 中点增量 | $K_u=5.2$ 剩磁 $\lvert M_r \rvert / M_s$ | $K_u=4.8$ 剩磁 $\lvert M_r \rvert / M_s$ | 典型适用约束 |
|---|---:|---:|---|---:|---:|---:|---:|---|
| 方形基准 `ref_square` | $200\times200$ | 0.94086 | 核心 −370.19 | 180–181 | 基准 | 0.653 | 0.033 | 基准对照 |
| 4∶1 长方形 `ref_rect4` | $400\times100$ | 0.92917 | 核心 −367.02 | 181–182 | +1 mT | 0.538 | 0.104 | 一阶段基础对照 |
| **窄探针 Hall bar** `hallbar_narrow_probe` | $698\times150$ | 0.88695 | 交叉 −361.35 / 沟道 −357.38（超量 3.97） | **196–197** | **+16 mT** | **1.000** | 0.308 | 需六端电极、抑制交叉区弱点 |
| **紧凑开槽膜** `slotted_frame` | $220\times220$ | 0.89808 | 端桥 −358.66 / 内条核心 −357.86 | **202–203** | **+22 mT** | — | — | 强占地受限、需单片连通 |
| **无尖角圆环** `ring_w40` | $364\times364$ | 0.87738 | 环中线带 −352.70 | **207–208** | **+27 mT** | **1.000** | 0.415 | 无尖角、单片连续路径 |
| **20 nm 极窄条带** `strip_w20` | $2000\times20$ | 0.80061 | 核心 −314.81 | **231–232** | **+51 mT (+28.3%)** | **1.000** | **1.000** | 长度充裕、极限稳定性与弱 $K_u$ 保磁 |

> 注：表中 $K_u$ 单位为 $10^4\ \mathrm{J/m^3}$，剩磁 `1.000` 为保留三位小数的正饱和撤场结果；完整数据见 [Group A–E 汇总表](simulations/shape_design/analysis/)。

---

## 二、五大核心研究发现

### 1. 揭示“平均退磁因子 vs. 局域成核场”机制，压缩特征宽度实现 +51 mT 矫顽场提升

- **一阶段发现（基础形状对翻转场近乎不敏感的根源）**：等面积圆形、方形、4∶1 长方形的 1 nm 全片 $N_z$ 分别为 `0.9443`、`0.9409`、`0.9292`，圆形与长方形的整片平均退磁场相差 `5.70 mT`，但在距中心一个交换长度以内的核心区仅相差 `3.27 mT`。2 nm 空间重放与 $\pm 185\ \mathrm{mT}$ 细扫最小平均磁化模长（$|\langle\mathbf{m}\rangle|_{\min} \approx 0.34$）证实翻转以**中心非均匀成核**为主导；12 条双网格支路在 5 mT 步长下全部落在 `180–185 mT`，撤场剩磁均满足 $|M_r|/M_s > 0.999999$，且双畴态相对近单畴态能量高出 `3.35–7.11 kJ/m³`。
- **二阶段突破（Group A，7 组等面积矩形宽度扫描）**：将短边从 $200\ \mathrm{nm}$ 逐步压缩至 $20\ \mathrm{nm}$（$w/\ell_{\mathrm{ex}} \approx 2.1$）后，侧边有效进入中心成核区，核心区 $N_z$ 从 `0.98195` 降至 `0.83505`，核心反向退磁场减弱 **`55.38 mT`**，1 mT 双支矫顽场从 **`180–181 mT`** 单调升至 **`231–232 mT`**（中点提高 **`+51 mT` / `+28.3%`**）。方片缩至 4∶1 长方形仅增加 `1 mT`，直接解释了一阶段 5 mT 步长下无法分辨的原因。（等面积约束下长边同步增加，因此结论针对等面积条带族，不单独拆分宽/长因果贡献。）

![Group A 等面积矩形宽度扫描](simulations/shape_design/figures/group_a_width_scan.png)

### 2. 设计紧凑单片连通几何，并建立平行阵列多步翻转的三分量判据（Group B）

- **单片连通方案**：
  - **无尖角圆环 `ring_w40`**（环宽约 `39.8 nm`）：消除尖角同时保持连续路径，双支矫顽场达 **`207–208 mT`**，较等面积实心圆（`180–181 mT`）高 **`+27 mT`**，较同宽直条（`202–203 mT`）高 **`+5 mT`**。
  - **紧凑开槽膜 `slotted_frame`**（$220\times220\ \mathrm{nm}$ 外框、4 条 40 nm 纵条与两端 40 nm 连接桥）：在最长边仅为同宽长条（$1000\times40\ \mathrm{nm}$）约 **1/5** 的占地内，保持 **`202–203 mT`** 矫顽场；且首次反向位于内侧条带中段，连接桥并未提前成核。
- **平行阵列多步翻转与杂散场保护机制**：
  - `4×(200×50 nm)` 阵列呈**两步翻转**（内两条先翻、外两条后翻，首次反向即达到整体过零），`5×(400×20 nm)` 阵列呈**三步翻转**（20% → 60% → 100%）。
  - 间隙从 `40 nm` 收窄至 `10 nm` 时，邻条向下的杂散场使内条首次反向较孤立单条提前（5 条阵列由 `−3 mT` 增至 `−16 mT`）；内条翻向 $-z$ 后其杂散场转向 $+z$ 反向保护外条，使完全翻转推迟至 `223–225 mT`（4 条）和 `264–266 mT`（5 条，平台宽度达 `48 mT`）。据此确立了阵列必须分列报告**首次反向 / 整体过零 / 完全翻转**三项指标的工程规范。

![Group B 平行阵列与紧凑单片连通几何对比](simulations/shape_design/figures/group_b_compact_comparison.png)

### 3. 抑制六端 QAH Hall bar 交叉区退磁弱点，1 nm 重放确认主沟道起核（Group C）

- 比较主沟道均为 `50 nm` 宽的三种等面积六端 Hall bar（直角 `wp=50 nm`、圆角 `wp=50 nm`、窄圆角 `wp=20 nm`）：
  - 将探针颈宽从 `50 nm` 收窄至 `20 nm` 后，交叉中心相对沟道中段的退磁场幅值超量从 **`6.91 mT`**（直角）/ **`7.16 mT`**（圆角，等面积微调沟道长 `560→556 nm`）大幅压降至 **`3.97 mT`**（降幅超四成，接近减半）。
  - 双支矫顽场由 `195–196 mT` 升至 `196–197 mT`（两区间接触且沟道加长至 `698 nm` 以保面积，因此最稳健的结论是交叉区退磁场超量显著降低）。
  - 2 nm 与 1 nm 无进动 LLG 空间重放均证实三种方案的首次反向均发生在**两交叉之间的主沟道中段**，未触及探针交叉口。

![Group C 六端 Hall bar 静态退磁场与首次反向对比](simulations/shape_design/figures/group_c_hallbar_comparison.png)

### 4. 在弱垂直各向异性临界区显著拓宽近饱和剩磁稳定窗口（Group D）

- 对 5 种代表几何扫描 $K_u \in [4.4, 8.0]\times10^4\ \mathrm{J/m^3}$（跨过无限大膜临界值 $K_{u,\mathrm{crit}}^\infty = \frac{1}{2}\mu_0 M_s^2 \approx 5.655\times10^4\ \mathrm{J/m^3}$），共 26 例 / 52 支路（在 $|\mu_0 H|\le 100\ \mathrm{mT}$ 统一微扰，0 漂移）：
  - 当 $K_u = 5.2\times10^4\ \mathrm{J/m^3}$ 时，方片与 4∶1 长方形撤场剩磁分别跌至 **`0.653`** 与 **`0.538`**，而窄探针 Hall bar、圆环与 20 nm 窄条带仍全部维持 **`1.000`** 近饱和剩磁，且矫顽场分别保持在 `9–10`、`20–21` 与 `44.5–45.5 mT`。
  - 当 $K_u$ 进一步降至 $4.8\times10^4\ \mathrm{J/m^3}$ 时，仅 20 nm 窄条带仍保留近饱和剩磁（`1.000`）与 `17–18 mT` 矫顽场；至 $4.4\times10^4\ \mathrm{J/m^3}$ 时该条带剩磁也降至 `0.067`。

![Group D 弱各向异性临界区相图](simulations/shape_design/figures/group_d_ku_phase_diagram.png)

### 5. 跨求解器、跨网格与算法级全链路数值验收（Group E + 自动化审计）

| 验收维度 | 核验规模与独立实测结果 | 证据文件 |
|---|---|---|
| **一阶段 CPU OOMMF 全量审计** | 488 个目录、82 项汇总检查、3,118 项输出检查全部通过；12/12 支路双阈值收敛 | [FINAL_CHECKLIST.md](simulations/shape_comparison/validation/FINAL_CHECKLIST.md), [final_audit.json](simulations/shape_comparison/validation/final_audit.json) |
| **二阶段 GPU/CPU 完整性审计** | **67/67** 正式算例通过：9,473 条 GPU 扫场记录（9,217 独立求解点 + 256 复用起点）、130 零场初态、30 OOMMF 场点、31 条 LLG 轨迹（124,947 采样点）零失败 | [integrity_audit.json](simulations/shape_design/analysis/integrity_audit.json) |
| **五组 GPU 敏感性与排序稳健性** | 2 nm、1 nm、严格阈值（0.005 °/ns）、$\varepsilon=10^{-4}/10^{-2}$ 五组设置下排序完全一致（方片 < 窄探针 < 圆环 < 窄条带）；2→1 nm $\lvert \Delta N_z \rvert \le 8.80\times10^{-4}$ | [group_e_summary.csv](simulations/shape_design/analysis/group_e_summary.csv) |
| **CPU OOMMF 独立交叉复核** | 复核方片、圆环、20 nm 条带的 2 nm 静态场、剩磁与下降支：圆环（207–208 mT）与条带（231–232 mT）与 GPU 1 mT 区间完全重合，方片（181–182 mT）与 GPU 无进动 LLG 一致 | [group_e_summary.json](simulations/shape_design/analysis/group_e_summary.json) |
| **大网格退磁核截断全量校验** | 全部 **10/10** 个 `max_dim > 256` 生产大网格执行 `p=50` vs `p=100` 三轴对照：$\max\lvert \Delta N \rvert = 2.88\times10^{-10} < 10^{-9}$，场能差 $\le 3.33\times10^{-16}$ | [m20_all_p_check.json](simulations/shape_design/runs/m20_all_p_check.json), [verify_all_p_cutoff.py](simulations/shape_design/verify_all_p_cutoff.py) |
| **1 nm 成核重放与 FFT 零填充加速** | 4 种代表几何全部完成 1 nm 空间成核定位（成核区域与 2 nm 一致）；对圆环与 Hall bar 采用等价开放边界平面 FFT 零填充，分别提速 **1.50×** 与 **3.59×**，5 个状态对照原生 `DemagField` 的最大绝对场误差 $\mu_0\lVert \Delta H \rVert \le 8.12\times10^{-16}\ \mathrm{T}$（全场相对范数 $\le 4.91\times10^{-15}$） | [run_group_e_1nm_nuc.py](simulations/shape_design/run_group_e_1nm_nuc.py), [integrity_audit.json](simulations/shape_design/analysis/integrity_audit.json) |
| **Group D 协议与迭代预算透明化** | 26 例 / 52 支路全部解析 1 mT 首次局部反向，3,668 扫场点微扰漂移为 `0`；主批次（20k/80k/100k/OOMMF 150k）及阵列续扫 45 点（100k）迭代上限全部独立建档 | [run_group_d.py](simulations/shape_design/run_group_d.py), [DESIGN_RESULTS.md](simulations/shape_design/DESIGN_RESULTS.md) |

![Group E 五组 GPU 设置与 CPU OOMMF 数值复核](simulations/shape_design/figures/group_e_verification.png)

---

## 三、完整结题交付物导航

| 类别 | 交付文件 | 说明 |
|---|---|---|
| **课程结题报告** | [Word 正式版 (.docx)](结题报告/基于微磁学模拟探讨量子反常霍尔效应的退磁场效应_结题报告.docx) · [Markdown 源稿](结题报告/基于微磁学模拟探讨量子反常霍尔效应的退磁场效应_结题报告.md) · [数据校验与排版脚本](结题报告/build_final_report_docx.py) | 整合理论、一阶段与二阶段：6 章、12 张表、10 张 300 DPI 配图，1,406 字段 CSV/JSON 自动断言校验、0 标记残留 |
| **结题答辩汇报** | [答辩 PPT (.pptx)](汇报PPT/基于微磁学模拟探讨QAH薄膜退磁场与形状优化_结题答辩_20261220.pptx) · [13 分钟讲稿 (.docx)](汇报PPT/基于微磁学模拟探讨QAH薄膜退磁场与形状优化_结题答辩讲稿_20261220.docx) · [讲稿 (.md)](汇报PPT/基于微磁学模拟探讨QAH薄膜退磁场与形状优化_结题答辩讲稿_20261220.md) · [说明](汇报PPT/README.md) | 12 页正片 + 4 页备份 + 16 页逐页备注 + 1 分钟速记卡 + 8 题答辩问答，由 [构建与巡检脚本](汇报PPT/build_final_defense_20261220.py) 数据驱动生成并自动校验排版 |
| **第一阶段档案** | [结果与机制报告](simulations/shape_comparison/RESULTS.md) · [最终核验清单](simulations/shape_comparison/validation/FINAL_CHECKLIST.md) · [实施记录](simulations/shape_comparison/DECISIONS.md) · [计划与追踪](refine-logs/EXPERIMENT_TRACKER.md) | CPU OOMMF 2.0b0 三种等面积基础形状完整研究与核验（只读归档） |
| **第二阶段档案** | [设计结果报告](simulations/shape_design/DESIGN_RESULTS.md) · [复现说明与环境清单](simulations/shape_design/README.md) · [完整性审计](simulations/shape_design/analysis/integrity_audit.json) · [计划](refine-logs/PHASE2_DESIGN_PLAN.md) · [追踪表](refine-logs/PHASE2_TRACKER.md) | GPU 双精度 magnum.np 2.2.0 + OOMMF 交叉复核，含完整源码、配置、汇总 CSV/JSON 与 5 张高分辨率结果图 |
| **基础与索引** | [理论学习资料](理论学习资料/0-阅读指南.md) · [方形基准模拟](simulations/baseline/README.md) · [全局产物清单](MANIFEST.md) | 电磁学/微磁学背景笔记、首个 9 算例 50 项校验基准及全仓库 107 条产物登记 |

---

## 四、模型口径与适用边界

- **共享模型设置**：均匀铁磁薄膜（$S=40{,}000\ \mathrm{nm}^2$，$t=4\ \mathrm{nm}$），$M_s=3\times10^5\ \mathrm{A/m}$，$A=5\times10^{-12}\ \mathrm{J/m}$，基准 $K_u=8\times10^4\ \mathrm{J/m^3}$（面外 $z$ 易轴），包含交换能、单轴各向异性能、退磁能与 Zeeman 能；零温、开放边界、无缺陷、无 DMI；一阶段用 CPU OOMMF 2.0b0 无进动弛豫，二阶段用 RTX 5070 + magnum.np 2.2.0（CUDA `float64`、`TORCH_COMPILE_DISABLE=1`）BB 扫场配合无进动 LLG 成核重放与 OOMMF 交叉复核。
- **物理结论边界**：所有结论仅评价所测零温无缺陷模型下的**面外磁化与退磁场稳定性**，未计算电子能带或霍尔输运，不能据此宣称实现量子化霍尔电导或提高居里温度；离散场步与 $K_u$ 采样给出的是夹逼区间而非连续平衡相界。
- **后续可选扩展**：真实低温 QAH 材料参数迁移与刻蚀边缘粗糙度敏感性（规划中的 Group F）按当前项目边界保持未启动，可作为后续进阶研究方向。

---

## 五、快速复现与仓库结构

完整 GPU/CPU 复算环境、依赖锁文件（`requirements-gpu.txt`）与逐组运行命令见 [simulations/shape_design/README.md](simulations/shape_design/README.md)。在已生成原始输出的前提下，常用一键复核命令如下：

```powershell
# 1. 重算二阶段 A–E 组汇总 CSV/JSON、5 张高分辨率图表与 67/67 完整性审计
$env:TORCH_COMPILE_DISABLE = "1"
.\.venv-gpu\Scripts\python.exe simulations\shape_design\analyze.py

# 2. 基于源数据断言重编结题报告 Word 版（需已安装 python-docx / Pillow）
python 结题报告\build_final_report_docx.py

# 3. 基于源数据断言与自动版式巡检重编答辩 PPT 与讲稿（需已安装 python-pptx / python-docx / Pillow）
python 汇报PPT\build_final_defense_20261220.py
```

```text
qah-demagnetization/
├── 结题报告/                    # 最终结题报告（Markdown + Word + 1,406 字段核验构建脚本）
├── 汇报PPT/                     # 结题答辩 PPT、13 分钟讲稿（MD + Word）及历史归档 archive/
├── simulations/
│   ├── baseline/                # 首个方形薄膜基准校验（9 算例 / 50 项核对）
│   ├── shape_comparison/        # 第一阶段 CPU OOMMF 基础形状对比与完整审计（只读）
│   └── shape_design/            # 第二阶段 GPU/CPU 形状优化代码、配置、汇总、图表与复现说明
├── refine-logs/                 # 两阶段规划、追踪表及历史归档 archive/
├── 理论学习资料/                 # 电磁学、退磁场、LLG 方程与 QAH 背景阅读笔记
└── MANIFEST.md                  # 仓库 107 条核心产物登记清单
```

> **版本控制说明**：仓库仅追踪代码、配置、汇总表格、审计报告、高分辨率图表与最终交付文档；二阶段大体积原始场/轨迹/日志（`*.npy`、`*.pt`、`*.jsonl`、`*.log`）、`simulations/shape_design/archive_temp/` 及本地虚拟环境（`.venv/`、`.venv-gpu/`、`.tools/`）已由 `.gitignore` 排除，一阶段目录保持只读完整。
