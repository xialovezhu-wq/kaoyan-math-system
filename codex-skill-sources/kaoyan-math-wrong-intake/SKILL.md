---
name: kaoyan-math-wrong-intake
description: 用户明确保存数学当前题时，封存原消息与附件，在原题网址更新题面、二级结论与基础公式、可逐步复算的解题思路。晨练获准续题时随同验回并推进队列。
---

<!-- codex-local-html:begin -->
本机 Codex 展示本科 HTML 时，沿原生入口提交本轮获准内容。新建、切换和同页讲解更新都用 `present`，选中目标标签并核对本轮修订及指定区块。单独展示已登记实体用 `codex_browser.present_html(subject="math", entity_key=原生标识)`。普通 HTML 成品传 `source`。省略 `mode` 时沿用本聊天对该页的显示选择。明确选择侧栏时用 `mode="sidebar"` 在当前聊天窗口打开或切回目标页，指定更新文字可传 `expected_text`。尚待宿主呈现时按 `panel_url` 补投，验回屏幕上的本轮内容。本人明确只要链接时才用 `mode="link"`，聊天使用 `chat_url`。 本轮指定的原生交付格式、应用或显示位置优先。
<!-- codex-local-html:end -->

# 数学当前题快速保存

<!-- t3-study-panel:begin -->
T3 默认沿本科原生整题／整篇入口把已获准内容交给全局浏览器，在绑定的 学习外屏 呈现。本轮需要展示的更新选中原页并验回指定内容可见。快存继续使用原生证据和回执。仅当用户当轮明确指定 T3 侧栏时使用分栏兼容入口（由宿主配置定位）。
<!-- t3-study-panel:end -->

只在用户明确保存或已授权逐题保存队列中明确结束本题时封存。答对、自报理解和讲题阶段缓存的原消息定位均不触发 Capture 写入。B 变式走独立复盘入口。

## 快存默认入口

本人更正已快存题的实际学习日时，用[原生学习日更正入口](references/native-save.md#更正已快存题的学习日)按同一 Capture 追加更正，并核对两日的待整理记录。

**普通 Codex 单题已有原题页和已知附件角色时，首次调用直接传 `--page-key` 和原学习日期。** 省略 `--rollout`，由原生入口读取同题起始消息、题号和作答轮次，沿当前会话的原始分段读到本次快存请求。每次遇到这类题都走此入口，适用范围与具体题号或会话无关。边界或附件信息确实缺失时才做一次 prepare。命令见[原生保存参数](references/native-save.md)。

复用讲题时已确认的题目、会话、attempt、queue/item、消息起止、附件角色与已有卷面。按原消息顺序**完整保存原题、本人首答、助手提示和解释、后续修订及原始附件**。没有卷面则省略solution参数。保存本身不评分，不更改掌握或长期调度。已经展示的合规图可按原 HTML 附件合同保存；点图、拖动、复制和助手推导都不是独立作答。

快存回顾里要定位“这个点还有哪些考法”时，沿[按日考法映射](../kaoyan-math-question-worker/references/sprint-review.md)复用讲题时的原学习日、卷、小问和点键。日期入口在 `.private/math-prestudy/days/YYYY-MM-DD/`，用 `sprint point --date 原学习日 --point 点键` 读已备考法；日期未命中才补查全局个性化摘要和数据库。只把本轮实际讲过、展示过的旧题和步骤作为教学引用封存，备课材料本身不构成本人的作答。

快存同时收好**原网址的三板块回顾页**。以本次要存的各小问为范围，将题面、条件明确的二级结论与基础公式、可逐步复算的解题思路按[快存题页](references/saved-page.md)排好。用户点名的卡点放到实际使用它的那一步。复用已有合适区块，缺项或多轮重复时由当前讲题者整理成 `--review-outline -` 随原生快存提交。保存动作本身不解锁尚未讲的答案。

快存整理**二级结论与基础公式**时，同一考点保留一句有辨识度的题面原话，再接它能调用的定义、判据和结论。按[真题表述对照](../kaoyan-math-question-worker/references/exam-wording.md)复用讲题时核过的原句和出处。保留题干的中文和符号，公式表达后续结论与必要的补充条件。已发布条目若只剩抽象公式，或把待证目标当成已知，在回顾页改好。

快存页还须保留**本题考什么、哪些操作曾错、目前哪一步仍需提示**。复用已核的本题作答、同点错题及较新的复做证据，按[公式区的取舍](../kaoyan-math-question-worker/references/question-recap.md#公式区的取舍)编排。曾漏用的定义、混淆过的判据和用户点名的同题性质各就近给出；能独立调出的步骤压缩。页面上的个人说明引用具体记录，原包继续保存原话。

本轮有确切的不足、提示后订正或应保留的独立正确步骤时，将[逐点候选标记](references/point-marks.md)随快存写入本地哈希映射。用同一 Capture 读回；已封存的题只补标记。正式入库再核定其归属。

Codex 当前学习队列（`math-examstyle-five-prepared-v1`）中，用户要求“快速入库并展示下一题”，或在已获逐题保存授权的队列中明确结束整题并续题时，直接执行 `python3 数学一回滚复习系统/scripts/capture_current_math.py save-next --queue-id 队列ID --item-id 刚结束的整题ID`。将回执的安全题面交给整题页 queue 入口；当前轮次的展示状态只在数学展示目录维护。首等 5 秒，仍在运行就**在同一次工具调用中续等原进程**。从这笔回执展示下一题完整原图及全部小问，等首答。首次接线或恢复见[晨练一次快存与续题](references/queue-save-next.md)。常规调用直接使用已知会话和题目定位。

只要求保存、正在处理单独小问、其他队列或 Claude Code，沿已有授权运行 `数学一回滚复习系统/scripts/capture_current_math.py`；定位缺失时使用原生 prepare。两种客户端的具体命令、原始图片及末尾助手消息的边界见[原生保存参数](references/native-save.md)。显式“保存并回顾”由[讲题入口](../kaoyan-math-question-worker/SKILL.md)在保存前复用同题资料完成；若回顾在保存请求后展示，用其精确可见末行作 `--end-assistant-line`，保留原 `--end-user-line`，不把它另标成卷面。

用 stage/record 的 recorded 或 noop、同一 package/Capture ID、formal_write_count=0 和 score_write_count=0 验回。再核对 `saved_page.coverage` 中每个已讲小问与复习重点、原页版本及显示回执。缺失的题页后处理按原 Capture 调 `refresh-page` 续办。回复给**原题页的聊天链接**和原包链接。已要求续题时展示下一题。补充原事件或日志确有缺口再用[人工恢复](references/manual-capture.md)。用户明确要求当即正式入库时用[正式收口](references/immediate-full-closeout.md)。

只把已保存的原话当作待整理证据。额外 OCR、衍生稿或正式语义审核遵循各自授权；完整事实包保留原件、原日期和来源身份。

来自指定范围的真实作答按[指定范围合同](../kaoyan-math-question-worker/references/prestudy.md)给原 capture_current_math.py 附 study-session、study-item。原包保存本次实际送达引用；原生快存成功而关联待办时，只续该 Capture 的 link-capture。


## 快存流程改动的落地

以后每次修改数学快存流程，**把改动接到用户平时使用的原生入口，更新快存 Skill 的默认走法和受影响的参数，并同步项目源和本机安装版本**。用受影响的正常入口验回题目、作答轮次、原始消息和附件。已有学习记录用只读验回，需要验证写入时用隔离样本。若说明提速，分别说明原生命令分阶段耗时和用户整轮等待，按实际验回确认哪一步已生效。
