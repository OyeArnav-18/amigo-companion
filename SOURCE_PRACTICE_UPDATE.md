# Source practice and notes layout — 10 December 2026

The old instant fact extractor turned clauses into malformed stems and reused overlapping definitions as choices. The AI path also required the generated answer text to match both an option and a source quote verbatim; valid paraphrases failed that test. A short read timeout could interrupt the CPU model before it finished reading a review request.

## Current behaviour

- Knowledge/Notes uses a draggable list/reader divider, two-line elided entries, a bounded title with full-name tooltip, a larger text preview and four compact actions. Summarise, edit context and full metadata are under More.
- Source quiz preparation samples up to five clean page/section passages from the selected indexed source. PDF code/column fragments are avoided where possible. This is selected-passage practice, not an exhaustive exam of the PDF.
- The generator returns stable A/B/C/D labels. It does not have to reproduce the answer text verbatim. Application questions are preferred over rewritten definitions.
- Each question receives a separate review request containing shuffled literal choices and no proposed answer key or explanation. The schema supplies the full choice texts as verdict keys, avoiding erroneous A/B/C/D mapping by the model. The reviewer judges every choice as correct, incorrect or unclear. Acceptance requires exactly one defensible choice, agreement with the proposed key, clear wording and plausible alternatives. Duplicate/near-duplicate prose choices and generic filler are also rejected locally. Code punctuation is preserved: student.id, student->id and student[id] are distinct expressions.
- Feedback quotes the app-selected evidence rather than trusting a separate, unreviewed model explanation.
- A single bounded repair pass replaces failed items while retaining accepted ones. A shorter accepted set is usable; an empty set is never saved. Progress and cancellation remain available.
- Accepted questions retain exact app-selected evidence, page references, source fingerprint and generator version. Saved source quiz reuses those questions without Ollama and reshuffles positions with the answer key remapped. Source edits invalidate reuse. Older heuristic quizzes remain historical records and are not used as the new cache.
- PDF/note practice, topic practice and guided learning-path AI checks share the semantic engine. The old fact and sentence-recall generators are removed from active practice menus; their service functions remain for compatibility with earlier records/tests. The reviewed OS background pack and original exam/viva practice retain their distinct labels.
- Evidence points are based on the saved answer key. An AI practice score does not automatically establish mastery.

## Research informing the change

[Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs) supports schema-constrained JSON and validation. A schema controls response structure; it does not establish factual or pedagogical correctness. Stable labelled choices remove the redundant exact-answer-text requirement.

[Institutional assessment guidance](https://medicine.ecu.edu/academicaffairs/educational-policies-and-standard-operating-procedures/m1-assessment/) supports focused stems, meaningful concepts and plausible homogeneous distractors. These principles inform the prompts and ambiguity checks.

[A systematic review of automatic question generation](https://pmc.ncbi.nlm.nih.gov/articles/PMC11623049/) describes a multi-stage pipeline including preprocessing, generation and postprocessing. AMIGO now separates those responsibilities rather than relying on a sentence-template fallback.

[Retrieval-based MCQ evaluation research](https://aclanthology.org/2024.inlg-main.16/) discusses limitations of lexical-overlap evaluation. Verbatim overlap alone is not a meaningful test of question quality.

## Limits

The independent request uses the same installed local model, not a separate human or a stronger verification model. It can agree with a wrong or ambiguous draft. Quality still depends on the model and the notes, including errors already present in a source. Inspect the supporting passage when an answer seems doubtful. No claim of guaranteed correctness, exhaustive syllabus coverage or automated oral grading is made.

A quiz-specific OLLAMA_PRACTICE_MODEL setting can select a stronger installed model while normal chat keeps its own model. Quiz requests retain their model for only two minutes after use.

First preparation on this CPU can take several minutes (the initial larger-model trial took about seven minutes before the per-question review improvement); saved-question reuse avoids the model call. The base update adds no package dependency or paid service. A larger local model was downloaded to D: only after the user requested that test. User PDFs, database, local settings and model files are excluded from source control and source archives.

## Desktop verification

The small 2B model produced both malformed drafts and incorrect review labels in live tests. A strict per-choice run rejected the batch instead of saving misleading questions; the final review replay retained a supported item and rejected others. This is not evidence of consistent automatic quality. A five-question DSA set was separately checked against the selected PDF and GNU C reference and prepared in an isolated database for immediate reuse. This prepared set is labelled source-checked-session, not as a successful local-model generation run. No fake quiz attempts or progress were created.


After the user approved a larger-model test, qwen3.5:4b was installed under the existing D: model directory (3,324,173,934 bytes). It loaded at about 2.93 GiB as reported by Ollama, with around 1.3 GiB of physical memory still available during the trial. It produced substantially more concrete code/application drafts. The initial full drafting/review/repair trial took 440.9 seconds; not every item passed. After fixing operator comparison, a targeted replay of those real 4B drafts using the final per-question literal-text reviewer accepted the structure-member-access item and rejected uncertain alternatives in other items. The replay took 162.8 seconds and is not represented as a fresh drafting run. General automatic pedagogical reliability remains limited.

The installed configuration selects 4B for quiz preparation and retains 2B for ordinary chat. No other applications were closed to free memory. The five prepared source-checked questions remain the default instant practice for this PDF. Their keys were checked against the note passages and the GNU C reference (https://ftp2.gwdg.de/pub/gnu/www/savannah-checkouts/gnu/gnu-c-manual/gnu-c-manual.html), independently of the small model's output. No practice attempt, score or learning-state evidence was fabricated.

Final regression suite: 228 checks, 223 passed and 5 platform-dependent skips. Compact notes rendering was checked at 650 by 450 and 850 by 550, and the running Windows application showed the larger preview, bounded titles and the five-question saved-practice choice.
