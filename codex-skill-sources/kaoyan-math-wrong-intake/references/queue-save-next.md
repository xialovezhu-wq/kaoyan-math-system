# Codex 晨练的快速入库与续题

适用于本机「当前学习队列」的整题。已知 queue/item 时，直接从本题的公开题图、真实会话和已展示学习页取证。单纯登记定位、打开页面和拖动控件都不计正式入库或评分。

## 讲题时保留定位

首次答后讲题可在现有教学工具调用中运行一次 `queue-bind --queue-id … --item-id …`。仅当明确要求原生封存页面附件时，使用原合规附件和 `--page …`。普通展示沿稳定网址，保存时默认只绑定原消息与题图。同一文件经刷新后保留各次已展示的内容。CLI 使用当前 Codex 会话身份，运行环境缺少身份时传已知的 `--session-id`。旧题没有绑定时，`save-next` 可从本会话内唯一的队列原题图链接定位，接收该题范围内已公开的聊天学习页。原题重复展示、题面纯文字或范围有歧义时，从原生 prepare 确认精确起点，加 `--start-line`。会话夹有另一项工作时先核本题的真实消息边界。

如果题面展示后插入了系统维护，直到恢复学习才有第一次作答，在**真实首答当轮**用 `queue-bind --start-line current-user` 绑定该首答。原队列题图照实入包，首答前的维护对话留在原聊天。如果此前已经有本题学习互动，沿用原起点并核对完整范围。

## 收到“保存并下一题”

`--page-key` 与可选的 `--review-outline -` 指向**刚结束的题**。回执中的 `saved_page` 是其三板块回顾；`next_question` 才是待呈现的下一题。已登记只需补回顾时沿[题页续办](saved-page.md)。

讲题时已核明手写作答图或解析图的原消息行和块号，可在当次 `queue-bind` 加 `--image-role 行号:块号:user_work_image` 或 `explanation_image`。保存时自动沿用这些角色。

使用本次**结束的整题 ID**。已有卷面行、原图角色或非标准附件时，沿用 `--solution-line`、`--image-role`、`--artifacts-json` 等原生参数。正常续题复用已核的公开题面。本次原生回执中的 `next_question` 提供题图、精确题源与哈希。用[整题页 queue 入口](../../kaoyan-math-question-worker/references/sidebar-delivery.md)建立下一题 protected 轮次，并在明确切题时呈现。聊天交付完整原题和已核译文。末题的 `next_question=null`。原生保存成功后仅补缺少的展示步骤。

## 重试和计时

`captured_next_pending` 带有真实 Capture 和原包回执。修复所报缺项后，用原 queue/item 和会话身份重试。同一笔已登记只验回并续办导航，队列已经前进时不再多走一题。投影状态单独看 `pending_projection`。普通快存保持正式写入数和评分写入数为零。

`local_total_ms` 是本地入口耗时，含快存、验回、准备下一题和推进队列。下题首次 `queue-bind` 能识别上一笔已经结束且确实交付下题的 Codex 回合时，会附带原生 `previous_save_turn_ms`。用后者核对真实的 15 秒目标；隔离回放、仅产生 HTML 或 CLI 返回均不代替这项计时。
