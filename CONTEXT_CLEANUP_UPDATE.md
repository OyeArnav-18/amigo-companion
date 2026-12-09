# AMIGO — Context and storage cleanup update

Updated 8 November 2026.

The supplied recording showed repeated questions, an invented Desktop/Downloads path, promises to scan without any actual scan, and a workspace-only refusal after agreeing to help. This release adds an implemented cleanup workflow and keeps its state outside the language model.

## Use it naturally

Say “Help me clean up Downloads”. Then refine with “Only the last 10 days”, “Keep one copy”, “Can you check yourself?” or “Python notebooks in the past month”. AMIGO remembers the folder, category and date filter. It uses the Windows Downloads location, not a guessed Desktop/Downloads path. The menu also offers Scan Downloads / cleanup.

The Review cleanup button appears after a real scan. It opens a list with file sizes, dates, copy-to-keep and folder locations. Nothing starts selected. Quick filters switch between exact duplicates, large files (50 MB+), notebooks (.ipynb) and installers/archives. Select files and confirm Move to Recycle Bin. A plain “yes” in chat never removes files. Emptying the Bin remains a separate user action; moving files there does not immediately reclaim their disk allocation.

## What changed

- Active cleanup state retains folder/category/date constraints across follow-ups; repeated requests reuse a scan and cached content hashes. Scope is visible in the review window and button tooltip.
- Duplicate candidates are identified by SHA-256 contents, even if names differ. The oldest existing copy is kept, including older originals outside the date window. Different-content versions are kept.
- Date filters use creation date (an approximation for download date), labelled explicitly. Recent notebooks include .ipynb, not .py source files.
- Scans are read-only, cancellable and bounded: 30,000 files / 20 seconds for inventory, 512 MB per hashed file, 2 GB total hash budget / 40 seconds for duplicate checks. Incomplete scans are labelled.
- Cleanup excludes linked items and hard links; selected files and keeper contents are checked again before recycling. Changed or missing files are skipped. No permanent-delete fallback exists.
- Chat context increased from four to twelve messages with a 7,000-character cap; capability descriptions now match personal-file opening and reviewed cleanup.
- “The second one” resolves file choices, “open it” retains the last personal file, new commands can replace a pending choice, and new chats clear pending actions.

## Verification

138 automated checks: 132 passed, 6 platform-dependent skips. Tests include the recording’s follow-up sequence, read-only scans, content-based duplicates, keeper preservation, changed-file rejection, explicit confirmation, unchecked review defaults, context reset and ordinary conversation routing. Fixture recycling is tested with a controlled fake backend; real user files are scanned only, not removed during verification.

This is a bounded cleanup assistant for Desktop, Documents and Downloads. It does not yet organise arbitrary drives, inspect cloud-only file contents, empty the Recycle Bin, or guarantee every possible conversational phrase. Those should be added as explicit capabilities with their own previews.
