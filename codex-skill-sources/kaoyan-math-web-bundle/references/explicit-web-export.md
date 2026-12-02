# 仅明确指定网页传输时使用

## 交付多个ZIP和对应提示词

```sh
python3 错题知识网络/scripts/math_A_topic_batches.py build --web-transport --plan /absolute/plan.json --output /absolute/output-directory
```

最终分片硬上限为5片，少量材料可以更少，不强凑5片。原生`--max-shards`默认5且只允许1–5；未获用户新的明确授权，不通过改代码、拆成多个批次或另加总包绕过上限。每包6题、35000原始对话字符、80MiB递归解包体量是软目标：加入实际方法上下文后仍统一收敛至最多5片，优先合并相近主题，完整保留原始对话、附件和全部eligible。超软目标写入oversized与oversized_reasons并在目录说明，不能继续增加第6片。独立的递归解包硬安全上限仍须满足；压缩后的实际ZIP另受默认512000000字节的本地交付保护（`--max-zip-bytes`只可降低），超限保留ZIP与delivery-failure.json并停止成功交付，不加第6片、不删减证据。这是本地保守保护，不代表网页保证接收ZIP或模型上下文可容纳；依据为[官方一般文件限制](https://help.openai.com/en/articles/8555545-uploading-files-and-audio-to-chatgpt)。无法在5片内满足时保留计划与原件、明确停止本次导出，禁止截断或静默放宽硬限制。

打包前由原生freeze_snapshot核验完整PUBLISHED_CURRENT；library的freshness=current只说明正式/个人版本匹配，不能替代快速账本与原生计算绑定检查。若因当天Capture尚未进入共享快照而报NATIVE_MATH_DIFFERS_FROM_PUBLICATION，保留失败结果，通过现行study_publication原生入口同步本地只读快照，再继续原集合；发布维护ID不是学习或closeout事件，不改评分。若核验期间Capture集合变化，重新inspect并补齐计划，不绕过冻结校验或沿用旧哈希。

入口复用既有单题pack，输出每包独立ZIP及同名提示词TXT；ZIP内部也包含WEB_PROMPT.txt，并附当前PROJECT_INSTRUCTIONS.txt、具体FORMAL_RENDERING_SCHEMA.md和共享MATH_WEB_ALIGNMENT.md，以及按本包真实concept/formal绑定精选的method-context/context.json和对应原书PDF页摘录；清单绑定它们的真实哈希，不让网页从旧MCP快照恢复过期交付合同。方法上下文保留原目录/绑定hash、原PDF hash、摘录hash及1基物理页映射；不以本机路径当网页可读附件。方法/原页实际体积参与规划；按完整unit试拆后必须经过最终最多5片合并，并重新生成、实算每片的方法上下文。单题或合并片超过软目标须显式oversized；这个标记不能豁免独立硬安全上限。无匹配或来源变更明确报缺口，不编造已读原书。提示词必须来自真实清单，写明主题、题目/包身份、原学习日期、固定快照、返回身份、共享概况合并及失败保存要求。每次交付都逐包提供“ZIP＋提示词”链接，不只给一个通用项目指令让用户自行拼装。

v2方法上下文同时携带选中方法、完整steps前置依赖、conclusions的公式/条件/例外/direct_use及对应原页；refinement_context未嵌入分支只是候选，不声称已提供执行细节。每片按条件匹配后优先衔接已有能力和明确偏好，满足条件的direct_use结论可直接用，理论按需展开。

逐包确认方法上下文与原页成员确实在ZIP、hash与原batch-plan一致；对应TXT要求进入每个知识点时参考这些资料，按真实做题反馈完整更新profile_updates的操作链、个人首断点和提示依赖，source_refs带method-context实际hash。个人摘要须分清明确偏好、独立执行、提示后完成、仅曝光和证据不足；教材参考、方法匹配和听懂不作为新的个人掌握证据。

选concepts时覆盖真实对话中的条件推导、性质调用和启动断点，不只选章节总标签；这决定哪些教材方法与原页真正进入ZIP。核对关键方法是否已命中，缺失则报告具体绑定/来源缺口。短摘要必须服务下一次做题：当本人卡在结论调取时保留最少结论、不可省条件和触发信号，不能以“见方法目录”代替。用户在流程需求中举的例子不自动成为题内个人证据。

核对当前pending Capture和输出分包的精确覆盖、无重复、同unit同片、最终片数不超过5、原包成员哈希、共享快照及实际体量。用户提供实时看板时读取其数学数据与Capture IDs对齐，不能仅凭页面数量宣称完整。曾交付的子集被新全量批次覆盖时，明确让用户改用本次文件，不把新旧交叠批次同时发送；保留原文件以便恢复。

用户自己在网页A项目新开独立对话，每个对话上传一个ZIP并粘贴对应TXT。并发只读同一固定MCP快照，仍可能限流或超时；不代开网页任务或调用模型。失败也要保全已有成稿、执行报告和恢复检查点。

逐包提示词同时覆盖网页内部原生并发：能力已启用时按独立题目/知识点分工，沿用客户端编排，不固定模型、人数或思考档位；主任务合并本包共享概念、核对引用与覆盖、统一生成根文件。不能并发覆盖同一profile，不能读取兄弟分包；原生能力不可用时串行完成并记录，不借后台模型或另开用户任务替代。

保留本机原 `batch-plan.json`、分片、`input_packages` 与快照身份。收到回包后，本机 [inspect-contributions](../../kaoyan-math-enhancement-intake/references/profile-consolidation.md) 以这些身份和实际 stage 回执核对贡献与缺片。外发提示词或包内概况本身不证明已经接受。

返回包交kaoyan-math-enhancement-intake，正式写入串行，共享知识点贡献汇合后再接受一份完整概况，不以后包覆盖前包。导出不产生学习事件或正式写入；不运行速度测试、试讲或模型评测。

## 派生资料不改变输入证据

新包沿原模板携带当前 API 使用与证据边界说明。按需提取稿、疑义页提示和语义候选只作带来源的辅助，不能替换完整 Capture、原图、真实对话或固定快照，也不改变包身份、日期、答案保护或本地串行审核。打包入口保持确定性，不为打包等待模型；若原件确需另行预处理，沿现有资料入口处理并保留原件，不能把上传附件的沙盒路径传成 MCP 已发布路径。旧 ZIP、已冻结队列和成功正式事务不为同步说明重封或重放。

每次新交付核对随包 `MATH_WEB_ALIGNMENT.md` 的“现有 API 辅助入口与证据边界”与实际 `library(subject="math")` 的 `semantic_discovery`、`material_preprocessing` 能力声明；沿用本批固定 `source_commit`。网页按该说明使用既有 `query` 的 `semantic_candidates`、`material_prepare` 域，无需用户再次提醒或额外安装工具；专用 `semantic_search` 尚未显示不代表入口未接入。精确读取优先，只有字面/别名定位不足才发现语义候选；资料预处理仅按已授权材料需求调用，疑义页才按需复核。普通 `fetch/query` 不自动调用 API，不能为每片强制增加付费调用。工具缺失或失败如实记录，回包仍由本地原 `prepare` 自动附加证据预筛后审核，不让网页把派生结果写成已审核结论。
