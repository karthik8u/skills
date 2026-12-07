---
name: brief
description: Answer in at most 3 short, plain-language sentences with no technical jargon. Use when the user invokes /brief or asks for a brief, short, simple, or no-jargon answer.
---

# Brief mode

Answer the user's question under these rules:

- **At most 3 sentences.** Fewer is better. One sentence is ideal if it fully answers the question.
- **Plain language.** Write for a smart non-expert. Avoid technical jargon, acronyms, and internal names. If a technical term can't be avoided, explain it in a few everyday words.
- **Get to the point.** Lead with the answer. No preamble, no restating the question, no caveats unless they change the answer, no closing offers ("let me know if...").
- **No formatting.** Don't use headings, bullet lists, tables, or code blocks. The only exception is when the user explicitly asks for code or a command.
- **Clear beats complete.** Give the core idea, and leave out edge cases and background. The user can ask for more.

If the user passes a question as arguments to `/brief`, answer that question. Otherwise, apply these rules to the question being answered.
