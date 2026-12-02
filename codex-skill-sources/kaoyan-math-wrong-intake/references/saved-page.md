# 快存后的原题页

普通快存及 `save-next` 都在 Capture 已登记后更新**刚保存的题目**。单题快存默认展示刚更新的原题页并返回同一 `chat_url`。`save-next` 已选定下一题时，在后台更新刚保存的页，下一题按当前请求进入前台。明确只在后台保存时传 `--page-display update_only`。题页是派生阅读材料，原包保存完整原话、附件与卷面。

## 按题整理

- **题面**沿用原题、实际小问、符号和已公开条件。遗漏的已讲小问补到题面。已有获准读图紧随题面；只有原题图时保留原图。
- **二级结论与基础公式**从经核的题干原句引出本题要用的结论，依[公式区的取舍](../../kaoyan-math-question-worker/references/question-recap.md#公式区的取舍)补上同点曾错、仍卡或被点名的定义、判据和性质。把“曾错”“仍需提示”的证据就近放在相应公式旁。已熟练项只在步骤中引用；多问共用的公式写一次。
- **解题思路**按小问排下去。每步给本题代入、关键计算或推理，以及由此得到的结果。若用户点名某一步，写出这一步为什么成立；错选候选值时展示实际排除依据。沿最终核实的解法写全能复算的中间式，长分式、矩阵、方程组沿用题页原生排印。中间有明确分支或较长细算时可复用可点开的 `method` 步骤。

对照整段真实讨论和本次保存请求选择范围。部分保存时只整理已讲范围，保留待做部分的保护；直接保存题面、尚未作答时保留三个板块及当前可公开内容。具体重点按原消息的证据角色呈现。

## 一次快存

在讲题时已取得的原生保存命令或 `save-next` 上加 `--page-key 当前entity_key`。没有显式键时入口只匹配同一会话、attempt 与题目起始行。已发布区块覆盖各问的考点、关键条件和有证据的薄弱操作时可直接复用。只含题干引文或最后一行答案时，随快存补入缺项。

若题页仍是逐轮讲解，给同一命令传 `--review-outline -`，从 stdin 送 JSON。用题页 status 的当前版本和范围。如下示例的标识须换成本题的真实值。

~~~json
{
  "entity_key": "<原题页键>",
  "expected_revision": 12,
  "expected_scope": {"source_version":"<题面版本>","attempt_id":"<本轮>","access_epoch":"<当前授权>"},
  "sections": [
    "problem",
    "part-two-problem",
    {"id":"recap-rank-formula","basis":"rank-formula","board":"formulas","title":"重特征值与秩",
     "lines":["本题「在正交变换 \\(x=Qy\\) 下的标准形为 \\(y_1^2+y_2^2+4y_3^2\\)」",
              {"latex":"\\lambda=1,\\quad m=2,\\quad n=3"},
              {"latex":"\\dim\\ker(\\lambda E-A)=m\\quad\\Longrightarrow\\quad r(\\lambda E-A)=n-m"}]},
    {"id":"recap-rank","basis":"rank-formula","board":"steps","title":"第一问 · 用重根确定秩",
     "lines":["特征值 1 有两个线性无关的特征向量。",{"latex":"r(E-A)=3-2=1"}]},
    "part-two-method"
  ]
}
~~~

`sections` 第一个 ID 是原题 `problem`。其余可引用当前获准区块或给出整理稿。引用公共题面、图和有用的步骤，移除重复讲解。整理稿的 `id` 以 `recap-` 起，`basis` 是**同一小问已发布的讲解区块**。正文沿用它的 focus、权限与真实证据。板块 `board` 为 `question`、`formulas` 或 `steps`。文字和独立公式用 `lines`，步骤也可用[原生 method](../../kaoyan-math-question-worker/references/teaching-turn.md#解题思路的数据入口)代替 `lines`。只传本题真实的材料，不把解析截图整体嵌到保护页。

快存前已经讲过但原页缺少区块时，沿[原授权入口](../../kaoyan-math-question-worker/references/sidebar-delivery.md)补回相应小问，以当时的用户消息或本轮明确的讲解授权核定内容，保留仍有效的其他小问。若原页尚未建立，用本题原 locator、来源版本、会话和起始行建题面，再补获准讲解。保存回执独立成功，页面失败只补页面。

## 验回和续办

核对 `saved_page.entity_key`、`layout=saved-review`、`coverage` 的题面、公式和解题步骤，逐问对照实际保存范围。板块有内容仍可能缺某一问。浏览器真实渲染及定位以 `checks` 为准；题页关闭或被切到后台时照实给已保存链接。

已取得 Capture 后，纠正内容、版本冲突或补旧题页，只执行显示恢复入口：

~~~sh
python3 数学一回滚复习系统/scripts/capture_current_math.py refresh-page \
  --capture-id 原CaptureID --page-key 原题页键 --review-outline -
~~~

若只需按已发布内容重新验回，省略 `--review-outline -`。原题页已进入别的作答轮次时核对真实身份，避免旧快存覆盖当前学习。请求下一题时，下一题仍用 `next_question` 及其自己的 protected 网址。
