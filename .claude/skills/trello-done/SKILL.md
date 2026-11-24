---
name: trello-done
description: Summarize recent git commits of this repo into themed Trello cards on the 植標動標館 board's 已完成 list, labelled 生物誌, placed at the top. Dry run first, then create on confirmation. Use when the user types /trello-done or asks to log recent work to Trello.
argument-hint: "[since, e.g. 2026-11-01 or '3 weeks ago'; default = after the last logged card]"
---

# /trello-done — log recent commits to Trello 已完成

Turn this repo's recent commits into a few themed "done" cards on Trello, so the
team board shows what BiotaEditor shipped.

## Fixed targets (do not look these up again unless a call fails)

| What | Value |
|---|---|
| Board 植標動標館 | `ari:cloud:trello::board/workspace/60f64145252c7841b0fdae2b/60f641783848211fff89eb3b` |
| List 已完成 | `ari:cloud:trello::list/workspace/60f64145252c7841b0fdae2b/60f64b9ed7d87b29ef454002` |
| Label 生物誌 (always, and only this label) | `ari:cloud:trello::label/workspace/60f64145252c7841b0fdae2b/67e4f206fd19cec76b756f78` |

If an id stops working, look it up by name: the list via `trelloReadList`
`list_by_board`, the label via `trelloReadBoard` `list_labels`. Tell the user
which one changed so this file can be updated.

Tools: `mcp__claude_ai_Trello__trelloReadCard`, `trelloWriteCard`,
`trelloWriteChecklist` (load them with ToolSearch in one `select:` call).

## 1. Pick the range

- If `$ARGUMENTS` names a date or a git revision, use it as `--since` / `<rev>..HEAD`.
- Otherwise, start where the last run stopped. Read the top of 已完成 with
  `trelloReadCard` `list_by_list` (that list id, `limit: 50`). Do **not** use
  `list_by_board`: the whole board is over 500 KB. Cards named `[BiotaEditor] …`
  are earlier logs. Their description's first line is a date range
  (`YYYY-MM-DD – YYYY-MM-DD`) and their last line is `commits: …`. Start the day
  after the latest end date, and drop any commit whose short hash already
  appears in an earlier card.
- If there are no earlier `[BiotaEditor]` cards, default to the last 3 months.

Read the commits with their bodies, skipping merge commits:

```
git log --since=<date> --no-merges --date=short --pretty='=== %h %ad %s%n%b'
```

Only committed work counts. Uncommitted changes are not logged; mention them in
one line if they exist.

## 2. Group into cards

- Group by **theme**, not one card per commit. Aim for about one card per feature
  area or week of work (the first run made 8 cards from 48 commits). Put small
  housekeeping commits (docs, CLAUDE.md, repo hygiene) together in one card.
- **Title:** `[BiotaEditor] <短中文標題>`. Write it in Chinese, as the board does;
  keep code identifiers and DwC terms in English.
- **Description**, three parts separated by blank lines:
  1. the date range, `YYYY-MM-DD – YYYY-MM-DD` (a single date if it is one day)
  2. a one- or two-sentence Chinese summary of what changed and why it matters
     to checklist authors
  3. `commits: <hash>, <hash>, …`
- **Checklist** named `完成項目`: 2–7 items, one per user-visible outcome, in
  plain Chinese. Write each as a result ("新增 docx 匯出"), not as the commit
  subject.

## 3. Dry run, then wait

Show every card in full (title, date range, summary, checklist, commits) and
**stop**. Create nothing until the user confirms. Apply their edits first.

## 4. Create (after confirmation)

Order matters: each card goes in at `pos: "top"`, so create them **oldest first**
and the newest ends up highest. That keeps them above the
`👆本週TaiBIF meeting前已完成進度👆` marker card.

1. Create each card **one at a time, in order** (`trelloWriteCard` `create`, the
   list id, `pos: "top"`, `name`, `desc`). Parallel creates would scramble the
   order.
2. Then, all in one parallel batch: `attach_label` 生物誌 on every card, and
   `trelloWriteChecklist` `create` (`name: "完成項目"`) on every card.
3. All `add_item` calls in one parallel batch, with `pos` 1, 2, 3, … per checklist.
4. All `update_item` calls with `checked: true` in one parallel batch, because
   `add_item` cannot create an item already checked.

## 5. Report

List the new cards newest first, with their `https://trello.com/c/<shortLink>`
URLs.

**Card members cannot be set.** `trelloWriteCard` has no add-member action, so
remind the user to add themselves in Trello: hover over each card and press
**Space**. Alternatively, a Butler rule can add them automatically ("when a card
with label 生物誌 is added to 已完成, add me").
