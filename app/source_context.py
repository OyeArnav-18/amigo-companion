"""Read document structure before proposing a practice format."""
import re

START = re.compile(r'^(?:apply|define|explain|identify|list|distinguish|describe|illustrate|determine|find|elaborate|compare|discuss|write|implement|design|simulate|develop|calculate|what|why|how|when|which)\b',re.I)
PREFIX = re.compile(r'^(?:(?:Q(?:uestion)?\s*\d+|\d+|[a-z])[.):]\s*)+',re.I)
HEADER = re.compile(r'^(?:(?:long|short)\s*(?:q(?:uestions?)?)|set\s*\d+|page\s*\d+\s*(?:of|/)\s*\d+|q(?:uestion)?\s*\d+)$',re.I)
CLAUSE = re.compile(r'\b(?:whether|determine|calculate|illustrate|identify|explain|consider|assume|given|find|choose|state whether|write|implement)\b',re.I)

TOPICS = [
 ('banker',"Banker's algorithm",r"\bbanker|\bsafe (?:state|sequence)\b.{0,200}\b(?:resource|process|deadlock)|\b(?:resource|process|deadlock)\b.{0,200}\bsafe (?:state|sequence)\b"),
 ('deadlock','Deadlocks',r'\bdeadlocks?\b'),
 ('page_fault','Page faults',r'\bpage fault'),
 ('replacement','Page replacement',r'\bpage replacement|\b(?:fifo|lru|optimal)\b.{0,140}\b(?:page|frame)|\bpage\b.{0,140}\b(?:fifo|lru|optimal)\b'),
 ('free_space','Free-space management',r'\bfree.space (?:management|allocation)|\bbitmap\b.{0,120}\b(?:grouping|counting|free)'),
 ('virtual','Virtual memory and swapping',r'\bvirtual memory|\bdemand paging|\bswapping\b.{0,100}\b(?:process|memory|operating system)|\b(?:process|memory|operating system)\b.{0,100}\bswapping\b'),
 ('files','Files and access methods',r'\bfile control block|\bfcb\b|\bfile access|\bfile attributes'),
 ('disk','Disk scheduling',r'\bdisk scheduling|\bhead movement|\bsstf\b|\bc.scan\b|\bc.look\b'),
]


def clean(value):
    value=str(value).replace('\u2019',"'")
    return ' '.join(value.split())


def question_units(chunks):
    """Keep original multi-line question stems, numerical givens and page references."""
    units=[];current=[];solution=[];refs=[];seen=set();headings=[];in_solution=False;last_path=None;marked_unit=False
    def finish():
        nonlocal current,solution,refs,in_solution,marked_unit
        if current:
            text='\n'.join(current).strip();key=clean(text).casefold()
            if 4<=len(text.split())<=260 and len(text)<=2200 and key not in seen:
                seen.add(key);units.append({'question':text,'source_ref':' · '.join(dict.fromkeys(refs)),
                                           'section':' · '.join(headings[-2:]),'solution':clean(' '.join(solution))})
        current=[];solution=[];refs=[];in_solution=False;marked_unit=False
    for chunk in chunks:
        path=chunk.get('note_id') or chunk.get('material_id') or chunk.get('source_path') or chunk.get('reference','')
        if last_path is not None and path!=last_path:finish();headings=[]
        last_path=path
        reference=chunk.get('reference') or (str(chunk.get('source_path',''))+' '+str(chunk.get('source_locator',''))).strip()
        # A marker can follow another question on the same extracted line.
        text=str(chunk.get('body',''))
        text=re.sub(r'\s+(?=(?:[a-z]\)|Q\d+[.])\s*(?:Apply|Define|Explain|Identify|List|Write|Describe|Distinguish))','\n',text)
        for raw in text.splitlines():
            line=clean(raw)
            if not line:
                if current and not in_solution and re.search(r'[.?]$',current[-1]) and not headings and not marked_unit:finish()
                continue
            if HEADER.fullmatch(line):
                if not line.casefold().startswith('page'):
                    finish();headings=[line]
                continue
            solution_match=re.match(r'^(?:answer|solution|worked solution|ans\.?)\s*(?::|-|$)\s*(.*)',line,re.I)
            if solution_match and current:
                in_solution=True
                if solution_match.group(1):solution.append(solution_match.group(1))
                continue
            if re.match(r'^(?:syntax|uses|example|ex|output|bit fields?|accessing structure elements|type def)\s*:',line,re.I):
                finish();continue
            marked=bool(PREFIX.match(line))
            stripped=PREFIX.sub('',line).strip()
            # Subject labels such as "Shell script:" belong to the question, not an answer.
            start_text=re.sub(r'^(?:shell script|c program)\s*:\s*','',stripped,flags=re.I)
            if in_solution and not marked:
                solution.append(line);refs.append(reference);continue
            if re.match(r'^(?:compare|compared)\s+(?:to|with)\b',start_text,re.I):
                finish();continue
            if START.match(start_text):
                finish();current=[stripped];refs=[reference];marked_unit=marked
            elif current:
                if (not marked and re.match(r'^[A-Za-z][A-Za-z /&-]{2,55}:$',line)) or sum(len(v) for v in current)+len(line)>2200:
                    # Oversized units are discarded, never presented as clipped questions.
                    if sum(len(v) for v in current)+len(line)>2200:current=[]
                    finish();continue
                current.append(line);refs.append(reference)
    finish()
    return units


