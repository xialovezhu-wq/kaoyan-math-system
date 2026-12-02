---
name: kaoyan-math-web-bundle
description: 数学A本地待处理集合盘点与内部分片，最多5片；仅明确要求人工外发时提供兼容ZIP，整理本身不正式写入。
---

<!-- codex-local-html:begin -->
本机 Codex 展示本科 HTML 时，沿原生入口提交本轮获准内容。新建、切换和同页讲解更新都用 `present`，选中目标标签并核对本轮修订及指定区块。单独展示已登记实体用 `codex_browser.present_html(subject="math", entity_key=原生标识)`。普通 HTML 成品传 `source`。省略 `mode` 时沿用本聊天对该页的显示选择。明确选择侧栏时用 `mode="sidebar"` 在当前聊天窗口打开或切回目标页，指定更新文字可传 `expected_text`。尚待宿主呈现时按 `panel_url` 补投，验回屏幕上的本轮内容。本人明确只要链接时才用 `mode="link"`，聊天使用 `chat_url`。 本轮指定的原生交付格式、应用或显示位置优先。
<!-- codex-local-html:end -->

# 数学 A 内部分片与历史外发兼容

项目相对路径与迁移后的定位、索引恢复见[当前机器路径](../kaoyan-math-question-worker/references/local-paths.md)。已核验数学工作区时直接使用其根目录和下列相对命令；路径未知或报错时才读取该说明。

沿用同批已核验的 T9 工作目录；首次定位、恢复或卷状态变化时按 [T9 中间文件规范](../kaoyan-math-enhancement-intake/references/t9-intermediates.md) 核对。本轮实际需要的 inventory、plan、日志及临时材料写入该目录；仅兼容外发才创建用户使用的 ZIP 和提示词；下方 `/absolute/` 均须是本次 T9 路径，不再写仓库的 planning、网页交付或系统临时目录。原生分包器的内层 quick-pack 也默认写入 T9 传输缓存。正式入库后由接收流程统一核验归档和清理本地旧副本。

以当前已核验的数学项目根为工作目录。默认范围是截至本次打包日期、仍未正式入库的全部Capture，跨日期收齐，保留各自原学习日期。用户说“今天打包”“今天需要入库的包”“生成快速入库包”均指现在导出全部积压，不是仅取今天发生的Capture。只有用户明确说“仅某一天”“只处理这些ID”才缩小范围。

## 读取与分类

```sh
python3 错题知识网络/scripts/math_A_topic_batches.py inspect > /absolute/inventory.json
```

不传--date。明确截止日期时传--through-date YYYY-MM-DD；仅在用户明确限定单日时才用--date，显式日期区间可同时传这两个参数。以原生账本重放所得pending和完整原包为准；已打包或发过网页不等于正式入库，仍须纳入当前待处理集合。Capture数、原包数、独立题数分别核对，不强行假设三者总相等。

读取inventory的题面/首答/解释片段，按实际知识板块分类；需要时只补读当前题材料，不为分类重新讲题或推断掌握。为每个eligible package_id写一项{package_id,topic,concepts,rationale}，concepts使用现有真实知识点标签或键。保留同unit_key的题目与同次补充在一个主题，不跨包重复；缺件或正在正式写入的项单列，不能无声漏掉。主题只作分工标签，不更新正式知识点或掌握度。

主题可以多于5个，但最终交付最多5片；多个主题可合并进同一片，保留每题原分类。同unit的题目与补充仍不可拆散。

计划默认写scope="all_pending"、cutoff_date=inventory.through_date、inventory_sha256及assignments。仅明确限定日期的任务写scope="date_range"、date和可选through_date。build会重新校验当前全部eligible集合，漏包或新到材料使原计划不完整时补齐计划再继续，不能改回仅当天绕过校验。

## 本地分工

分片报告和 ZIP 用原交付方式。后续若转入单题教学，按[数学左右分栏](../kaoyan-math-question-worker/references/sidebar-delivery.md)打开当前题的公开 HTML；分包内部材料留在原处理范围。

仅盘点使用 inspect。用户要实际分片时运行 math_A_topic_batches.py build --plan 本地计划.json --output 核验后的T9目录；默认只生成本地分组清单，返回各片证据定位，由当前会话继续处理。最多5片，每个同题单元完整归一片。要求正式增强时直接在本机读取原包、正式概况与教材依据，按 enhancement-intake / nightly-qa 在同一会话成稿、合并并调用正式写者；只要求整理或检查时不提交。

确实点名外发 ZIP 时才使用兼容分包：保留原分片合同、范围和实际 sha256，可恢复旧任务。历史外发和真实回包的条件见 [显式外发](references/explicit-web-export.md)，不将其当作默认步骤。
