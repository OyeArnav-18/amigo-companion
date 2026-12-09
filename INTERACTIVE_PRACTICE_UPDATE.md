# AMIGO — Interactive quizzes, viva and readable evidence

Updated 9 December 2026.

## Start practice

In Knowledge → Notes, select a saved typed/generated note or a PDF and choose Quiz / viva. The PDF context strip in chat also has Quiz / viva. With a PDF selected, asking “help me generate viva questions” or “quiz me” opens interactive practice instead of a long text reply.

Learning now has three separate tabs: Practice, Evidence and Next steps. Start a quiz or viva from Practice, then choose a specific note/material or all indexed sources for that topic. The exact selected note is preserved. Unsaved Markdown drafts must be saved or discarded before switching into their practice session.

## Practice styles

- Multiple-choice quiz: instant factual questions and answer keys derived from explicit statements in your notes. Each question shows its source passage. This supports factual revision; it does not test general applied understanding.
- Source recall: complete an exact sentence from the notes. Useful for revising wording or lab instructions. The interface labels this as recall.
- Viva: answer a source-guided question aloud or type an explanation, reveal the source passage, then choose “I can explain this”, “I need practice”, or skip. Viva is self-reviewed, without an automatic score. Only written responses and self-reviews are stored; audio is not recorded by this feature.
- AI concept quiz: an experimental, slower option with three questions. Correct-answer text must match an option and an exact source quote. The app derives answer indices and uses the checked quote for feedback. Invalid output is refused instead of marked. These checks do not prove question quality or semantic correctness; review the source passage.

Choose up to 3, 5 or 8 instant questions; short sources may support fewer. AI concept checks use three questions. A sheet containing only tasks/questions cannot justify invented worked answers. Such sources default to source recall, with an explanation; viva remains available. Add your worked explanations to make factual MCQs more useful.

## Quiz interaction and marks

One question appears at a time, with large answer cards and wrapped text. Check your answer for immediate “Correct · +1 point” or “Incorrect · 0 points” feedback, the source explanation and clear colors. Checked choices are locked, so the first checked answer determines the mark. Previous/Next navigation lets you review them.

Finishing records one attempt and opens a results page with the correct count, percentage and each answer to revisit. Each question is worth one point, with no negative marks. Results can be reviewed as a list or question cards. Leaving an unfinished practice does not create an attempt. Source-fact and recall scores do not automatically change the user's chosen learning state or declare mastery.

Viva completion records a reflection containing the response and self-review for each question, with no percentage. The wake listener pauses while practice is open and resumes according to its existing setting afterward.

## Evidence that can be read

Evidence has its own tab, independent of practice buttons and recommendations. The inline list shows readable summaries; double-click an entry or choose Open full history to read full reflections, quiz answers, explanations and viva responses. The large history window has an adjustable divider between the record list and detail reader. Load older evidence retrieves additional pages of 50 records; there is no fixed 30-record cutoff in the UI. Long reflections now support the intended 4,000-character limit.

Existing evidence and grades remain intact. Older AI quiz records without source-checked answer metadata are labelled in their detailed review, rather than silently rewritten.

## Verification and limits

196 automated checks: 191 passed, 5 platform-dependent skips. The suite covers source isolation, exact selected-note routing, correct score calculation, answer locking, wrapped choices, viva persistence without grades, explicit source reminders for task-only PDFs, evidence pagination/full text, new chat-to-practice routing, cancelled generation, unsupported answer rejection and additive migration from schema 10. The screens were rendered with isolated temporary data.

Two live checks with the installed qwen3.5:2b model were refused: first for an unsuitable explanation, then for answer text missing from its claimed supporting quote. The final generation flow uses a checked exact quote for feedback instead of a second model-written explanation. AI generation remains experimental; instant MCQs, source recall and viva do not depend on that model's output. There is no automatic oral grading, microphone transcription in the viva dialog, semantic/vector retrieval or inference of mastery.

Schema 11 adds a viva-attempt table. The desktop database is backed up before migration; existing PDF notes, materials, conversations, quiz history, goals and settings are retained. Source archives exclude personal data, the local .env, model files and the virtual environment.
