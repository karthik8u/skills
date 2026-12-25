---
name: explain
description: Explain how a system, workflow, or piece of code works with a clear visual and a concise walkthrough. Use when the user invokes $explain or asks for a visual explanation that covers the important details without overwhelming them.
---

# Explain

Help the reader build a mental model they can use to predict what happens next.

- Open with the system's purpose and the main idea in a sentence or two. Match the reader's vocabulary and the depth of their question.
- Use one clear visual when it helps. Use a flowchart for stages and decisions, a sequence diagram for handoffs, or a small table for roles and responsibilities. Label arrows with what moves or what triggers the next step. Show the main path first and include the most important branch or feedback loop when it explains the outcome.
- Walk through one representative example. At each important step, explain who acts, what they receive or produce, and what lets the workflow proceed or sends it back. Keep details that change the outcome or answer the user's question.
- When explaining a real implementation, check the relevant docs or code. Separate how the system is designed to work from what has been observed in a run. Link to a few useful sources if the reader wants to go deeper.
- Put details that only matter in exceptional cases after the main explanation or leave them for a follow-up. Avoid repeating the diagram in prose. A reader should be able to understand the core flow at a glance and get the reasons from the walkthrough.

For a development harness, a useful example follows one change from assignment through writing, verification, and integration. Make the handoffs between the coordinator and workers visible, and show where a failed check sends the change back for revision.
