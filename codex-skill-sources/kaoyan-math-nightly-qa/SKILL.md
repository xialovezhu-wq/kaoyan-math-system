---
name: kaoyan-math-nightly-qa
description: 数学正式入库与日终收口。按授权集合核原题、原解及真实学习对话，提交并验回个性化摘要，按当天错步和已核真题考频备好次日五题、建立学习会话，并打印当晚记忆资料。
---

<!-- codex-local-html:begin -->
本机 Codex 展示本科 HTML 时，沿原生入口提交本轮获准内容。新建、切换和同页讲解更新都用 `present`，选中目标标签并核对本轮修订及指定区块。单独展示已登记实体用 `codex_browser.present_html(subject="math", entity_key=原生标识)`。普通 HTML 成品传 `source`。省略 `mode` 时沿用本聊天对该页的显示选择。明确选择侧栏时用 `mode="sidebar"` 在当前聊天窗口打开或切回目标页，指定更新文字可传 `expected_text`。尚待宿主呈现时按 `panel_url` 补投，验回屏幕上的本轮内容。本人明确只要链接时才用 `mode="link"`，聊天使用 `chat_url`。 本轮指定的原生交付格式、应用或显示位置优先。
<!-- codex-local-html:end -->

# 数学正式入库与日终收口

日终正式入库须对齐原课整卷、独立快存及相关讨论，按原题和小问更新个性化摘要。摘要验回后，从当天实际错步抽出可迁移动作，沿[以点概面选题](references/point-review-selection.md)挑明天最合适的五题。每题须练到对应错步且涉及已核高频考点，优先本人错题中有原卷可核的真题。2024 数学一留卷，同题及共享小问一并核查。本人点名的未做题排在五题之后，记录本次对象与进度。

在本机预处理题面、对应小问、原解和个人摘要后，为次日题单建立数学学习会话，首答前只给获准题面。按[睡前纸质复盘](../kaoyan-math-visual-review/references/print-review.md)制作记忆资料，围绕实际错步写出二级结论、指定基本公式、适用条件与做题步骤，沿全局已配置的打印机 Skill 实际打印。当前明确限定只做入库、重排、整卷或其他范围时按本轮要求。

日终明确说“明天做某年真题／第几套”时，正式入库读回后沿[冲刺逐卷备课](../kaoyan-math-question-worker/references/sprint-review.md)指定次日整卷，核回题数、小问数及考点图缓存。本次明确只做整卷时，以指定卷作为次日题单。

“提交执行今天的正式入库”等日终指令按原学习日完成正式入库、摘要验回和一份当晚可直接看读的 A4 复盘资料。指定某段聊天时通读该聊天，逐项对照已有 Capture，把遗漏的学习片段沿同题或公式主题补收，核清只讲过、提示后修正和独立完成的边界。已有正式回执、用户只要求重做呈现时，沿原回执只更换复盘资料。

1. 明确日期、截止日或精确 Capture 集合。读取原生 pending/backlog、原对话和附件，复用已有 freeze/closeout。范围、冻结和逐点编纂见[准备合同](references/formal-preparation.md)；跨日按[截止日回放](references/backlog-through-date.md)。用户材料、机器转录、提示后变化与独立首答分别核来源和时序。
2. 只为已冻结且获准的真实学习事实成稿。现有 Embeddings 按内容哈希复用，Decisions 审查实际采用的候选与成稿；锁内唯一 writer 按原 proof 串行写入。题目或概况更正保留原件、前版和适用条件。按[提交、展示资产和恢复](references/commit-and-recovery.md)办理。每个目标包括 unchanged 都先验 math-teaching-context-v1，再办理 math-fast-intake-closeout-v3；不把 closeout ID 填入先决材料。
3. 原身份核对正式卡、展示资产、[T9 原包归档](references/t9-raw-package-archive.md)和指针。正式层已提交时只续失败的后置步骤。索引、向量、个性化概况按[后置读回](references/postcommit-readback.md)核同一版本，protected 保持保护。只读和普通讲题不启动这些维护。
4. 日终从教学入口回读已接受的摘要，选出反复混淆的对象、条件或符号，跨题合并成[当晚的知识关系图](../kaoyan-math-visual-review/references/print-review.md)。将已有正确起点与仍需记住的关系直接标在图上；待独立检查的动作保留在教学摘要里。分别报告正式回执、摘要读回与可打印成品。次日五题、学习会话和实物打印按上面的日终交付办理。

正常原始证据的读取权限与并发规则见[原生读取合同](references/native-luna-read-contract.md)。旧 A 回包、故障组件或专项回退只读取对应参考。

正式收尾逐点核对 `concept_observations` 的表现、原话及 `application` 中的小问、操作、成立条件、规则 ID。接受个性化摘要后核 `personal_recall` 回执与 `concept_index.version` 同版，再按[本地按点摘要](../kaoyan-math-question-worker/references/personal-recall.md)抽取本批点键：新观察须出现在正式证据，相关待编纂标记须已退场，后来的独立成功与之前的断点都可追溯。若仅这一投影落后，用 `math_personal_recall.py --repo . refresh` 补建；待整理状态落后用原生 pending refresh 验回。

指定范围按[指定范围合同](../kaoyan-math-question-worker/references/prestudy.md)读取 Capture 中的题／小问与已用准备版本。只收口当前授权集合。原 reconcile 验回后按原 session 归档已用字节、刷新余项；已成功的正式事务沿原 ID 只续缺层。
