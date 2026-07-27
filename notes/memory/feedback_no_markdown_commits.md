---
name: feedback-no-markdown-commits
description: "For Container_Vulner repo, do not commit any .md files except README.md"
metadata: 
  node_type: memory
  type: feedback
  originSessionId: 57a4b71b-b58f-4764-9869-0fcd8c5c84c3
---

Do not commit or push any `.md` files to the Container_Vulner repo except `README.md`. Planning docs, results summaries, TODOs, and Q&A notes stay local and untracked.

**Why:** User explicitly stated this when reviewing a pending commit — they have observed `.md` files accumulating in the repo and want only the canonical README in git.

**How to apply:** When staging files for commit, filter out anything matching `*.md` unless it is `README.md`. If untracked `.md` files exist (e.g. `TODO.md`, `project-goal.md`, `claude-answers.md`), leave them out of `git add`. When proposing what to commit, never include `.md` files in the recommendation. Existing tracked non-README `.md` files in the repo are candidates for removal — confirm before deleting.
