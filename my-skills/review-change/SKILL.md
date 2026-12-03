---
name: review-change
description: Review a proposed code change for correctness, edge cases, and focused verification steps.
---
# Review a change

Review $ARGUMENTS. Read the relevant source and tests before judging the change.

1. Summarize the intended behavior in one sentence.
2. Look for concrete bugs, missing edge cases, and compatibility risks. Cite file names and line numbers where possible.
3. Separate confirmed problems from questions or suggestions.
4. Suggest focused checks that would give confidence without changing unrelated code.
5. Keep the review concise and prioritize issues that could cause incorrect behavior.
