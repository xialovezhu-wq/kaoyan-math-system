# 历史外发兼容：A 发布后的 B 输入

只有用户明确点名网页交接时才读本页。普通本地B依据同版原件和接受回执直接编题。

A 返回包在本机完成正式 closeout、合并接受概况并验回原生讲题视图，即可用于本地 B。明确要求网页备题时，本页核对外发范围及供网页读取的固定版本。新发布仅在用户明确要求远程访问或外发时办理。

## 固定身份

存在 Bridge 原生 A run 且其状态为 `LOCAL_DECIDED_PUBLISHED` 时，可先固定 B 的来源版本：

```bash
python3 ../Study-Pro-Bridge/study_bridge.py prepare \
  --project B --subject math --date YYYY-MM-DD --run-id B-EXACT-RUN-ID \
  --after-a-run /absolute/verified-A-run.json
```

这条命令只生成/恢复 run 与快照绑定，不会自动导出完整输入 ZIP，不代表已发送网页。多 A 分包必须另将全部 closeout 和 profile 贡献纳入输入，不把某一个 A run 当成当天全部来源。若只有 A 分包的原生 closeout，没有满足该入口的 A run，不伪造 run、跳过理由或已发送记录；直接依据已核验的原生 batch/closeout/profile/publication 回执组成自包含输入并保留原身份。

## 输入内容

沿用当前 `../Study-Pro-Bridge/web-projects/B/PROJECT_INSTRUCTIONS.txt`。在同一输入 ZIP 放入：

- 当前PROJECT_INSTRUCTIONS.txt、WORKFLOW.md、MATH_WEB_ALIGNMENT.md、独立启动提示词、manifest与来源索引；
- 原学习日、精确 batch/run/Capture/package/formal ID 映射，真实 closeout、profile 接受与发布回执；
- 相关完整个人概况、有效teaching_preferences、step_evidence的原状态/scope/coverage、exam_brief及方法投影引用，连同支撑判断的原始会话、原图、正式成稿；同日多批去重后齐全覆盖；
- 使用math_method_context原生选择/物化接口按真实concept/formal身份打包所需方法v2、steps完整依赖、conclusions及其conditions/exceptions/direct_use与原书页；保留原PDF/摘录各自哈希。已附足够正文则复用，同版缺详情走MCP math_methods，不另造方法目录；
- 固定 `source_commit`/`snapshot_id`、逐文件真实 path/SHA-256，以及可续接的缺口。

提示词要求网页按现行 focused-qa-v1 输出少量独立上下文、计算从简的 B 题包，并逐项说明来源入题、合并、有证据无需单问或暂缓。网页原生并发可用于互不依赖的来源阅读和候选问题设计，最后统一去重为一份最多 5 题的题包、一个全局时长预算；不把每个分工各出 5 题拼在一起。所有首答、提示后变化和偏好均有真实引用；只看到助手解释或“懂了”不能记独立正确。

独立启动提示词必须明确：已知步骤直接列出，只补当前具体缺口或连接；本人本轮自述会可作讲解起点，证据类型仍为self_reported，不先测遍前置，未知不等于不会。二级结论带全条件直接用，明确追问或题目要求时才推导；按同版exam_frequency/exam_context读取统计范围，按已核question_route_reference/choice_fill_guidance检查选填技巧的条件与排除边界。将具体答案、结论与局部提示留在私有层，不因浓缩而泄漏学生待答题。

新输入复制当前三个规则文件的真实字节并在manifest记录哈希，提示词标明随包版本；旧包、已收到交接与active/paused会话只按原身份恢复，不用今日模板覆盖或重生成。

历史冷目录的 `build_B.py`、`build_B_input.py` 可能绑定旧日期、旧快照或视觉阅读合同，只作为参考，不直接复跑。手工构造本批输入时遵守现行字段，不调用外部模型做额外评测。

## T9 与回传

新输入、临时解包、脚本和日志从开始就写入经核验的数学 T9 批次目录，手工产物先 `storage_map.py check-output ... --subject math`，完成后只登记本批并读回。调用使用 `tempfile` 的 `open_package.py` 前，将 `TMPDIR` 设为该已核验批次内存在的临时目录；不能落回系统临时目录。当前实际学习所需的题目、摘要、队列及运行状态仍保留本机。

将输入 ZIP 与提示词交给用户手动传入；收到网页题包后按主 Skill 检查、预处理，用户开始后一次一题。B 真正学习后的原始证据仍走 preserve，再由已授权审核流程更新概况。若 C 已并发准备，B 审核后的新事实只触发原生 freshness/资格复核，不静默替换正在学习的 C 队列。
