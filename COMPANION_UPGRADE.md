# Companion upgrade — 7 November 2026

Base: https://github.com/Nidhi-p28/amigo, commit f214870.

Implemented: corner-first launch; compact/expanded views sharing the same conversation and six workspace pages; deterministic window-size commands for voice or text; uncluttered header and separate workspace navigation; visible local-AI connection and model selection; explicit light palette; local-runtime startup on a background worker; one instance per user; safer shutdown of speech and health workers.

Preserved: file create/read/update/delete confirmation/rename/move protections, project hubs, goals and milestones, knowledge indexing and source links, learning evidence/quizzes, profile, calendar and chat history. Existing older AMIGO data is left in place; this version uses the GitHub project's own LocalAppData database and Documents/Amigo material library.

Verification: full automated suite plus new corner-sizing, display-offset, exact command-routing and conversation-preservation checks. Actual Windows popup, expanded view, microphone listener and local model response are checked separately. Spoken wake accuracy still needs a short real-user trial in this room.

Voice is not an OS service: AMIGO must be running in the tray. No Windows startup registration or cloud key was added. CPU inference is slower than a dedicated GPU; use Stop to cancel a slow response. Model quality and accuracy should be evaluated using your own study and file-management examples before a project demonstration.

Official runtime: https://docs.ollama.com/windows
Official speech model: https://alphacephei.com/vosk/models
