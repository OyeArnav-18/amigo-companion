# AMIGO — Guided learning path

Updated 8 December 2026.

## Start

Use Learning path in the compact popup, the Goals page or the ••• menu. You can also type “open my learning path”. Create a learning goal or attach a path to an existing goal. Review up to 12 ordered topics before creating their milestones. Python and machine-learning starting points are editable templates, not personalised AI curricula.

For each step: attach an original material, study it, record the actual session, save an editable Markdown takeaway with the sources you used, then take a short check. A next-step card explains the recommendation using saved evidence. Ask “What should I study next?” for the same grounded answer. If several learning goals exist, choose by number or name.

## Progress and persistence

Plans added to Today do not count as actual work. Recording study completes an existing Today task for that step so it cannot be counted again by checking off the same task. Notes, selected source links, quiz attempts and ordered milestones persist in SQLite and the managed Knowledge folder. Closing and reopening resumes the first unfinished topic. The overall goal is completed separately after reviewing the path.

The new data tables are added by schema migration 9; existing goals, conversations and material records are retained. The older dashboard database is left untouched. During this update the default LocalAppData/Amigo database was absent before launch; the remaining older dashboard database was backed up under outputs/backups. No sample goals or study sessions were inserted into the real database.

## Assessments and AI

The instant check is an exact-source sentence-completion exercise, clearly labelled source recall. It uses no model. Its score is limited evidence, not proof of understanding. Completing a milestone after a recall check also requires your confirmation that you can explain the topic and work through an example; that self-assessment is recorded.

Optional AI notes are editable drafts and are never saved automatically. Optional deeper AI checks require an exact supporting quote, correct-answer text present in that quote, distinct choices and supported numbers. Answer indices are calculated from validated answer text. Invalid checks are rejected; AI generation can be stopped. This validation does not prove that every question is pedagogically sound. The installed small model produced unreliable questions in the live trial; the tightened check correctly refused its unsupported output. The instant recall route keeps the core workflow usable without waiting for the model.

## Verification

157 automated checks: 152 passed, 5 platform-dependent skips. New checks cover the full source–study–note–assessment–milestone loop across reopening the database; source isolation between goals; additive migration from version 8; unsaved note protection; no automatic draft saving; task idempotence; goal-choice follow-ups; cancellation and rejection of unsupported model output; instant recall and explicit user readiness.

The guided interface was rendered with an isolated temporary database. A real Ollama request was tested with temporary probability material. It generated content, and the revised validation rejected unsupported concept questions. No real user files were recycled or removed during this work.

## Limits

This is the first connected learning workflow. It does not yet infer a personalised long-term curriculum, schedule spaced repetition, or measure mastery automatically. The existing Learning page remains available for topic-wide evidence and management. Quiz generation and draft quality still depend on the local model; review drafts and assessment explanations.
