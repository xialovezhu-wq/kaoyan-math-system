---
name: kaoyan-independent-review
description: 用户明确请求数学逐题问答、测验或项目 B 独立复盘时，本地备 3–5 个问题并按真实会话封存证据；数学晚间或睡前总结默认转知识卡片。
---

<!-- codex-local-html:begin -->
本机 Codex 展示本科 HTML 时，沿原生入口提交本轮获准内容。新建、切换和同页讲解更新都用 `present`，选中目标标签并核对本轮修订及指定区块。单独展示已登记实体用 `codex_browser.present_html(subject="math", entity_key=原生标识)`。普通 HTML 成品传 `source`。省略 `mode` 时沿用本聊天对该页的显示选择。明确选择侧栏时用 `mode="sidebar"` 在当前聊天窗口打开或切回目标页，指定更新文字可传 `expected_text`。尚待宿主呈现时按 `panel_url` 补投，验回屏幕上的本轮内容。本人明确只要链接时才用 `mode="link"`，聊天使用 `chat_url`。 本轮指定的原生交付格式、应用或显示位置优先。
<!-- codex-local-html:end -->

# 项目 B 数学独立复盘

项目相对路径与迁移后的定位、索引恢复见[当前机器路径](../kaoyan-math-question-worker/references/local-paths.md)。已核验数学工作区时直接使用其根目录和下列相对命令；路径未知或报错时才读取该说明。

## 触发范围

普通“今晚复盘总结、睡前复盘、整理今天知识点”转kaoyan-math-visual-review，直接给知识点、解题思路、二级结论及条件的阅读卡片。仅明确逐题提问、测验或B独立复盘才执行下述问答。已有active/paused按原身份续接；读过答案不能当未提示测验。

## 明确问答请求：少量逐题问答

直接由当前本地 Codex 依据已提交的学习事实与已接受概况备题和逐题学习。只要求备题或检查时不开始学习。

通常3–5个主问题、最多5个，有价值的断点少就少出；思考、回答、反馈和收尾合计约10–15分钟，900秒是上限而非最低时长。默认没有备用题、固定追加题或每题复述。同一断点的多个来源合并，单题不塞多个独立任务。全部输入逐项注明入题、合并、有证据无需单问或本次暂缓；范围核对齐全不等于本场逐点检查齐全。

每题独立可答：完整给出对象与符号角色、条件、范围、必要数值和当前目标。不用“原题、上题、刚才那个图”代替题设，不要求回翻原卷或记住上一题答案。依赖前问时直接提供已核验必要结果，标为已知输入；当前所求仍保护。删掉所有其他题，本题仍应能作答，其他题的答案不能成为前置。

优先检查定义、条件、第一动作、关系、边界或错误步骤的修正。若不是计算断点，给出无需检查的中间数值，只要求判断或列关键关系，不重算整道题。只有原话/草稿证明某一步算错时，才单独抽出该步，用必要操作数和单位重算一次。辅助小场景标为复盘自编，不冒称原题或本人经历。

按真实首答、提示后修复、仅认可解释及未验证边界选重点，不推断无证据的错因。参考答案、纠错结论和提示放私有层；不先在开场总结中泄露本题答案。提问等待首答时仅给许可的题面。开始纠偏、给当前题思路或解锁答案时按[外屏整题页](../kaoyan-math-question-worker/references/sidebar-delivery.md)更新当前获准的 section，聊天给文字、原生公式和根链接。私有参考与下一问不写入页面。

## 本地备题

从指定 A 学习日的全部实际 closeout、概况接受回执、已归档 Capture 和原图核范围，读取相关本机完整个人概况、方法、步骤、结论与必要教材页，按目前的具体缺口备一组独立问题。固定各来源本地路径和 SHA-256；若 A 尚未完成，仅恢复已授权的缺层。每个来源有入题、合并、有据无需单问或暂缓去向。既有已备 B 优先按原包继续。

直接在经核验的数学 T9 工作目录形成 review-package 目录：manifest.json 写 project=B、subject=math、实际 run_id、authoring_origin=local_codex 和除自身外逐文件 path/size/sha256；START_HERE.md、review_plan.json（review_policy=focused-qa-v1、question_ids、wrapup_seconds）、student/questions.jsonl（每行 question_id、prompt、time_budget_seconds），另放私有考查依据、提示、参考答案及来源。用本 Skill 自带 open_package.py 传目录 --directory 做确定性校验，检查学生题面和私有资料隔离。保留同一已核题包，直接给可开始的结果。B/C 可在 A 本地成功后分别备，既有 ACTIVE/PAUSED 继续原进度。只有明确处理历史网页输入时查 references/web-input-after-a.md。

## 兼容与恢复

