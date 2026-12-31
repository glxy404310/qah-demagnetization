# 扫场协议与异常算例

## 为什么在反向场加入微扰

方片在 2 nm 网格上从正饱和态出发，不加扰动时，即使外场达到 −0.6 T，平均面外磁化仍为 +0.999999836。此时变化率已低于停止阈值。核对输入和塞曼能后，在同一外场下对保存态加入幅度参数为 0.001 的横向扰动，弛豫后得到 −0.999999856。[无扰动结果](diagnostics/unperturbed_failure.json)用于识别零力矩驻点，不用于提取矫顽场。

正式回线采用 `*_loop_seeded` 协议。当外场与前一终态的平均面外磁化反向时，在磁化方向上加 $(\varepsilon,0.37\varepsilon,0)$ 后重新归一化。默认 $\varepsilon=10^{-3}$，同向区间连续推进。2 nm 网格另比较三档扰动，详见[逐支路结果](verification_details.json)。该扰动用于检验数值稳定性，不代表热噪声。

## 临界点为何增加迭代预算

长方片 1 nm 网格下降支在 −185 mT 达到 100,000 步时，最大变化率仍为 15.0012 °/ns，高于 0.01 °/ns 的阈值。该次结果没有进入统计。复核前一场点的磁化校验和后，从同一初态重新计算。两支普通和严格阈值共四个临界点的上限调至 200,000 步，停止条件保持不变。

[预算例外](iteration_budget_overrides.json)记录四个算例的编号和理由。[重算检查](validation/iteration_budget_change_20261120.json)与[最终核验](validation/FINAL_CHECKLIST.md)给出接受结果的依据。中断和失败尝试单独计时，保存在[原始批次](https://github.com/glxy404310/qah-demagnetization/tree/3726ab538122061674894521109d31840488442f/simulations/shape_comparison/interrupted)。
