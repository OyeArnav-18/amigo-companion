# AMIGO — Contextual practice correction

Updated 9 December 2026.

The earlier instant quiz treated a clause in an unsolved exam problem as a teaching fact. It generated an incomplete question (“What is whether the system…?”) and padded a lone answer with generic “not stated” alternatives. That was not useful exam preparation.

## Current behavior

Practice identifies explanatory notes, worked notes with labelled solutions, and unsolved question sheets before choosing a mode. Wrapped lines are joined into complete question stems. Original numerical givens and source references are retained; labelled solutions are kept separate from the question. Section labels do not leak from one lab set into the next.

For an OS question sheet, the default is **Topic concepts** when a matching built-in pack exists. **Focus topic** can narrow it to Banker's algorithm, page faults/replacement, deadlocks, virtual memory/swapping, files, free-space management or disk scheduling. The 23-question pack uses substantive same-subject choices, definitions, distinctions and a few independently checked numerical scenarios. Sessions cover different matched topics before repeating one. It is a bounded OS pack, not a universal question generator.

These answer keys use reviewed background references. The interface and each explanation distinguish that background from the question paper, which does not supply the answers. Each stored question retains its matched source question, topic, reference URL and generator version.

**Original exam questions** keeps complete source prompts for written practice, including numerical data. Choose a short session or all matched questions, up to 50. It uses self-review without invented marks. **Viva** uses matched topic prompts and labelled background points where available, or the original prompts for other subjects.

Explanatory notes can still support a source-fact quiz or an explicitly labelled memory exercise, but generic filler choices are removed. Incomplete clauses and task instructions are rejected. AI source-only generation is blocked for an unsolved question sheet; worked notes are required for source-supported answers.

The source picker recomputes the source type, available modes and focus topics when another document is selected. A source for a different subject cannot keep the previous PDF's OS topic choices. Practice now retains full indexed section text and reads up to 32 sections grouped by document in order, rather than disconnected 1,000-character samples. Larger sources disclose the coverage limit and exclude the last possibly incomplete original prompt.

## Verification

211 automated checks: 206 passed and 5 platform-dependent skips. New checks reproduce the reported fragment, reject generic filler, distinguish unsolved questions from worked solutions, preserve wrapped numerical problems, verify topic isolation and source changes, retain provenance, and independently calculate the vector-Need, FCFS movement and FIFO/LRU example keys.

A check against the actual indexed PDF found 17 complete prompts and 8 OS topic areas. It produced five substantive topic questions and retained the original page-replacement and disk-scheduling givens. The check ran in a temporary database; no validation quiz or result was added to the user's data. Existing scores and historical questions are preserved, with older extraction-based practice identified in its detailed history.

## Background references

The practice items are original questions using standard OS concepts. The following academic references support their answer keys; no live web lookup or PDF upload is performed when taking a pack quiz.

- [Deadlocks and resource safety — UIC](https://www.cs.uic.edu/~jbell/CourseNotes/OperatingSystems/7_Deadlocks.html)
- [Banker's algorithm and safe states — NYU](https://cs.nyu.edu/~gottlieb/courses/2000s/2003-04-spring/os202/lectures/lecture-12.html)
- [Operating Systems course notes — Constructor University](https://cnds.constructor.university/courses/os-2023/os-notes.pdf)
- [Virtual memory and page replacement — UIC](https://www.cs.uic.edu/~jbell/CourseNotes/OperatingSystems/9_VirtualMemory.html)
- [Virtual memory and LRU — Loyola](https://os.cs.luc.edu/kernelmm)
- [Disk scheduling — UIC](https://www.cs.uic.edu/~jbell/CourseNotes/OperatingSystems/12_MassStorage.html)
- [File access and attributes — UIC](https://www.cs.uic.edu/~jbell/CourseNotes/OperatingSystems/11_FileSystemInterface.html)
- [File metadata and free-space management — UIC](https://www.cs.uic.edu/~jbell/CourseNotes/OperatingSystems/12_FileSystemImplementation.html)
- [Classic swapping — UIC](https://www.cs.uic.edu/~jbell/CourseNotes/OperatingSystems/8_MainMemory.html)
