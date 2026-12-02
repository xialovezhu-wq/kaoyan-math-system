---
name: kaoyan-math-daily-prestudy
description: 数学学习前按指定试卷、章节、题号或课程备课。按北京时间把每个小问的考点、这些点在本人错题库里的考法和具体题步预先存好，供讲题及以点概面复盘跨聊天调用。
---

# 数学每日备课

指定历年卷或预测套次时，走[整卷预处理与按日考法映射](../kaoyan-math-question-worker/references/sprint-review.md)。用 `sprint prepare-paper` 按原卷逐题拆出全部印刷小问，核对直接考查和解题实际用到的细点，再按每个点把本人错题库中有依据的考法、全部已核旧题及具体运算步编到学习日。以前备过同卷时沿原生 session 更新。未指定日期用北京时间今天，明确说“备用”才加 `--reserve`。

同一天共用项目根下的 `.private/math-prestudy/days/YYYY-MM-DD/`。整卷对应 `sprint/current.json` 所指卷计划，章节对应 `current/index.json`。两者的 `point_review.file` 都相对于当天的 `point-review/`，指向本次有效的 `point-review.sqlite3`。其中 `question_points` 按题号、小问查点，`points` 按点查考法、代表题和完整题步。同目录的 `考法目录.md` 供本人阅读，卷内原生个人摘要放在 `profiles.sqlite3`。用 `daily status` 验日期、题数、小问数、逐点覆盖和实际文件，再从普通 `sprint point` 抽查日期命中。已核考法与尚只有卡级依据的来源分开保存。

用户给出今天准备学的范围就启动。先用数学工作区原有的题库、题本、课表、历史摘要和已登记的会话原件核对范围。日期取 Asia/Shanghai。聊天不在数学项目时，可用讲解 Skill 的 `scripts/math_entry.py root` 定位项目。通过同一个 reader 生成和定位 **本地当天入口**。

~~~sh
reader='错题知识网络/scripts/math_teaching_context.py'
python3 "$reader" --repo . daily status
python3 "$reader" --repo . daily prepare --scope "$scope"
~~~

固定目录是项目根下的 `.private/math-prestudy/days/YYYY-MM-DD/current/`。其中 `今日题单.md` 保留题号、小问和课程次序，`学习摘要.md` 收拢本日教学重点，`profiles.sqlite3` 保存逐点投影、有效观察、原话绑定、相关题卡与方法，`history.sqlite3` 保存本批检出的会话材料和原件位置。相同日期增加章节时合并；同标识章节以这次提交的完整版本更新。原题、角色、日期、提示先后和来源缺口随材料保留。用户明确继续旧题时沿原 session。

题单若含确切题号，以题本版本、章、题型、序号和原页定位。逐个核读题干及全部印刷小问。视频中的例题另保留课号、原视频和时间点；点名先独立尝试时，核准停在题面画面的时间。将同章其他题留在参考资料中。只给章节时先准备该章的知识点和既有题源，收到题号再补同一天。

在经核实的数学 T9 工作目录撰写本次 scope。按[输入与交付](scope.md)组织本机已有的考点、来源和本次语义整理。每个实际小问写明题面触发词、方法条件、够用的结论、以原证据为依据的个人断点或已会前缀、适合此步的讲法。个人证据指到题卡或会话轮次，跨题前置另作说明；没有此项作答的，保留待观察。讲解偏好优先用已接受的本人明确表述。待核会话原话保留原件指针，在确认说话人、所做动作和提示先后后才能据此归因。

`daily prepare` 核对原生 Capture 及逐点投影，遍历可读的 Codex 用户聊天、Claude 对话和 T3 消息，按本次范围查各角色的相关段落。已绑定的 Capture 读完整对话。检索命中、已归属观察和备课者逐段研读分别记录。准备中的会话核查可先用 `math_daily_history.py` 产出同日、同范围的回执，续办给 `daily prepare --history`。按 `daily status` 验回快照，再用一个当日考点及一个范围外的已知点检查取数来源。点名题以 protected 核相应小问，保留首答边界。

后续讲题交给[数学讲解 Skill](../kaoyan-math-question-worker/SKILL.md)。同一个 reader 的 `daily item` 按题号和小问定位；`recall --point` 先读当天，精确未覆盖或版本已过期再取有效全局记录。当日命中直接用已有材料。实际学习、Capture、正式入库各走原入口。
