# AMIGO — PDF notes with saved event and activity context

Updated 9 December 2026.

## Use it

1. Expand AMIGO and open Knowledge → Notes → + Add PDF notes….
2. Choose a PDF. Enter a title, topic, event/programme label and optional context such as “Notes for the robotics workshop”. You can connect it to an existing goal, project, activity, event or planned session; a label alone is enough.
3. AMIGO copies the original to its managed materials folder, indexes readable text in the background and adds a PDF entry beside your typed notes. The original stays where it is. Imported files are limited to 250 MB. Identical PDFs reuse their existing copy, including copies already registered as Materials; separate contexts can reference that copy.
4. Select a PDF to inspect a read-only excerpt preview or open the saved PDF. Edit context changes its stored labels and associations; it does not rewrite or move the PDF.
5. Choose Use in chat and ask, for example, “What should I bring?” or “Where is the venue?”. Summarise notes asks for an overview of selected excerpts. The visible Using PDF notes label identifies the current source. Follow-up questions continue with that PDF until you choose Clear, name another PDF or start a new chat. History restores that chat's chosen PDF.

## What is remembered

SQLite stores the title, topic, collection label, purpose and optional association. The managed PDF copy is the source; a searchable index retains extracted text with page labels. The local Ollama model receives only selected excerpts and the saved context. PDF mode bypasses action/cleanup routing and external web research. Text inside a PDF is reference data, not permission to act on the computer.

Linking an activity does not log a second activity. Linking a goal does not claim mastery or complete a milestone. Dates mentioned in a PDF are not automatically added as tasks, reminders or Calendar entries. The typed Markdown editor remains available; switching away from an unsaved draft offers Save, Discard or Cancel.

## Limits

Selectable text PDFs work. Image-only/scanned or encrypted/unreadable files are saved with their indexing error; AMIGO cannot answer from missing text. OCR is a future feature. Mixed PDFs may contain readable text alongside unreadable diagrams or scanned pages; figures, handwriting and layout are not interpreted. Summaries cover retrieved/representative excerpts, not a guarantee of every point on every page. Keyword retrieval and model answers can miss information, so check the cited pages for important details.

A collection label organizes the initial copy in PDF Notes/<label>. Changing the label later is a metadata change; it preserves the existing file location. If the PDF was already registered elsewhere, its existing managed copy is reused. Editing a label does not remove independently established topic or project links.

## Validation

176 automated checks: 171 passed, 5 platform-dependent skips. The new PDF checks cover original preservation, duplicate reuse, event-label context, goal/project links, scoped retrieval, indexed/unreadable states, per-chat persistence, new-chat isolation, History restoration, named-PDF switching, ambiguity choices, source citations, unsaved typed notes and migration from schema 9.

A live qwen3.5:2b check used an isolated two-page sample PDF. It correctly reported registration closing on 18 December 2026, resolved “And where is it?” to Room 204, and acknowledged that the registration fee was not given. Approximate reply times on this desktop were 26, 12 and 19 seconds. These are sample results, not an accuracy or speed guarantee. No sample PDF, goal or event was inserted into the user's database.

The default database is backed up before the desktop release applies additive schema 10. Existing conversations, goals, notes, materials, settings, voice models and model configuration are retained.
