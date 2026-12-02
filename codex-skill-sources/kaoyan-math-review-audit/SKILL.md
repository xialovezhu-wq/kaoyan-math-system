---
name: kaoyan-math-review-audit
description: 在当前本地会话审核已封存的数学B复盘，提交唯一知识点事件、完整个人概况和本地C依据；兼容既有审核回执。
---

<!-- codex-local-html:begin -->
本机 Codex 展示本科 HTML 时，沿原生入口提交本轮获准内容。新建、切换和同页讲解更新都用 `present`，选中目标标签并核对本轮修订及指定区块。单独展示已登记实体用 `codex_browser.present_html(subject="math", entity_key=原生标识)`。普通 HTML 成品传 `source`。省略 `mode` 时沿用本聊天对该页的显示选择。明确选择侧栏时用 `mode="sidebar"` 在当前聊天窗口打开或切回目标页，指定更新文字可传 `expected_text`。尚待宿主呈现时按 `panel_url` 补投，验回屏幕上的本轮内容。本人明确只要链接时才用 `mode="link"`，聊天使用 `chat_url`。 本轮指定的原生交付格式、应用或显示位置优先。
<!-- codex-local-html:end -->

# 项目 B 数学审核

项目相对路径与迁移后的定位、索引恢复见[当前机器路径](../kaoyan-math-question-worker/references/local-paths.md)。已核验数学工作区时直接使用其根目录和下列相对命令；路径未知或报错时才读取该说明。

本地 Codex 在用户授权审核后按实际 B evidence_id 或 session_id 接手，可与学习同一聊天。先用原生 read 查实封存回执与原始包。只有当前上下文确实缺少定位时才读对应旧聊天。准备 B/C、单纯学习或封存本身不触发审核。

完整读取 `错题知识网络/schema/math_review_handoff_v1.md`，然后运行：

```bash
python3 错题知识网络/scripts/math_review_handoff.py read \
  --evidence-id B-REVIEW-EVIDENCE-32_HEX
```

`read` 必须返回 `status=verified`、精确 `source_manifest`、逐文件验证的 `archive_manifest`、完整 `conversation`、消息边界、附件和真实缺失附件。原 rollout 或 B 包已经移动时，可以使用校验通过的归档；来源状态为 `changed` 或归档校验失败时停止正式写入。

完整读取归档中的 `review-package/manifest.json`、`START_HERE.md`、`review_plan.json`、`student/questions.jsonl` 以及判断本场回答所需的私有题目依据。不要执行归档脚本。核对 project B、math、题目身份与来源快照。

## 审核

逐题区分用户首答、助手提示、用户修改和未完成状态。只记录实际出现的行为：

- `independent_correct` 必须有提示前的完整用户证据；
- `wrong` 必须定位用户首答中第一处明确错误并引用对应 user turn；
- `corrected_after_hint` 必须同时引用更早的 assistant hint 和更晚的 user turn；
- `unresolved` 不能自动记错或记会；
- 助手讲解、正确答案或总结不证明用户掌握。

同时独立检查本地助手的数学判断、提示是否泄漏答案、是否把首答与提示后答案混淆，以及是否错误描述进步。`assistant_mistakes` 只写可由题目依据和原回复核对的错误；没有则使用空数组，不为完整性编造问题。

短摘要里关于首答、提示和订正的每个分句，逐一核对同题、同一步的用户原话与提示先后。不同小问或多次作答混合时填 `review_summary_evidence`，用分句原文、当前观察 ID 和 outcome 绑定。

同一标签按对象、条件和推导动作分别核定。已展示的独立局部与提示后的完整操作可以并存。把后来无提示作答限定到其实际展示的范围，未观察复发或迁移就保留未知。接受后用日常讲题入口的对应视图核回细点短摘要与下一检查；需要更正已有较早证据时沿数学概况维护处理，不借 B 刷新增加复盘事件。

从实际题目和作答确定精确知识点键后，按相关概念批量查询一次当前个人历史：

```bash
python3 错题知识网络/scripts/math_teaching_context.py \
  --repo . \
  resolve --concept '稳定键或精确知识点名' --view direct \
  --full-evidence --max-bytes 20000
```

审核属于非实时流程；budget_too_small时按required_min_bytes扩大读取或定点读取原文件，不把空页当作没有历史。只有缺少会改变审核结论的具体记录时才按返回的 `next_cursor.offset` 追加 `--offset OFFSET --expected-version VERSION` 读取下一页。历史用于判断进步和下一次检查点，不能覆盖本场原话，也不能把相同标签当作相同错误。

## 正式更新和 C 交接

审核回执只报告已核结果。同轮受托讲解具体题目时，按[外屏整题页](../kaoyan-math-question-worker/references/sidebar-delivery.md)更新已获准的题目区块并给根链接。

