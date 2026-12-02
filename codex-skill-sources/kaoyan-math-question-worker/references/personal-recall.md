# 本地按点摘要

讲解先按北京时间找 `.private/math-prestudy/days/YYYY-MM-DD/current/`。其中 `profiles.sqlite3` 是[每日备课](../../kaoyan-math-daily-prestudy/SKILL.md)生成的逐点正文。命中时回执的 `preparation.source` 为 `daily`；当天材料缺该点时为 `global`。未准备当天时沿原全局 reader。指定题号先用 `daily item` 保留小问授权。

在数学项目根用现有讲题入口按规范名称、`MATH-CONCEPT-…` 或摘要 SHA-256 直接读取。通常 `resolve --for-teaching` 已给点键，可用时还有 `teaching_inputs.points[点键].personal_recall`。点已明确即可直读，预算不足也无需从头查题库。

~~~sh
python3 错题知识网络/scripts/math_teaching_context.py --repo . recall --point '正定矩阵' --view after_attempt
~~~

先读当前允许视图。`direct` 可取得逐点判断、条件、已核原句、公式正文和卡级来源；`after_attempt` 取获准的短摘要、结果类型和不泄题的卡点提醒。`protected` 保持题面范围。看指定规则用 `--rule`，回看某道题用 `--question` 和可选的 `--part`；`--limit`、`--offset` 可续读。`profile_sha256` 绑定正式投影，`version` 还区分视图及待编纂证据。

**取回之后再选。** 如题给实对称矩阵的谱，优先谱判据；只有行列式且要求判具体子块正定时，才调顺序主子式。比较本题真实首答与标记中的原用法、条件、日期及提示先后。同一概念下不同操作可分别成立。后续独立做对会降低早先同操作错步的讲解权重；只凭同题、同日多次追问或材料命中不作此判断。

`evidence.formal` 来自有效逐点观测，`pending_candidate` 只支持快存阶段的原话定位。`related_card_context` 是卡级材料，`materials` 是数学材料。未知、撤回或过期资料按返回状态处理。教材候选、旧例和原始整包另有用途；仅有确切缺项时回读对应原件。

例如查“顺序主子式判定正定”并限定 `--rule FCE-A16-2027`，可读已核到这条判据的旧操作。旧观测有具体错步但还没有规则级标记时，按点键读取，再作本题适用性判断。正式语义稿的 `intake_point_marks` 是提交时的标记；历史更正和当前来源状态以调用时的有效观测为准。
