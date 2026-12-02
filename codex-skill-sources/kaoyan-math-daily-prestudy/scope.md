# 每日备课输入与交付

JSON 顶层为 `chapters` 数组。每章含稳定 `id`、`title`、已核规范名组成的 `points`、用于检索历史原话的 `terms`。按需给 `aliases`（同义名到本章规范点）、`guidance`（每项有 `point`、`text`）、`questions`（参考题的 `id`、`kind`、`locator` 和题源依据）、`materials`（教材或历年真题的条件、操作和出处）。用原生索引的 `lookup` 校准细点；父主题只作导航。话题在当前索引里没有正式锚点时，把它的准确文字和来源放进 `materials`，使用可确认的前置点或保留本题的缺口。

当天有确切题号时，章内 `schedule` 按指定题序排列。每题给 `id`、中性唯一 `label`、`kind`、原件页码或时间说明 `locator`、`sources`（原件的 `path`、`sha256`）以及 `parts`。每个小问沿现有 [scope-file](../kaoyan-math-question-worker/references/prestudy.md) 的 `part`、`public_statement`、`concepts`、`operation`、`conditions`、`basis`。无印刷小问时 `part` 取空字符串。只把本小问和共用题设放进 public_statement。保留全部约束和原题符号。

每个小问的 `prepared_lesson` 里，`prompt` 是作答后可用的一条低层提示。`conclusion` 给完整条件下的本题结论、公式和关键连接，`personal_evidence` 给与本步直接相关的旧题、本人原话或证据缺口，`teaching_style` 说明此步沿用的讲法。后三项只在 direct 授权下交付。将核读个人材料时的原生 version 写进章的 `reviewed_native_version` 或该小问的 `prepared_lesson.source_version`。原生 index.sqlite3 的 meta 表中 key 为 version 的 JSON 值即该版号。后续换版需依据新资料修订旧教案。

课表可加 `courses`。每课填 `number`、`title`、`duration`、`source`、`public_note`，备课用 `notes`、`points` 另记已核时点和教学依据。随堂题也进 schedule，用 `kind=course_example` 与题本区分。用 `daily course --number 课号` 调课，`daily item --question 题号 --part I` 调小问。返回体的 study.session 与 study.item 供原生授权、ack 和 Capture 续用。新章、题本改版或题号调整时，提交完整的受影响章节并验回原题表。
