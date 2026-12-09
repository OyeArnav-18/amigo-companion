"""Small reviewed OS concept pack. Matched topics come from the user's source;
answer knowledge comes from the cited background references, never a fabricated PDF quote.
These are original practice questions, not copied exam questions or source prose.
"""
import hashlib
import random
from .domain import AmigoServiceError

VERSION='context-practice-2'
REFERENCES={
 'deadlock':'https://www.cs.uic.edu/~jbell/CourseNotes/OperatingSystems/7_Deadlocks.html',
 'banker':'https://cnds.constructor.university/courses/os-2023/os-notes.pdf',
 'safe':'https://cs.nyu.edu/~gottlieb/courses/2000s/2003-04-spring/os202/lectures/lecture-12.html',
 'memory':'https://www.cs.uic.edu/~jbell/CourseNotes/OperatingSystems/9_VirtualMemory.html',
 'lru':'https://os.cs.luc.edu/kernelmm',
 'disk':'https://www.cs.uic.edu/~jbell/CourseNotes/OperatingSystems/12_MassStorage.html',
 'files':'https://www.cs.uic.edu/~jbell/CourseNotes/OperatingSystems/11_FileSystemInterface.html',
 'blocks':'https://www.cs.uic.edu/~jbell/CourseNotes/OperatingSystems/12_FileSystemImplementation.html',
 'swap':'https://www.cs.uic.edu/~jbell/CourseNotes/OperatingSystems/8_MainMemory.html'}

# The correct option is stored as text, and its index is derived after shuffling.
# Each option is a plausible answer in the same subject, not filler or an unrelated noun.
BANK=[
 ('banker','safe',"What makes a resource-allocation state safe?",
  ['A completion order exists that can satisfy every declared maximum need','There is no deadlock at this instant, regardless of future requests','Available resources can satisfy at least one process, with no need to check the rest','Every process currently holds its maximum allocation'],
  'Safety depends on an available completion sequence under the declared maximum demands.'),
 ('banker','deadlock',"A state is unsafe. What can you conclude?",
  ['Deadlock is possible, but is not established merely by being unsafe','All processes are already permanently blocked','A safe sequence is guaranteed','All allocated resources must be preempted immediately'],
  'Unsafe describes loss of the safety guarantee; it does not by itself prove deadlock.'),
 ('banker','banker',"Maximum demand is [7, 5, 3], and allocation is [0, 1, 0]. What is remaining Need?",
  ['[7, 4, 3]','[7, 6, 3]','[0, 1, 0]','[7, 5, 3]'],
  'Subtract allocation component by component: [7-0, 5-1, 3-0] = [7, 4, 3].'),
 ('banker','banker',"In a safety check, Work=[3, 1] and an unfinished process has Need=[2, 1]. Can this process be selected?",
  ['Yes, because each remaining need is at most the corresponding Work value','No, because every need must be strictly smaller than Work','No, because a process can be selected only when its remaining Need is zero','No, because Work must cover its original maximum rather than its remaining Need'],
  'Compare each component: 2<=3 and 1<=1. Equality in a component is allowed.'),
 ('deadlock','deadlock',"Which item is NOT a necessary deadlock condition?",
  ['Resource preemption is permitted','Mutual exclusion','Hold and wait','Circular wait'],
  'The necessary condition is no preemption, rather than permission to preempt resources.'),
 ('deadlock','deadlock',"Requiring every process to request resources in one global order targets which deadlock condition?",
  ['Circular wait','Mutual exclusion','No preemption','Hold and wait'],
  'A common ordering prevents a cycle of processes each waiting for the next resource.'),
 ('page_fault','memory',"A valid virtual page is absent from RAM when referenced. What event requests OS handling?",
  ['A page-fault trap','A translation-cache miss that alone proves the page is resident','A normal page hit requiring no page-in','A write-protection fault on a resident read-only page'],
  'The nonresident valid page must be made available before the access can complete.'),
 ('page_fault','memory',"After bringing in a missing valid page and updating its mapping, what happens to the faulting instruction?",
  ['It is restarted','It is skipped and execution continues with the next instruction','The process restarts from its original entry point','The process is terminated because every page fault is an illegal access'],
  'Restarting allows the interrupted access to complete using the newly available page.'),
 ('replacement','memory',"FIFO must evict one resident page. Which page does it choose?",
  ['The page loaded earliest','The page referenced least recently','The page needed farthest in the future','The page with the fewest recorded accesses'],
  'FIFO tracks arrival order, not the most recent reference.'),
 ('replacement','lru',"LRU must evict one resident page. Which history matters?",
  ['Which page was last referenced longest ago','Which page first arrived in RAM','Which page has the fewest recorded references','Which page has its next use farthest in the future'],
  'LRU uses past recency of access; arrival order alone does not determine it.'),
 ('replacement','lru',"With three initially empty frames, references are 1, 2, 3, 1, 4. On reference 4, what do FIFO and LRU evict?",
  ['FIFO: 1; LRU: 2','FIFO: 2; LRU: 1','FIFO: 3; LRU: 3','FIFO: 4; LRU: 4'],
  'Page 1 arrived first, but its later hit makes page 2 the least recently referenced.'),
 ('replacement','memory',"Optimal page replacement assumes future references are known. Which resident page is selected?",
  ['The page whose next use is farthest away, or never occurs','The page whose last use was longest ago','The page that arrived earliest','The page with the fewest past references'],
  'Future-use distance determines the optimal victim, unlike past arrival or recency.'),
 ('virtual','memory',"What is the central idea of demand paging?",
  ['Bring a page into RAM when an access needs it','Load every process page before execution starts','Load pages only at fixed timer intervals regardless of references','Keep the complete process resident before allowing any execution'],
  'Demand paging avoids requiring every page to be resident before the process runs.'),
 ('virtual','swap',"In the classic swapping model, what movement frees RAM for another process?",
  ['Moving a process memory image to backing storage','Saving only CPU registers while leaving the memory image resident','Deleting virtual addresses without preserving the memory image','Changing page permissions without transferring memory contents'],
  'Backing storage holds the swapped-out image so physical memory can be reused.'),
 ('disk','disk',"What distinguishes LOOK from SCAN when servicing a disk request queue?",
  ['LOOK reverses at the last pending request in that direction','LOOK always visits both physical disk endpoints','LOOK chooses only the nearest request each time','LOOK wraps to the lowest pending request instead of reversing'],
  'LOOK avoids travel beyond the furthest pending request; SCAN traverses to the disk end.'),
 ('disk','disk',"Which workload can make a distant request wait indefinitely under SSTF?",
  ['New nearby requests keep arriving while the distant request waits','Only one distant request exists and no more requests arrive','A fixed finite request batch has no later arrivals','Each request arrives only after the queue becomes empty'],
  'Selecting the shortest seek can repeatedly postpone a more distant request.'),
 ('disk','disk',"In C-SCAN, what happens after the head reaches the high end?",
  ['It returns to the low end without servicing requests on the return','It reverses and services requests on the return sweep','It wraps from the highest pending request without reaching the disk end','It abandons the sweep and always chooses the nearest pending request'],
  'C-SCAN services in one direction and treats the return as a wraparound.'),
 ('disk','disk',"Under FCFS, the head starts at 53 and requests arrive as 98, 183, 37. What is total movement?",
  ['276 cylinders','130 cylinders','183 cylinders','236 cylinders'],
  'Movement is |98-53| + |183-98| + |37-183| = 45 + 85 + 146 = 276.'),
 ('files','files',"A program needs record 100 without reading records 1 through 99. Which access model supports this directly?",
  ['Direct access using a logical record or block number','Sequential-only access using repeated next-record operations','Append-only access restricted to the end of the file','Sequential tape access requiring a scan from an earlier position'],
  'Direct access permits addressing a chosen logical block or record without traversing all predecessors.'),
 ('files','files',"Which item is file metadata rather than the file's payload?",
  ['Access permissions','A paragraph stored inside the document','An image pixel stored in the file','An application record stored as file content'],
  'Permissions describe allowed access to a file rather than its contents.'),
 ('files','blocks',"What is a File Control Block used to keep?",
  ['File metadata and information locating its data blocks','Only the current offset of one open file descriptor','The payload bytes belonging to the entire file','Only the map of unallocated blocks for the whole disk'],
  'The file-system metadata connects a file to information about its stored blocks.'),
 ('free_space','blocks',"What does a free-space bitmap represent?",
  ['Allocation or availability using a bit associated with each block','A starting address and length for each consecutive free run','A next-pointer chain through individual free blocks','Groups of free-block addresses stored inside selected free blocks'],
  'A bit map records block status; which bit value means free is an implementation convention.'),
 ('free_space','blocks',"Why can counting represent a contiguous run of free blocks compactly?",
  ['It records a starting block and the length of the run','It stores one allocation-status bit for every disk block','It stores a next pointer in each individual free block','It stores groups of free-block addresses in a free block'],
  'A start address and run length describe adjacent free blocks without listing each separately.'),
]