历史题包、HTML和已封存证据不重写；热启动词随旧包提到网页上传或转交，只是当时的传输说明。在本机恢复时直接读取现有包及原始回执，在当前会话执行其学习步骤；缺来源按原归档/索引定位，不能将重新上传作为默认恢复动作。用户现在开始旧题包时按新体量选适合问题并说明未纳入范围，已有active/paused会话按当前进度续接。明确要求阅读或直接讲解时服从，不强迫问答；读过的答案不能当未提示测试。只有收到partial/blocked恢复包或真实缺项时才转kaoyan-math-web-recovery，复用已完成问题和证据，按当前小体量补缺。

## 接包

返回包工作副本、解包和日志写入经 `storage_map.py check-output ... --subject math` 核验的数学 T9 批次目录；先创建其中的临时目录并将 `TMPDIR` 指向它，再运行下面的解包入口，完成后登记本批并读回。实际学习需要的题目、摘要与当前队列继续保留本机；T9 不可用时不静默改写系统临时目录。

运行本 Skill 的 `scripts/open_package.py /absolute/review_package.zip`，校验项目、学科、成员路径与实际字节哈希后解包。不执行包内脚本。目录包可加 `--directory`。失败时报告具体缺项，不修改源包。

读取返回目录中的 `manifest.json`、`START_HERE.md`、`review_plan.json`、`student/questions.jsonl`。确认 `project=B`、`subject=math`、固定来源版本和计划；其他学科包不接收。结构校验后检查独立上下文、低计算量和答案保护，不能将校验通过冒充题目质量已核验；缺条件只补可核实前提。准备不计入学习时间；用户开始后记录真实开始时间和本场首条消息的JSONL物理行号。

每次只展示一道学习者安全题并等待真实作答。答清楚就简短反馈并进入下一题；有歧义才问一个针对性追问，重新给足当前条件。卡住时给最小提示；连续两次仍无进展或用户要求讲解时直接讲清当前题，标明提示/讲解暴露，不无限追问。私有答案只用于判断，不提前公开本题或后题答案。约15分钟或用户要求结束时按实际完成范围收尾，追问和讲解计入预算，不加一套迁移题。首答、提示和修改分别保留；未问到、未作答不算完成。全程不调用快速入库、Capture、standalone正确记录、题级评分、FSRS、campaign或普通正式入库，不把助手解释写成用户理解。

## 只封存原始证据

本地数学任务结束时记录真实结束时间。不要生成 `concept-review-session-v1`、知识点观察、summary、错因、掌握度、正式卡或 C 包。完整原话和附件由固定入口一次封存，已授权正式审核时，同一会话在封存成功后进入 review-audit，读取完整证据。仅要求学习/保存则止于封存。

如需定位收尾消息行，只运行一次：

```bash
python3 数学一回滚复习系统/scripts/capture_current_math.py messages \
  --rollout CURRENT_TASK_JSONL --session-id CURRENT_SESSION_ID --limit 20
```

随后运行一个保存命令；精确参数合同见 `错题知识网络/schema/math_review_handoff_v1.md`：

```bash
python3 错题知识网络/scripts/math_review_handoff.py preserve \
  --rollout CURRENT_TASK_JSONL --session-id CURRENT_SESSION_ID \
  --study-date YYYY-MM-DD --started-at 'REAL_START_WITH_OFFSET' --ended-at 'REAL_END_WITH_OFFSET' \
  --start-line FIRST_B_LEARNING_MESSAGE_LINE --end-user-line FINAL_B_USER_MESSAGE_LINE \
  --end-assistant-line FINAL_VISIBLE_ASSISTANT_MESSAGE_LINE \
  --review-package /absolute/review_package.zip \
  --artifacts-json /absolute/artifacts.json
```

没有助手收尾或附件映射时省略相应参数。只接受 `recorded|noop`、零 Capture、零正式写入、零语义观察且读回通过的回执。本地题包按实际聊天与 run_id 绑定，后续日期的另一场 B 可在同一聊天进行；保存返回的 evidence_id 标识本场。重复同一范围或同一包冲突时保留旧证据，不换 ID 重记。

结束回复给出B任务链接或任务ID、session_id、evidence_id及回执定位，并按真实作答简短说明已检查与未检查范围。若只要求学习或保存，此处结束；用户已要求正式审核时，当前会话立即用 kaoyan-math-review-audit 和真实 evidence_id 继续到本地正式读回。未要求选题时不生成 C 包。Claude会话若保存入口不支持其真实转录格式，保留原始路径与具体缺口，不伪装Codex JSONL或声称保存成功。

用户要求停止所有操作时立即停止，说明实际学习和保存状态。

## 2026-10-23 方法与个人步骤对齐

读取本地有效 teaching_preferences、step_evidence 的 scope/coverage、exam_brief 和真实教材方法/原页；资料来源与本人成绩分开。既有网页包按原合同补充校验，不能把发布过的旧摘要冒充当前版本。
