# 数学外屏整题学习页

每道题先按[主 Skill](../SKILL.md#最高优先级--为做题服务)在聊天给出本轮讲解，再走本入口自动展示已讲部分。整题讲解默认用 `classic`，横屏左侧依次为题面、专题图像，右侧依次为二级结论与基础公式、解题思路。解题步骤与本题具体操作并排。图与公式按当前授权排印。未绑定具体题的概念短问默认在聊天完成。

已快存的题页由[快存收尾](../../kaoyan-math-wrong-intake/references/saved-page.md)在同一网址排成题面、二级结论与基础公式、解题思路。已有相关图随题面保留。新作答轮次由 begin 恢复当轮获准的讲题布局。

主屏保留聊天和原生公式。讲解后由全局浏览器入口在 学习外屏 窗口复用该题根网址的阅读标签。首次展示、切题及同题补充讲解均用 `present`，更新后选中该题标签并定位本轮区块。小问、方法树、公式和图解继续使用稳定的页内 section。需要前台打开而 update_only 返回 tab_gone 时，沿同一 entity_key 改用 present。

## 正常讲题入口

继续使用原 `math_teaching_context.py resolve`、当前消息和队列限定实际可讲范围。使用已安装本 Skill 的 `scripts/math_page.py ACTION`，从 stdin 传 JSON，也可用 `--input FILE`。本地可信讲题者判读语义；页面服务只读，学生浏览器没有 begin、authorize、upsert 或正式写入接口。

1. 精确题源（如 `formal:GS-297980`、`source:MATH1-2000-S12` 或含书名、版次和题号的定位）作为 `kind=question, locator`。临时题用所属来源与稳定定位。先用 lookup 查；已有同轮用 status，继续使用它的 `entity_key`。同号异源必须各自定位。后来取得正式 ID 时用 alias 指向既有实体。
2. begin 输入 `kind, locator, title, problem, source_ref, source_version, attempt_id, session_id, start_line, operation_id, expected_revision`。首次 revision 为 0。题面 `problem.lines` 支持纯文字和 `{"latex":"…"}`，原图用 `problem.image={path,sha256,alt}`。source_version 用原题面或已核题源版本。start_line 是该轮开始的原生消息行，沿已有 attempt；Codex 新轮可以用原生 `attempt_for(session_id,start_line)`。Codex 运行根已登记会话时直接定位；具备精确原生 JSONL 的宿主可沿原 session_id 传 rollout_path。Claude Code 用 provider=claude-code、rollout_path、start_message_id，后续 evidence 同时核 message_id 和实际行号。题名、当前小问与题面只含可公开部分。明确开始时加 `--present-mode present`。保存后续题的 queue 动作接收同样的会话、轮次、预期版本字段和原生回执的 `next_question`。
3. 已有轮次的改动携带上次回执的 `expected_scope=scope`、`expected_revision=revision`、`entity_key` 和本动作稳定的 `operation_id`。新一轮或题源换版时先用已有 scope/revision 执行 begin，换 attempt，重新放本轮公开题面。旧 epoch 到此作废。冲突先读取当前范围；迟到的旧答或旧图不能换新 epoch 重放。
4. 取得真实作答或直接授权后，可信主体执行 authorize。传原生 `evidence={session_id,line,quote}`、本轮 `view=after_attempt|direct` 及已经判明可讲的 `sections`。每项给 `section_id, focus, kind, area, content_role`。后端核对原生用户消息、会话、起点和引文，为准确区块签发新的 epoch。受保护的浏览器请求、旧页面和单独的 `view` 字符串不能授权。使用本次新回执提交补丁。权限收窄时传 replace_scope=true 和完整的剩余准许集合，撤回的区块先从投影移除。
5. upsert 写 `section_id, focus, content_role, title, content`，按需加 `source_ref` 和 `current_part`。正文来源按本轮原题、教材或证据填。本人首答、订正须另带绑定的用户消息 evidence 与 `content.quote`；后端核对原文。对同一 section 的实质更正另传 `correction_reason`，保留前版和原因。独立补充用新的稳定 section。本轮决定判断的步骤标 priority=primary；条件、依据、易错点或计算细节标 priority=support，可给 support_label。句内只把最短的决定性关系加粗。逐轮把已讲的有用内容写回对应位置。相同操作重试返回原结果。面向本人讲解的 `upsert` 默认选中题页并定位本次 `section_id`。以当前修订 `rendered=pass`、`placed=pass` 和目标区块的读回为准。明确只在后台更新时用 `--present-mode update_only`，纯备稿可用 `--save-only`。
6. chat_url 只链接整题，canonical_url 为同题页面根网址。点某一步的短语只用详情回执中与该步对应的 detail_links。只有本轮明确要求查看当前一步时加 `--present-mode present --focus-anchor SECTION`。重复开题使用 present 动作、原范围、当前版本及新的前台操作 ID。显示器断开或服务不可用时给同范围文字、已保存链接和具体回执。兼容旧侧栏仅在用户本轮明确点名时用 `math_sidebar.py --legacy-sidebar PAGE`。

## 四个板块的写入位置

| 板块 | 原生写入 | 本题内容 |
|---|---|---|
| 题面 | begin 的 problem | 原题、原图和题设条件。本人首答或订正另按真实引文提交。 |
| 专题图像 | kind=visual，area=question | 按题面和本轮范围使用适合的区域、截线、分支或可旋转 3D 图。 |
| 二级结论与基础公式 | kind=formula，area=notes | title 写短用途，content.lines 首行保留题面原话（含中文及行内公式），随后用 latex 对象给结论、补条件和本题代入。真题例句附卷别题号，按[真题表述对照](exam-wording.md)核字。 |
| 解题思路 | kind=text，area=steps，content_role=assistant_explanation | 一步用一个 section。title 写左栏思路，content.lines 写右栏具体操作。按解法顺序 upsert，页内自动编号。真实分支也可用 kind=method。 |

保护轮次由 begin 发布题面。解锁到哪一步，就提交哪一步的公式、图或操作。缺少公开内容的板块等后续讲到时再补，折叠内容、方法总览、图的数据和详情链接也按同一范围过滤。同题追问补充原步骤时沿用原 section_id，保留旧版和更正理由；新步骤才另增一行。窄屏时每步的思路和操作仍相邻。

立体题优先复用与本题对象、面片范围及授权视图相符的场景。需为本题绘图时，取题面方程生成含真实三维坐标的 HTML 图。默认和复位时从正 \(x\) 侧看向图形，正 \(y\) 轴画向页面右侧，正 \(z\) 轴竖直向上。沿实际坐标定镜头方向，轴标始终对应题目的原坐标。单独切到二维投影面时，按该面的实际两坐标标轴。图面响应鼠标或单指拖动，水平和垂直位移分别控制环绕和俯仰，松手保留视角。可用 Pointer Events、指针捕获和仅限绘图区的 touch-action: none 实现。复用场景时也核对图面横拖、竖拖均能转动，题目参数和观察视角独立。原解析有图时核对实际参与积分的边界，剖开、投影等辅助对象另标明用途。

自制图沿已有 `verified_local_figure` 入口发布。对最终 UTF-8 HTML 字节求 SHA-256，将同一份图存入本题 `Store.directory(entity_key)` 下的 `assets/<sha256>.html`。authorize 的 visual 区块带 `asset_sha256`，upsert 送 `content.scene={"kind":"verified_local_figure","sha256":"…"}`。原生入口验回字节并隔离嵌入图件，同题公式与步骤单独提交到各自板块。

## 公式排版

题面、步骤、方法节点和复盘使用排印公式。文字中的短式写在反斜线圆括号中；较长的式子单独放入 latex 对象，用 `\frac{分子}{分母}`、`\sqrt{完整被开方项}` 和 `\int_{下限}^{上限}…\,\mathrm{d}x`。多行推导用 aligned 和 &=。先核积分限、符号角色及必要条件，再渲染 MathML。独立图里的长推导也经过同一排版器。原始引文保留原样。

## 区块和目录

area 选 question、steps、notes。content_role 选 original（仅 begin 的原题）、user_first_answer、user_revision、assistant_explanation、status。

| kind | content | 用途 |
|---|---|---|
| text | lines 为短句或 latex 对象数组；用户角色用 quote | 本题具体操作、补充和状态 |
| formula | lines 为条件、短句或 latex 对象数组 | 二级结论与基础公式 |
| method | method 是本题的递归方法节点 | 复用[方法树数据合同](teaching-turn.md#解题思路的数据入口)和本机 MathML |
| visual | scene 使用[现有场景](visual-recipes.md)或已核 region / compare | 使用本题、focus 和获准 view 编译；派生几何在 authorize 的对应区块显式传 allow_geometry=true |
| review | date、单卡 card | 整题复盘已解锁时使用[阅读卡模板](../../kaoyan-math-visual-review/references/html-review-template.md) |
| links | items 的每项为 entity_key、label | 日期目录与独立主题链接到已存在的题页 |

日期目录使用 `kind=day, locator=YYYY-MM-DD`。建立后用 directory 动作传 `section_id=plan|review, entities=[已有题页键…], source_ref` 及原 scope/revision/operation_id。只引用各题的当前公开题名和根网址。当日计划和复盘各占自己的 section；计划可引用尚未作答的安全题面。无当前题的独立概念使用 `kind=topic` 与稳定学科主题定位，按实际会话授权。目录的普通链接只写已公开的题名，不复制答案。页面操作只产生本机派生展示状态，不扩大 Capture 附件范围。

## 公共外屏合同

发现位置为环境变量 STUDY_DISPLAY_HOME 或用户 Library/Application Support/KaoyanStudyDisplay。只读 ready.json 和 contract.json，核对 protocol 与规范 JSON 的 SHA-256。以 ready.invocation.argv 数组、stdin JSON 调用；请求和回执见[公共契约源码](../../../tools/study_display/contract.json)（安装副本使用 ready.contract_path）。公共 opener 只读本科 endpoint、health、revision，串行调度窗口。四层 checks 各自解释：saved 为派生版本，served 为同版服务且题页可读，rendered 为浏览器可见页返回相同身份、hash 和 revision，placed 为已定位到绑定显示器。

数学服务重启从已绑定端口和本机按题状态恢复。页面后退、重新出现、重连均先读取当前投影。禁止从旧 HTML 文件复原已经撤销的答案。