def source_profile(chunks):
    units=question_units(chunks)
    text='\n'.join(str(chunk.get('body','')) for chunk in chunks)
    headers=bool(re.search(r'(?im)^\s*(?:long\s*q|short\s*q|set\s*\d|Q\d+[.]|[ab]\))',text))
    solutions=bool(re.search(r'(?im)^\s*(?:answer|solution|worked solution|ans\.?)\s*(?:[:\-]|$)',text))
    words=len(text.split());prompt_words=sum(len(unit['question'].split()) for unit in units)
    paper=bool(units) and not solutions and (headers or prompt_words/max(1,words)>.65)
    topics=[]
    for key,title,pattern in TOPICS:
        hit=re.search(pattern,text,re.I|re.S)
        if hit:
            evidence=next((unit for unit in units if re.search(pattern,unit['question'],re.I|re.S)),None)
            if evidence is None:
                chunk=next(c for c in chunks if re.search(pattern,str(c.get('body','')),re.I|re.S))
                evidence={'question':clean(chunk['body'])[:280],'source_ref':chunk.get('reference','')}
            topics.append({'key':key,'title':title,'position':hit.start(),'evidence':evidence})
    topics.sort(key=lambda item:item['position'])
    return {'kind':'question_sheet' if paper else 'worked_notes' if solutions else 'study_notes',
            'questions':units,'topics':topics,'has_solutions':solutions,
            'summary':f"Exam / lab question sheet · {len(units)} complete prompts" if paper else 'Study notes / explanations'}


def statement_candidates(chunks):
    """Only declarative sentences, never a trailing clause in a question or instruction."""
    for index,chunk in enumerate(chunks,1):
        text=re.sub(r'(?im)^\s*(?:answer|solution|worked solution|ans\.?)\s*:\s*','',str(chunk.get('body','')))
        # Join wrapped PDF lines before sentence segmentation; keep paragraph boundaries.
        text=re.sub(r'(?<!\n)\n(?!\n)',' ',text)
        for sentence in re.split(r'(?<=[.!?])\s+|\n\s*\n',text):
            sentence=clean(sentence).strip('#*- ')
            unmarked=PREFIX.sub('',sentence)
            if '?' in sentence or START.match(unmarked) or CLAUSE.search(sentence):continue
            if not 5<=len(sentence.split())<=45:continue
            if re.match(r'^(?:whether|that|if|this|it|there|the following|for each|such that)\b',sentence,re.I):continue
            yield index,sentence


def quiz_quality(questions):
    """Common quality gate for generated, extracted and reviewed MCQs."""
    errors=[]
    for question in questions:
        stem=clean(question.get('question',''));options=question.get('options',[])
        if re.search(r'\b(?:what|which)\s+(?:is|are)\s+(?:whether|that|if|how|why)\b',stem,re.I):errors.append('A question was made from an incomplete clause.')
        if len(options)<2 or len({clean(value).casefold() for value in options})!=len(options):errors.append('Answer choices must be different and substantive.')
        if any(re.search(r'^(?:none of|all of|not (?:given|stated)|(?:this|the source|the notes|no phrase|none of the quoted).*(?:not state|no definition|not given|does not|no phrase|apply))',clean(option),re.I) for option in options):
            errors.append('Generic filler choices are not useful practice.')
    if not questions:errors.append('No useful questions could be made from this source.')
    return errors