def topic_questions(profile,count=5,focus=None,seed=''):
    selected=[topic for topic in profile['topics'] if focus in (None,'',topic['key'])]
    rng=random.Random(hashlib.sha256(str(seed).encode()).digest())
    groups=[]
    for topic in selected:
        pool=[entry for entry in BANK if entry[0]==topic['key']]
        rng.shuffle(pool)
        if pool:groups.append((topic,pool))
    if not groups:raise AmigoServiceError('No reviewed concept pack matches these topics. Use the original questions, viva, or notes with worked explanations.')
    rng.shuffle(groups);questions=[];round_index=0;count=max(1,min(int(count),8))
    while len(questions)<count:
        added=False
        for topic,pool in groups:
            if round_index>=len(pool):continue
            _,reference_key,prompt,choices,reason=pool[round_index]
            options=list(choices);rng.shuffle(options);reference=REFERENCES[reference_key]
            evidence=topic['evidence'];source_ref=evidence.get('source_ref','')
            questions.append({'question':prompt,'options':options,'answer_index':options.index(choices[0]),
                'explanation':reason+'\n\nTopic in your source: '+evidence['question'][:330]+'\n'+source_ref+'\nReviewed background: '+reference,
                'practice_kind':'reviewed_topic','topic_key':topic['key'],'topic_title':topic['title'],
                'source_question':evidence['question'],'reference_url':reference,'generator_version':VERSION})
            added=True
            if len(questions)>=count:break
        if not added:break
        round_index+=1
    return questions
