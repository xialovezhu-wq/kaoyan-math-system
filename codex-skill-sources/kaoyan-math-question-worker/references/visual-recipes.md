# 合成数学场景

只从当前讲题命中的确切断点选一项。先看有界读取中的 `teaching_inputs.study_recipe`，它只提供已核资产的 ID、版本和哈希。确认用户正在区分下面对应的对象和条件后再出图。真实题如果换了函数、矩阵或随机变量，示例只传达关系，原题仍用确给条件和原变量。

| 场景 ID | 适合解释什么 | 同屏核对 |
| --- | --- | --- |
| saddle-sections-tangent | 把曲面截线和局部切平面混在一起，或不理解鞍点不同方向的曲率 | 同一曲面与原点，切换 x＝0、y＝0 和原点切平面。截线与切平面关系精确，曲面采样网格近似。切平面由该点的两项偏导得到。 |
| eigen-directions | 混淆共线与同向，或把零特征值当成零向量 | 同一组轴、同一尺度显示输入与输出。可验证正、负和零特征值，零输出用原点点标记，零输入单独作不合法示意。精确轴向和拖动近似分开。 |
| identity-vs-shear | 正在判断重特征值、相同特征值或相同特征多项式能否保证可对角化 | 将同一非零列向量分别送入单位阵 I 和剪切阵 J。两图同尺度，方向角只改变示意。对角化由特征空间维数判定。 |
| same-distribution-vs-independence | 从同边缘分布误推独立 | 切换同一次骰子结果和独立骰子，边缘分布一直保留。选格比较联合概率与边缘乘积，独立由全格成立来说明。表是精确理论概率。 |
| riemann-signed-area | 黎曼和中正负项抵消与几何面积混淆 | 比较中点矩形、带方向的积分与几何面积。 |
| gradient-direction | 混淆方向导数与梯度 | 对齐当前位置、单位方向和方向导数，梯度为零时相对方向未定义。 |

在数学运行根从现有视觉入口调用，使用当前题和子问的稳定标识、已有当前任务显示目录和当前授权视图。

```sh
python3 错题知识网络/scripts/math_teaching_visual.py \
  --recipe '<已核场景 ID>' --question '<当前题身份>' --focus '<当前子问或动作>' \
  --view '<当前授权视图>' --allow-geometry \
  --inline-root '<当前任务显示目录>' --output '<同目录>/<题号-小问-阶段>-example.html'
```

仅允许已核的 `after_attempt` 或 `direct`，尝试后仍要确认该层级能展示整个示意。保护视图只给已公开题面。题目公式、原生推导及必要条件继续写在聊天正文。

讲 `identity-vs-shear` 时，在聊天正文和整题页例图同时给出代数理由。固定例子 I = [[1, 0], [0, 1]]、J = [[1, 1], [0, 1]] 都有特征多项式 (λ − 1)²。对列向量 v = (x, y)ᵀ，(I − I)v 恒为零，故 I 在 λ = 1 的特征空间为 ℝ²，维数为 2。对 J，(J − I)v = (y, 0)ᵀ，解得 y = 0，特征空间只有 x 轴，维数为 1。二阶矩阵可对角化当且仅当有两个线性无关的特征向量，因此 I 可对角化，J 不可对角化。零向量在特征空间内，不能选作特征向量。原题矩阵不同就按原题求核，合成例子的维数只属于 I、J。并排观察同一向量的方式参考作者页面，矩阵和绘图由本地场景给出。[Identity and shear](https://andreagourion.com/animations/identity-and-shear)

“驻点不一定是极值”只在当轮获准时加入鞍面。给同一题页的 visual section 传 `content.scene={"kind":"study_recipe","recipe_id":"saddle-sections-tangent"}`，由本机校验资产哈希，并绑定本题、当前小问及 view。切换截面和切平面在该 section 中进行。

鞍面和单位阵／剪切阵都可复制 `math-scene-question-v1`。scene_id、scene_version、instance_id、state_version、scope（question_id、focus、view）、parameters 和 user_question 共同指明复制时的画面。单位阵／剪切阵的参数包含固定矩阵、当前角度、输入与两个输出。换题、换小问或视图、刷新页面、变更场景版本或图中参数时，重新取得对应状态。只有当前身份、实例、授权范围和版本均可核对时，才按当前画面解释。剪贴板受限时可手工选取完整原文。独立参考页的 scope.view 为 synthetic_reference，只支持解释合成例子。`authority=display_state_only` 表示拖动、展开、复制和“看懂了”只属展示反馈。T3 自动传回仍由共享层维护。

Gram–Schmidt 的投影扣除和归一化适合解释“正交”和“单位化”的区别。仅当该步是当前卡点时，按现有图解入口展示；分数输入先按原题作精确运算，演示页用数值校对。参考实现以 `parseFloat` 读取分量，不能把 `1/2` 当作已解析的二分之一；内积绝对值小于 0.0005 的零色、三位小数显示，以及参考向量模平方小于 0.000000001 的保护阈值，都属于数值显示或计算约定。正交性按原向量的精确内积判断。[参考实现](https://github.com/teorth/tao-web/blob/f15a1cdf7c6c01e8e5f166e5c1048022b21f2806/static/apps/gram-schmidt.html)

稳定离线文件与校验清单在数学根的 `错题知识网络/assets/math-study-recipes/`。场景参数、授权视图、数学状态和来源哈希随原入口核验。观看、拖动与看懂只作当时反馈，独立作答须有本人实际展示的步骤；图解本身不触发保存。用户明确授权时原 HTML 可按现有附件合同封存。

## Seeing Theory 中文概率分布页勘误

来源标记为**含已核实勘误，仅作部分直观示意，不作公式权威**。依据任务书核过的页面文字与固定源 `probability-distributions/cn.html`，commit `da4a3a097c769906f938017e11386218168da551`，blob `fa490f7a070bbf313db39906e1453052785e030f`。勘误范围为页面公式与说明，动画数值未核。[中文页面](https://seeing-theory.brown.edu/probability-distributions/cn.html) · [固定源代码](https://github.com/seeingtheory/Seeing-Theory/blob/da4a3a097c769906f938017e11386218168da551/probability-distributions/cn.html)

1. 页面写 F(x) = P(X < x)。常用分布函数为 **F(x) = P(X ≤ x)**，二者相差 P(X = x)。在有正概率质量的点，是否包含端点会改变结果。
2. 页面以首次成功所需试验次数描述几何分布，却使用从零计失败次数的概率质量函数，期望又写作 1/p。设伯努利试验相互独立，每次成功概率固定为 p，0 < p ≤ 1。**先确定计数对象，再配套使用支撑集、概率质量函数与期望**。[Penn State STAT 414，Lesson 11](https://online.stat.psu.edu/stat414/Lesson11) · [R 官方几何分布文档](https://stat.ethz.ch/R-manual/R-devel/library/stats/html/Geometric.html)

   - X 计首次成功所需的试验次数。x = 1, 2, …，P(X = x) = p(1 − p)^(x − 1)，E[X] = 1/p。
   - Y 计首次成功前的失败次数。y = 0, 1, …，P(Y = y) = p(1 − p)^y，E[Y] = (1 − p)/p。
   - 两者满足 X = Y + 1。p = 1 时第一次必成功，X = 1、Y = 0 的概率均为 1。
