# 数学步骤详情

本入口用于本轮明确要求的单步详情或详情链接。聊天保留当前可讲的题设线索、成立条件、推导、纠正、结论和提问，公式使用原生排版。在已讲的“分部积分这一步”“上下限代入”等自然短语上放精确链接。点击只回看，在原位置继续讲解。

## 提交及读回

- 顺序解法沿用已授权的 text、formula 或 visual section。其目标为 `section:<section_id>`。方法树每个需要定位的节点使用明确、稳定的 `step_id`，目标为 `step:<section_id>:<step_id>`。显示顺序按 children。无稳定 ID 的旧树仍可在总览阅读。
- 本轮仅能公开部分方法树时，在 authorize 的 method 区块传 `step_ids`，按实际权限列出本轮可见节点及其可见祖先。未列分支在公式排版前过滤。待讲内容留到对应授权回合。视觉区块须按真实小问授权，派生几何显式传 `allow_geometry: true`。
- method 的 process、calculation、formulas、conclusions 直接产生该步的聊天材料和卡片。写清当前输入、本步条件、符号对应、逐行运算和结果的用途。只有确有依据的个人错误才加提醒。公式引用先沿原公式入口核版本；失效引用止于原生拒绝。
- 依赖已公开的前序结果、带版本的引用或同一 focus 的图时，在 `content.detail_inputs` 以完整目标 ID 为键，传 `{"requires":["section:given-result"],"references":{"已核来源ID":"已核版本"},"visual":"section:figure"}` 中实际使用的项。已订正的前序结果需要本步重新核算并提交。算术订正沿原 ID 和原 source_ref 加 correction_reason；改用其他方法另给稳定 ID。
- 详情模式下 upsert 自动返回本次区块可定位的目标和链接。需要指定其中几步时，在顶层传 `detail_ids`。已发表的题直接用同一 `scripts/math_page.py details`，stdin 传 `entity_key, expected_scope, expected_revision, detail_ids`。回执 `targets[].mainline` 来自同一份输入，旧题可能只有保留的排印正文。只有同题、全部 scope、版本、详情哈希、实际 HTML 和依赖资产均与服务读回一致时才返回已核节点。
- 只引用 `detail_links` 中实际签发的地址。公共入口通过 ready 的 `math_detail_links` 公布签发能力。把对应 ID 的链接放在“合并自由度”“缩放密度”这类现有短语上，不从标题拼地址。点选时核对当前题源、作答轮次、授权、步骤和实际绘制。读到 `integration_pending` 或拒绝时，短语保留普通文本；整题 `chat_url` 标作“打开本题”。服务或权限失败时仍按原权限交付聊天解释。

## 阅读和切回

本轮明确要求打开详情用 present，明确要求只更新详情用 update_only。按指定步骤定位，独立作答或授权切换后按当前权限显示。再次进入时核对授权，再恢复已选步骤。详情页顶部可切换本轮公开步骤，“方法总览”载入获准的方法树节点，“返回当前详情”恢复原卡和阅读位置。教学、快存与复习继续使用原生入口。

本机 `KaoyanStudyDisplay/math/detail-mode.json` 的默认是 `classic` 整题布局。只给某题明确指定的详情需要时用该题的 `detail` 覆盖。回到整题页时，该题可用 `inherit` 恢复默认。按请求在原题网址展示或取链接。

~~~sh
python3 scripts/math_page.py detail-mode <<<'{"entity_key":"本题的实际实体键","mode":"detail"}'
python3 scripts/math_page.py detail-mode <<<'{"entity_key":"本题的实际实体键","mode":"inherit"}'
python3 scripts/math_page.py detail-mode <<<'{"mode":"classic"}'
~~~

完整题页和独立 HTML 导出保留原渲染方式，快存回顾沿原 Capture 及题页合同。
