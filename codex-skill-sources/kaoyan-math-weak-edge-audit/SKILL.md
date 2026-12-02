---
name: kaoyan-math-weak-edge-audit
description: "Bounded read-only semantic review of the existing `生成/弱边审计清单.md` backlog or an explicit set of formal-ID edge pairs. Use for 弱边审计, 继续弱边审计, 清理弱边清单, or a named pair such as 审计 GS-297980 与 GS-694685 的边. Under current SHADOW policy, produce keep, delete, or needs-user proposals from independent fine-grained evidence but do not edit formal `related`. When the user says 我一个个看 or asks for a 待裁决目录, output a numbered directory and stop until the user chooses one item. Do not use for today's card-quality/relationship closeout, generic 复核错题关联, new intake, or full-library taxonomy work; today's bounded closeout belongs to kaoyan-math-nightly-qa."
---

<!-- codex-local-html:begin -->
本机 Codex 展示本科 HTML 时，沿原生入口提交本轮获准内容。新建、切换和同页讲解更新都用 `present`，选中目标标签并核对本轮修订及指定区块。单独展示已登记实体用 `codex_browser.present_html(subject="math", entity_key=原生标识)`。普通 HTML 成品传 `source`。省略 `mode` 时沿用本聊天对该页的显示选择。明确选择侧栏时用 `mode="sidebar"` 在当前聊天窗口打开或切回目标页，指定更新文字可传 `expected_text`。尚待宿主呈现时按 `panel_url` 补投，验回屏幕上的本轮内容。本人明确只要链接时才用 `mode="link"`，聊天使用 `chat_url`。 本轮指定的原生交付格式、应用或显示位置优先。
<!-- codex-local-html:end -->

# Kaoyan Math Weak Edge Audit

项目相对路径与迁移后的定位、索引恢复见[当前机器路径](../kaoyan-math-question-worker/references/local-paths.md)。已核验数学工作区时直接使用其根目录和下列相对命令；路径未知或报错时才读取该说明。

## Outcome

Review a bounded weak-edge backlog or explicit edge set and classify every in-scope logical edge as `保留提案`, `删除提案`, or `需用户裁决`, using both formal cards and independent mathematical evidence. Current SHADOW mode is proposal-only.

## Trigger And Mode

Valid scope is one of:

- `错题知识网络/生成/弱边审计清单.md`, default maximum 40 entries;
- explicit formal-ID pairs supplied by the user;
- one numbered item previously selected from a decision directory.

The generic request “审核今天的错题，让关系更紧密” belongs to `kaoyan-math-nightly-qa`. Route it there and stop.

All current runs are read-only because `formal_write_in_shadow` is false. “我一个个看”, “列目录让我裁决”, or equivalent means decision-directory mode: enumerate all pending pairs with short evidence summaries and stable numbers, then stop. Later review only the one number the user selects.

## Decision Evidence

Read both formal cards for every edge. Ignore existing `related` while deciding whether the relationship is mathematically supported.

Use the current `AI维护规则.md` and `schema/relationship_signal_policy.json`:

- Keep or promote only with the same concrete trigger plus another structure signal, the same concrete first action, the same specific trap, a specific question template plus method, or a verified progressive topic chain.
- Delete or reject when support is only a chapter, broad knowledge, generic method, generic error cause, generic action-gap type, text similarity, or generated score.
- Escalate when source identity, fine-grained mechanism, or topic-chain role is genuinely ambiguous.

Existing `related`, the generated checklist, and similarity scores are candidate signals and cannot self-prove the edge.

## Canonical Storage Boundary

The logical edge is undirected but current formal storage allows one canonical declaration. The repository does not define an owner algorithm. Do not enforce reciprocal entries, choose an owner, move a declaration, or normalize duplicates inside this skill.

Every proposal names the current declaration state and the independent rationale. A future formal edit requires both a mode/policy change and a shared canonical-owner rule outside this skill.

## Execution Boundary

Parse and deduplicate the selected edge set, group pairs sharing a card, then read the necessary cards. This skill stays one Agent because semantic decisions are tightly coupled.

Do not modify formal cards, `related`, rationale, generated files, Wiki, or review state, and do not run a write rebuild. The generated checklist remains a candidate source, not an editable output.

## Stop Conditions

- In decision-directory mode, stop immediately after the complete numbered directory.
- Stop at the requested/default limit and report remaining backlog.
- A missing card is a structural blocker, not automatically a mathematical `需用户裁决`.
- A stale or missing checklist requires a normal rebuild or explicit-pair scope; do not invent entries.
- A request to apply proposals is blocked by current SHADOW policy; report the required policy change rather than writing.

## Completion

For each pair report IDs, proposal, independent evidence, and current declaration location if any. Summarize keep, delete, user-decision, structural-blocker, and remaining counts; confirm `formal writes: 0` and `rebuild: not run`. In decision-directory mode, give the numbered directory and wait for the user's selection.

## Current Read And Teaching Boundary

Keep the audit directory and pair decisions in chat. If the learner subsequently requests a problem explanation, use the [math sidebar workflow](../kaoyan-math-question-worker/references/sidebar-delivery.md) to open that question’s authorized HTML next to the answer.

Read the exact named formal cards and current relationship policy through the canonical local route. Use real current evidence; no mandatory cold-MCP request or source bundle may self-prove a relationship. Keep proposal-only SHADOW, canonical-owner uncertainty and the user's decision-directory stop intact.

用户随后需要讲题时，在当前学习模型沿 question-worker 的保护视图和同题页继续。关系提案保留原 SHADOW 权限。
