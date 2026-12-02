# 本机晚间复盘 HTML

正常展示用当日 /math/day/ 日期目录和每道题的稳定根网址。原有按日离线文件保留其历史版本。

每卡从上到下给知识点短标题与题号、原题面、二级结论、基本方法与解题过程、基本公式。条件、主式、必要边界直接展开，推导和来源按需点开。左边是有连线的基本方法树，同一行箭头指向右边的过程框，保留必要小问和分支。公式保持离线 MathML，题图按完整原件嵌入。10–15 分钟口播只在明确要求时另交讲稿，普通复盘 HTML 不预制口播。

## 使用模板

已获整题复盘授权时用题页 review section 传入单卡 `content={"date":"YYYY-MM-DD","card":{…}}`，服务复用本 Skill 的 `render_review.render`、公式卡和 MathML；场景以当前题绑定另入 visual section。部分解锁时持续使用获准的方法、公式等 section。日目录使用 links 类型引用已有题页。点名制作独立离线文件时仍可用下列导出命令。

```sh
python3 <本Skill目录>/scripts/render_review.py --repo <数学项目根> --input <当日卡片.json> --output <已核T9目录>/index.html
```

输入字段：

- 整页 `date` 为 ISO 日期，`sections` 按计划顺序包含 `key`、`title`、`cards`。
- 每卡有 `id`、`title`（知识点）、`source`、`question_image`、`conclusions`、`method`、`formulas`。题图填 `path` 和已核 `sha256`，可填 `alt`、`width`、`height`。无合格题图时用 `question_parts`，每项 `label` 和 `text`，按原题真实结构。
- `conclusions` 是已核二级结论，按来源保留条件与公式。`formulas` 的新条目引用 Day1、Day3、Day4 或 Day5 的精确 `entry_id`，用 `application` 写本步代入。渲染器读指定原组、分支条件、讲义顺序与分卷题数。单纯的通用运算可放在对应解题步骤。文字中的数学用反斜线圆括号，`latex` 字段填无定界符的公式。
- 缺少 `view` 默认只给受保护题面。复原确认已读的旧稿可显式指定 `legacy_reviewed` 或命令行 `--legacy-reviewed`，缺讲义编号的旧式列入“旧稿参考式”。已解锁卡写 `view: direct`。二级结论有已核公式卡时在对应项加精确 `entry_id`，渲染器读同版卡并保持条件和公式顺序；原项的 `condition`／`latex` 只作为有来源的降级，不给过期 ID 自动补前提。受保护卡写 `view: protected`，其分组标题只用允许公开的范围，产物只写已核题面。
- `method` 为递归节点，每个节点有简短的动作 `label` 和非空的 `process`，可带 `children`。每个 `process` 项是一个 `text` 短句或一个 `latex` 公式。给本题的已知量、代入式或得到的结论，例如「由圆方程定半径」对应 `r^2=2\Rightarrow r=\sqrt2`。共用步骤只写一次，结束节点给实际结果。新卡全部填写过程。旧存档整页均无过程时可按原来的方法树重现。
- `view: direct` 且图解能解释该步时，可为卡片填一个 `study_recipe` ID，见[三个合成场景](../../kaoyan-math-question-worker/references/visual-recipes.md)。渲染器核场景参数、来源及资产哈希后离线嵌入同一个例子，缺件或版本不符时保留原卡正文。

核对原题身份、MathML、树节点、同一步过程和目录目标，再按[外屏整题页](../../kaoyan-math-question-worker/references/sidebar-delivery.md)读回已显示版本。
