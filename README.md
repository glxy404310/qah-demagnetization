# QAH 薄膜的退磁场与磁化翻转

南京大学物理学院 · 电磁学课程项目

[在线阅读结题报告](结题报告/基于微磁学模拟探讨量子反常霍尔效应的退磁场效应_结题报告.md) · [PDF 报告](结题报告/基于微磁学模拟探讨量子反常霍尔效应的退磁场效应_结题报告.pdf) · [答辩 PPT](汇报PPT/基于微磁学模拟探讨QAH薄膜退磁场与形状优化_结题答辩_20261220.pptx) · [逐页讲稿](汇报PPT/基于微磁学模拟探讨QAH薄膜退磁场与形状优化_结题答辩讲稿_20261220.md) · [答辩资料](汇报PPT/README.md)

**薄膜面积相同，为什么拉长一点几乎没用，做成窄条后却更难翻转？** 在厚度 4 nm、目标面积 40,000 nm² 的模拟中，把方片改成 4∶1 长方片，双支矫顽场的区间中点只提高了 1 mT。继续把短边收窄到 20 nm，中点比方片高出 **51 mT（28.3%）**。

关键线索来自[翻转快照](simulations/shape_comparison/figures/reversal_trajectory.png)。方片、圆片和长方片都从中心附近开始反向。拉长方片使边缘区域的占比增加，但中心仍离侧边很远。宽度减至 20 nm 时，中心距侧边约一个交换长度，核心反向退磁场比方片弱了 55.38 mT。保持面积也使长边增加，本组结果反映两者共同变化的影响。

![等面积矩形的短边逐步收窄时，核心退磁因子降低，矫顽场升高](simulations/shape_design/figures/group_a_width_scan.png)

## 不同几何如何选择

| 几何 | 外框（nm） | 双支矫顽场（mT） | 与方片的中点差 | 主要特点 |
|---|---:|---:|---:|---|
| 方片 | 200 × 200 | 180–181 | 基准 | 三轴退磁因子有解析解可核对 |
| 4∶1 长方片 | 400 × 100 | 181–182 | +1 | 中心反向场仍较强 |
| 窄探针霍尔条 | 698 × 150 | 196–197 | +16 | 保留六端布局，最早反向处位于主沟道 |
| 开槽膜 | 220 × 220 | 202–203 | +22 | 两端连通，与同宽直条的翻转区间相同 |
| 窄环 | 364 × 364 | 207–208 | +27 | 环宽约 40 nm，无尖角 |
| 窄条带 | 2000 × 20 | 231–232 | +51 | 所测连通结构中矫顽场最高，占用长度最大 |

表中采用 2 nm 网格和 1 mT 细扫步长。分离阵列还要区分首次反向、整体过零和完全翻转。间隙 10 nm 的五条阵列在下降支上从首次反向到完全翻转相隔 48 mT，详见[阵列与连通结构对比](simulations/shape_design/figures/group_b_compact_comparison.png)。

这些结果描述零温、无缺陷教学模型中的面外磁化。模拟没有计算电子能带或霍尔输运，无法据此判断电导是否量子化。

## 从结论查到数据

| 要查的问题 | 结果与原始数值 |
|---|---|
| 方片的退磁因子能否复现解析解？ | [方片基准](simulations/baseline/README.md) · [50 项检查](simulations/baseline/summary.json) |
| 三种基础形状从哪里开始翻转？ | [第一阶段报告](simulations/shape_comparison/RESULTS.md) · [局部退磁场](simulations/shape_comparison/analysis/local_reversal.json) · [翻转区间](simulations/shape_comparison/analysis/coercivity_refined.csv) |
| 宽度、连通性和探针形状怎样影响翻转？ | [第二阶段报告](simulations/shape_design/DESIGN_RESULTS.md) · [A 条带](simulations/shape_design/analysis/group_a_summary.csv) · [B 阵列与连通结构](simulations/shape_design/analysis/group_b_summary.csv) · [C 霍尔条](simulations/shape_design/analysis/group_c_summary.csv) |
| 各向异性减弱后还能保留多少剩磁？ | [D 扫描数据](simulations/shape_design/analysis/group_d_summary.csv) · [剩磁和矫顽场曲线](simulations/shape_design/figures/group_d_ku_phase_diagram.png) |
| 网格和求解器会改变结论吗？ | [E 复核数据](simulations/shape_design/analysis/group_e_summary.csv) · [第一阶段核验清单](simulations/shape_comparison/validation/FINAL_CHECKLIST.md) · [第二阶段 67 例审计](simulations/shape_design/analysis/integrity_audit.json) |

初次接触微磁学，可从[理论学习指南](理论学习资料/0-阅读指南.md)开始。复算请分别参照 [OOMMF 基础形状实验](simulations/shape_comparison/README.md) 和 [magnum.np 形状设计实验](simulations/shape_design/README.md)。

## 下载与重建报告

[下载当前版本 ZIP](https://github.com/glxy404310/qah-demagnetization/archive/refs/heads/main.zip) 或浅克隆即可获得报告、答辩材料、代码、配置、逐算例数值、汇总表和图。完整 Git 历史含体积较大的磁化与场快照，按需查阅[第一阶段原始输出](https://github.com/glxy404310/qah-demagnetization/tree/3726ab538122061674894521109d31840488442f/simulations/shape_comparison)。

```bash
git clone --depth 1 https://github.com/glxy404310/qah-demagnetization.git
cd qah-demagnetization
python 结题报告/check_report.py
cd 结题报告
npm install --no-save --no-package-lock markdown-it@15.3.0 katex@0.19.6 playwright-core@1.66.1
node build_report.cjs
```

报告只编辑 Markdown 源稿。公式使用 LaTeX，`<!-- page -->` 指定换页位置。校验脚本核对两阶段数据、报告数字、三张表和图文链接。若改动数字，先核对数据，再更新脚本中的数字摘要。排版脚本用 KaTeX 排公式，由本机 Chrome 直接输出同名 PDF，生成时会检查页面尺寸并估算文字量。

重建需 Python 3.12+、Node.js 22+、Chrome 和中文字体（推荐思源宋体、思源黑体或 Noto CJK）。使用 Edge 时将环境变量 `REPORT_BROWSER` 设为 `msedge`。仓库已附 10 幅成图，重建 PDF 无需 GPU、求解器或原始场文件。

[重绘脚本](结题报告/plot_report.py)另需 NumPy、Matplotlib 及两阶段场快照。第一阶段若缺少本地轨迹，脚本从完整 Git 历史读取对应的 12 帧。第二阶段的原始场快照、轨迹和求解器日志未上传，可按复算说明生成。
