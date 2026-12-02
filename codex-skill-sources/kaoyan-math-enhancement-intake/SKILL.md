---
name: kaoyan-math-enhancement-intake
description: 获准的数学 A 增强或正式编纂默认在本地按 Capture 集合提交并读回。已有真实 A 回包时沿原批次接收。
---

<!-- codex-local-html:begin -->
本机 Codex 展示本科 HTML 时，沿原生入口提交本轮获准内容。新建、切换和同页讲解更新都用 `present`，选中目标标签并核对本轮修订及指定区块。单独展示已登记实体用 `codex_browser.present_html(subject="math", entity_key=原生标识)`。普通 HTML 成品传 `source`。省略 `mode` 时沿用本聊天对该页的显示选择。明确选择侧栏时用 `mode="sidebar"` 在当前聊天窗口打开或切回目标页，指定更新文字可传 `expected_text`。尚待宿主呈现时按 `panel_url` 补投，验回屏幕上的本轮内容。本人明确只要链接时才用 `mode="link"`，聊天使用 `chat_url`。 本轮指定的原生交付格式、应用或显示位置优先。
<!-- codex-local-html:end -->

# 数学 A 本地编纂

常规日终正式入库验回摘要后，沿[晚间纸质复盘](../kaoyan-math-visual-review/references/print-review.md)把当天实际错点整理成一份可直接看读的睡前导图。用户另行明确要求次日选题时，沿[以点概面选题](../kaoyan-math-nightly-qa/references/point-review-selection.md)办理。

新本地非空批次在本机版本与原件固定后执行数学本地正式质量 v1（项目内 `数学一回滚复习系统/schema/formal_quality_v1.md`）。写前 proof 绑定采用位置和实际成稿，沿原生 freeze/closeout、概况和本机质量回执续办。

用户要求数学 A 增强或正式入库时，本次 Codex 直接编纂并提交。以原生 backlog-through-date、pending、已有 freeze/closeout、原始全对话和附件圈定范围，核对正式卡与本地完整概况、方法/步骤/结论和教材原页。按题成稿、每知识点合并一项更新，审明独立首答、提示依赖和未验证边界，走 [nightly-qa](../kaoyan-math-nightly-qa/SKILL.md) 的原生单写者、归档、概况 prepare/accept、教学生效读回。新工作直接出正式结果；任务暂停时保留实际分工、草稿和回执，按原身份只补缺层。

按板块分工时内部最多5片，用户无须接送。已收到真实旧包才用下面的专属接收合同，复用可靠成稿，其旧快照/发布证明只约束旧包。本地审核和后续 B/C 以已接受并读回的本地版本继续。只有用户明确要求远程访问或外发时才另行发布。明确只要打包或只读时尊重该范围，不作正式提交。

系统升级、合成验收及只读盘点不消费待办。使用已有向量缓存和 Decisions 审查实际采用的候选与成稿。

本地 A 编纂时按每个冻结的 Capture 回读[逐点候选标记](../kaoyan-math-wrong-intake/references/point-marks.md)及原话。在 `concept_observations` 中用原点键记录各个确实观察到的操作、条件、结论 ID、表现、用户与提示序号；可采用的 `application` 随正式观察一起提交。新旧证据分开：在 `profile_updates.short_summary` 写哪一步曾错、何时仍依赖提示、哪一步已有独立验证；本批不足以归属某点时保留原因。accept 后读回 `intake_point_marks` 及有效的本地按点摘要，确认该 Capture 退出待编纂候选。同一操作以后独立完成时也要更新。

确有旧 ZIP、分片或返回错误时查[旧包接收](references/legacy-return.md)。同一知识点的多份草稿按[概况合并](references/profile-consolidation.md)和[步骤证据](references/profile-evidence.md)核对。工作副本及归档验回按[T9 中间文件](references/t9-intermediates.md)。

带[指定范围合同](../kaoyan-math-question-worker/references/prestudy.md)关联的包逐题回读真实轨迹，准备建议只用于核定位。历史归因订正走 maintenance，漏检走派生修复；以原生接受后的完整刷新和日常教学读回收口。

历史概况维护时，将短摘要里每个新增的独立或提示后作答判断，与同点、同题步的完整原话配对。涉及多次作答或不同范围时，概况行的 `summary_evidence` 逐项给 `text`（完整分句）、`outcome` 与 `evidence_id`。步骤依据用 `step:<步骤证据规范 JSON 的 SHA-256>`，正式观察用 `observation:<事件 ID>:<原观察 SHA-256>`，并核本轮来源与有效纠正。已提交的维护按原回执恢复。
