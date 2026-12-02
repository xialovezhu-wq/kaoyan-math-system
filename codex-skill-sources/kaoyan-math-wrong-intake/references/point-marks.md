# 快存和正式逐点标记

讲题时保留“哪一个点、哪一问、做了什么、什么条件下卡住”，连同真实用户消息与前置提示。快存中将 `point_marks` 加入 `--review-outline -` 的同一个 JSON，页面已经整理好时也可单独用 `--point-marks -`。其值形如：

~~~json
{"marks":[{"concept":"正定矩阵","outcome":"wrong","detail":"把题给的正定条件当作正交条件。","application":{"part":"Ⅱ","operation":"区分正定与正交","conditions":["题干给出正定条件"],"rule_ids":["FCE-A16-2025"],"reminder":"曾混用正定与正交的性质。"},"user_evidence":[{"sequence":16,"quote":"又因为 B 是一个正交矩阵"}],"hint_evidence":[]}]}
~~~

题号、点名、原话与从 1 起算的序号须来自本包。`outcome` 选 `wrong`、`unresolved`、`corrected_after_hint`、`independent_correct`，后两者分别要求已核前置提示、已核独立作答。多次追问可给同一操作列多条原话。`reminder` 用无等式、无答案的短句提醒下一步，例如“先检查投影面的垂直方向”。题内数式、等号和订正细节写入 `detail` 或条件。可直接随同一次命令写入和读回。纠正已有标记集时提供之前的 `expected_version` 和完整新集；原版本保留。

已保存题目用 `python3 错题知识网络/scripts/math_personal_recall.py --repo . mark-pending --capture-id 原ID`，从 stdin 输入上述对象。正式编纂前用同入口 `pending --capture-id 原ID` 查看当前包的候选；逐项对照原件后，把适用的 `application`、规范点键、真实表现与原话证据送入正式 `concept_observations`。关闭或补正来源后，失效候选退出讲题查询。恢复展示或标记均复用原 Capture。

随快存提交时验回 `saved_page.point_marks.status=ready|noop`。发现未编目的真实细点时，候选先用规范名称计算稳定点键；正式编纂时再核卡片知识点归属。仅标记部分失败时按当前 Capture 补标记，保留已经完成的封存和题页。
