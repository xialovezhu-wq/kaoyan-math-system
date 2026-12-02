# 指定范围备课与收口

在本机数学项目根使用现行讲题 reader。[每日备课](../../kaoyan-math-daily-prestudy/SKILL.md)按北京时间将当天范围和题号映射到原生 session 与 item。跨聊天先查 `daily status` 和 `daily item`。用户说“今天做这套卷”“今天学某板块”时先准备所指范围。“继续昨天那套”沿已有 session。普通单题沿单题入口，B 独立复盘沿 preserve 和 review-audit。用当前聊天的模型完成题面判读与语义整理。

```sh
reader='错题知识网络/scripts/math_teaching_context.py'
python3 "$reader" --repo . study start '我今天学二重积分这个板块'
python3 "$reader" --repo . study prepare --topic '二重积分'
python3 "$reader" --repo . study prepare --mock 1
python3 "$reader" --repo . study prepare --year 2021 --group 数学一
python3 "$reader" --repo . study prepare --scope-file "$scope_file"
python3 "$reader" --repo . study prepare --queue "$queue_id"
python3 "$reader" --repo . study resume --session "$sid"
```

每次只选本次指定的一条。已验题单走 queue，保留题序；只点板块时保留概念范围。多份材料身份不同，按实际原件区分。附件或已读小问用 scope-file，格式如下。相对来源路径以该文件的父目录为基准，sha256 可直接传已核原件哈希。临时映射在数学已核 T9 工作区生成。固定考纲按实际官方版本附 `--syllabus PATH --exam-year YEAR`，缺官方原件时保留待核。

```json
{"subject":"math","kind":"paper","title":"本次卷名","items":[{"question":"原件内稳定题号","part":"1","concepts":["已核细点"],"operation":"这一问的具体动作","conditions":["题设给出的条件"],"basis":"题面所在页和对应原句","sources":[{"path":"原题.pdf"}]}]}
```

先核完整题单和实际小问。对仅有整题图像、父主题或不确定标注的项，回学生题面核实。用 `study map --session "$sid" --mapping "$mapping"` 回填同形单项；按实际小问拆整题可传 `{"question":"原题号","parts":[{"part":"1","concepts":[…],"operation":"…"},…]}`。概念任务拿到具体题时沿同一命令增加真实题号与来源。日期和编号相同的不同资料须区分原件。准备回报给范围、题／小问数、可用和保留项、继续入口。清单覆盖、候选检索、核过的原话、完成语义核对分别读回。原卷换版时核实相同题／小问集合，以 study rebind 加原 session 和新的同范围输入重绑；先前已保存的原件保持原版本。索引命中只能支持定位。考纲、考频和教材各保留来源角色。

```sh
python3 "$reader" --repo . resolve --for-teaching --audit-context --study-session "$sid" --study-item "$item" --view protected
python3 "$reader" --repo . study ack --session "$sid" --item "$item" --delivery "$delivery"
```

从 status／prepare 回执取稳定 item。**当前聊天实际收到正文后**用其 delivery 回执 ack。预取不表示已读。收到真实首答或明确讲解请求后，按实际授权对该题该小问执行 `study authorize --session "$sid" --item "$item" --view after_attempt` 或 direct，再用同一 resolve 读相应视图。读回的备课内容用于检查思路和选提示，讲到哪一步仍按[主 Skill 置顶规则](../SKILL.md#最高优先级--为做题服务)决定。单轮默认 4500 UTF-8 字节，整条条件一起选择。指定的点或操作有遗漏，在该 resolve 中传 `--concept`、`--operation`，精确字段用 `--require-field records.short_summary`，或用 map 明确原件、条件和小问。重新映射会重新核视图。首答前只送获准题面，私有题点映射留本机。兄弟小问分开授权。

当前点的原话候选用 `study evidence --session "$sid" --item "$item" --offset 0`，按 next_offset 继续。先核来源、角色、日期与当时作用。在明确获准的 direct 原件范围，传 `--capture "$cid" --sequence 2 --role user --span 0 18` 读已定位的一段，必要时以原角色、完整句及精确范围补查相邻轮次。实核后用同一调用加 `--note '适用于这个小问的教学建议'` 保留语义整理。助手提示、引用题面和本人作答分别对待。待核候选、以前所犯的错及本次已用材料都不单独产生个人事实。

快存时在原 `capture_current_math.py` 或 queue-bind／save-next 上附 `--study-session "$sid" --study-item "$item"`。一次原包确实覆盖同题多个小问时，为实际学过的其他小问各附一次 `--study-additional-item`。已封存的本次增量用原 resolve 加 `--pending-capture-id` 和明确的原角色消息序号读取；混合小问只取获准的 `--pending-span`。原始包封存真实会话、附件、稳定 attempt 和已用准备版本。若原 Capture 已成而关联缺失，用 `study link-capture --capture "$cid"`。本次 pending 只给当前题原件引用，正式授权仍按原入口。只有原话支持的首答、修正、独立步骤和明确偏好可进入原生观察与 profile；历史归因更正沿 maintenance，漏检和映射更正沿 map／refresh。

正式入库按精确 Capture 和原日期走 nightly-qa。已存在点用原 prepare。新点由原正式卡的规范知识点与原生索引分配真实 key，沿原质量 proof、prepare/accept 校验实际前驱，合并全部相关事件后接受。归档、locator、接受后全量刷新及正常 reader 的三视图读回完成，原 reconcile 自动关联已使用的版本。仅补准备归档可用 `study finalize --workspace "$batch"`。缺归档或原生后置时按原回执续缺层。仍有未学项沿同一 session 继续。全部收口自动归档退役；明确结束或取消整包分别用 `study end`、`study cancel` 加 session。两者都保留此前有效的学习记录。

数学私有任务位于本项目 `.private/math-prestudy/sessions/<session>`。每次变更以原子指针指向可校验的不可变版本，实际归档走现有数学 T9 注册器。当前题打开、授权、派生读取均不计学习。停止优先读取用 `study config --set off`，恢复用 `study config --set on`。单进程也可用 `MATH_PRESTUDY=0`。普通 resolve 继续使用原生 reader，原件与版本链继续保存。
