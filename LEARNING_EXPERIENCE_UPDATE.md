# Learning awareness and practical study sessions

AMIGO now answers learning-overview questions from saved records instead of asking the user to repeat their workspace context. It recognises uploaded OS/DSA materials, Markdown notes, logged work, topic states, recorded quiz results, self-reviews and calendar events. Normal local chat receives a bounded metadata summary refreshed on every request. A learning-overview request takes priority over a selected PDF so that one document does not hide the wider learning history.

Uploaded materials, completed work, self-reported understanding and automatically scored attempts remain separate. A calendar date passing does not imply attendance. Prepared questions are not recorded as completed learning. No new activity, grade or mastery state is inferred from an upload or from preparing practice.

## Question and reader repair

A PDF continuation beginning “compare to union” was incorrectly recognised as an exam question. The extractor appended later explanations and code, flattening them into one enormous stem. Continuation fragments and oversized units are now rejected, section boundaries stop collection, and legitimate question code/table lines remain separate. The real DSA document now has zero falsely extracted original exam questions.

Practice uses a bounded read-only question area, a compact answer editor, a separately scrolling source passage and visible self-review/navigation controls. Long source titles are elided with full-title tooltips and do not force a wider window. Original exam practice ends with “Finish practice”.

## Faster default

**AI study session — short answers** is the recommended mode for explanatory notes. One local AI request prepares six questions by default (3–8 selectable), with short source anchors checked locally. The student answers, reveals the relevant passage, then chooses “I can explain this” or “I need practice”. There is no automatic answer grading or additional model call per question.

This is explicitly a self-review workflow. Source anchors verify the cited passage, not semantic correctness of every possible student answer. The slower multiple-choice AI check remains available for users who want it. Prepared banks are called “Continue prepared study session”; reuse is not presented as fresh instant generation. Older MCQ sets retain a distinct label.

A new additive schema 12 stores prepared card sets separately from attempts and learning evidence. Source/version fingerprints invalidate stale banks. Completing a session saves actual written responses and self-review so that chat can recall it later.

## Validation

- Actual DSA material: six relevant questions in **95.4 seconds**, with **one model request**, using the existing local qwen3.5:4b installation. This is a measured trial, not a guarantee for every document or computer.
- The real saved-data overview recognised the DSA and OS materials, existing practice scores and calendar events without calling a model.
- The new six-question bank was validated in an isolated database; preparation added no attempted quiz, grade or learning evidence.
- 244 automated checks: 239 passed and 5 platform-dependent skips. Coverage includes malformed PDF continuation rejection, preservation of numerical givens/code, persistent learning recall, document-scope override, calendar/attendance distinctions, source-bound cards, one-request preparation, invalidation, cancellation and a visible study layout.
- The study reader was rendered at 690 × 620 with question, answer, source and self-review controls visible together.

The original PDFs and existing learning records are preserved. The source archive and GitHub repository exclude user materials, settings, model weights, database files and local benchmark artifacts.
