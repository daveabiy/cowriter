---
name: cowriter-question-graph
description: Use when a Cowriter Explain question needs focused manuscript evidence, connected topics, scoped notation, Context matches, citation links, or a smaller request preview.
---

Start with the researcher's actual question, active project and saved passage. For a comparison select each method explicitly through Topic map or Context. Do not copy a private thesis into chat or submit a preview without approval.

Question-focused Context retrieval and the saved GraphRAG index are different evidence sources. For index coverage and expansion see [GraphRAG and Context](../cowriter-graphrag-context/SKILL.md). For an authorized paired model comparison see [Explanation](../cowriter-explanation/SKILL.md).

1. Enable **Question-focused evidence**, enter a concrete question and preview locally. Prefer distinctive terms, equation labels or bibliography keys from the manuscript. A broad chapter tutorial is a different task.
2. Inspect the reason and source span for each excerpt: a question match is a starting point, a scoped definition explains notation, an explicit reference links passages, and a shared citation identifies a common source. Neither a Context similarity score nor a shared paper establishes independent support. Do not infer the contents of an external paper from its key.
3. Check each method's conditions, contrary evidence, scope warnings and omissions. For a missing branch, select its Context passage or refine the terms and preview again. This is a bounded local traversal, not an exhaustive semantic search. Absence from the preview is not absence from the thesis.
4. Compare the focused and passage previews for the same question. The estimate is serialized UTF-8 bytes plus framing allowance, not a provider token count. Choose the smallest packet that preserves the necessary evidence. Confirm the destination and excerpts before generation.
5. To evaluate retrieval changes, use a public or synthetic fixture with a relevant passage late in a long section, a disconnected distractor and a shared citation. Inspect the actual outgoing packet and assert a smaller estimate without losing required evidence. Never use live inference to test graph traversal.