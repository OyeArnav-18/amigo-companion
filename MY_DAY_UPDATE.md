# AMIGO — My day popup and personal-folder opening

Updated 8 November 2026.

The compact window now contains a My day sidebar beside chat: a growth plant for the first active goal, completed/total milestones, recorded activity count, the next two unfinished tasks, and the nearest goal/milestone/calendar due dates. Extra items show a count; full titles appear on hover. Today and due-date headings open the relevant full view. The sidebar refreshes when reopened, when switching views, after an assistant task and every 30 seconds while visible.

The popup is slightly wider to keep both sections readable. On small screens it can occupy more than one fifth of the screen. The native maximise button now reveals the full workspace; Compact returns to the bottom-right summary.

Opening files now falls back from My Materials to Windows Desktop, Documents and Downloads, including the OS-configured OneDrive locations and the local Documents folder when different. Try “open ARMS DAY.pdf”, “open Desktop”, “open Project notes on my desktop”, or a full document path within those folders. Multiple matching names require a choice. Search is bounded for responsiveness; give a location or full path if a broad search reaches its limit. Folders and common document/media formats are supported; executable scripts and linked items are excluded from this opener. Writes, renames and deletions still use the existing My Materials rules.

Verification: 130 tests run, 124 passed and 6 platform-dependent skips. New checks cover personal-folder matching, ambiguous choices, write-boundary preservation, application-name routing, saved task/deadline refresh and native maximise/compact behavior. Both filenames in the supplied screenshots were located in Downloads. UI preview used an isolated temporary database.