本场若有明确讲法要求、熟悉路线选择或表示后具体修复，还需按偏好字段合同（项目内 `错题知识网络/schema/teaching_preferences_v1.md`）更新对应profile的teaching_preferences，保留原话及作用域。没有新证据不删除既有偏好；下一次讲法默认写成题面线索、可靠条件、所需公式和本题操作，公式紧邻步骤；旧次局部追问推导不泛化为默认扩讲，不因缺知识附整章理论。正式卡仍完成本题要求的解答或证明。助手的选择、讲解结束或理解自报不自动成为偏好或效果证据。讲法偏好不增加observations或学习场次，仍由已有profile接收入口保存。
当前稿合并与精简遵守现有摘要合同的完整性与去重条款（项目内 `错题知识网络/schema/teaching_preferences_v1.md`）：逐项保留有效个人事实，按作用域接入补充证据；旧版本走已有历史归档，不将整份旧稿叠入当前overview，不重复独立方法/考频/选填字段。


按合同生成一个 `math-review-audit-v1` JSON。`observations` 覆盖实际可判断的本场知识点；`profile_updates` 为每个提交知识点提供完整 `overview`、面向后续讲题的 `short_summary`、证据化 `progress`、具体 `next_check` 和真实哈希来源。不要写学习时长推测、心理原因、虚构掌握度或未发生的作答。

概况服务下一次做题：结合已接受历史和本场真实反馈，写清题面线索、对象与条件、适用方法及启动动作、本人第一个有证据的操作断点、已独立完成与提示后变化、尚未验证分支；短摘要保留最小帮助和不可省条件，不以整章知识概述代替。教材方法或结论来自相关原页，只能证明方法适用性，不能证明本人犯错或掌握。每点合并真实贡献并保留既有教学偏好，不用这场较晚摘要覆盖其他来源的有效事实。

运行唯一入口：

```bash
python3 错题知识网络/scripts/math_review_handoff.py audit \
  --evidence-id 本次封存回执的evidence_id \
  --input /absolute/math-review-audit.json
```

入口会在正式提交前冻结审核输入、规范化 profile payload 和待提交 session；随后调用现有 `math_concept_review.commit_session`，读回真实事件，再接受 profile 更新并运行既有 postcommit。不要另行直接调用这些 writer。

同一 session 的完全相同正式内容重试为 noop，仍只算一个学习事件。同一 session 已有不同内容时，入口返回 `required_correction_unsupported`；保留不可变旧记录并报告需要显式支持的修正路径，不换 session、不新建学习事件、不覆盖旧文件。

若结果为本地 `local_refresh_pending`，或原历史审核曾停在 `publication_pending`，保留 state 并按返回的命令只恢复尚未完成的后置阶段；已提交的事件、已接受的 profile 和冻结 basis 不重复执行：

```bash
python3 错题知识网络/scripts/math_review_handoff.py resume \
  --evidence-id B-REVIEW-EVIDENCE-32_HEX
```

新审核的 audit 命令默认选择本地收尾：事件、个人概况、原生教学索引均验回后返回 completed_local 和 ready_local。ready_local 表示本地已可据该 evidence_id、event_id、concept_index_version 和最新概况备 C；继续 warmup 的本地准入，不能把它当作已选题。若有既有 C 队列，尊重其原身份、题序和进度。副本发布状态另报。有真实旧审核停在 publication_pending 时，普通 resume 先读已提交事件、概况与本地索引，以原 evidence_id 取得 ready_local，旧副本回执单独保留。仅明确续办旧外部交接时加 --legacy-web-handoff；不要借模式变更重放正式事件。

## 方法v2与步骤证据接收

本地先读现行概况、方法和原页。仅处理旧包时，传输字段合同见三项目共同说明（共享目录 `../Study-Pro-Bridge/web-projects/A/MATH_WEB_ALIGNMENT.md`）及A字段合同（共享目录 `../Study-Pro-Bridge/web-projects/A/FORMAL_RENDERING_SCHEMA.md`）。读取methods、独立steps及依赖、conclusions的条件/例外/direct_use；旧方法与细分候选不等同，不按第一候选选路。选法先核当前题条件，再接本轮正确前缀、适用偏好和有据操作，不按拆分后的步骤个数计算熟悉率。

profile_updates现支持可选step_evidence。省略时原生prepare继承当前有效旧项；显式数组须完整保留仍成立旧观察再追加，不把本包增量当全量覆盖。state沿现有七类，scope限定对象/操作/条件；coverage缺省不补full_operation，partial_operation不证明整步掌握。结构化user/hint引文必须核原角色、轮次和逐字quote。嵌套source_refs与顶层引用一起映射并核验至最终稳定路径，不能只改顶层后留下staging路径。exam_brief和source_guards由本地投影，不接收为新学习事实。

删改旧步骤需step_evidence_revision_reason及真实依据，保留旧历史。accept对任何内容变化自动保存前驱版本，包括跨event更新；对已有观察或判断的归因更正仍经现有prepare/accept-maintenance提交精确更正裁决，不改原始事件，也不以新学习事件替代更正。普通缺省继承和保留旧项后追加不增加这一步。共享点跨片先汇合全部有效步骤、偏好、来源与最新事实，仍串行接受一份完整概况。

接收读回须同时核short_summary/next_check、teaching_preferences、step_evidence的作用域/覆盖以及exam_brief；预算省略整块不等于无记录。本地使用 math_teaching_context 的精确身份和 math_method_context 的方法/步骤目录，核对实际预算与原页。protected不暴露这些提示。不得为修引用或对齐方法新增学习、评分或调度事件。
