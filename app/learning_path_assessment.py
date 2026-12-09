"""Ground a short generated check in exact passages and derive its answer keys."""
import re
from .domain import AmigoServiceError
from .source_context import source_profile,statement_candidates,quiz_quality

QUESTION_SCHEMA = {
    'type':'object','properties':{'questions':{'type':'array','minItems':3,'maxItems':3,'items':{
        'type':'object','properties':{
            'question':{'type':'string'},
            'options':{'type':'array','minItems':4,'maxItems':4,'items':{'type':'string'}},
            'answer_text':{'type':'string'},'explanation':{'type':'string'},
            'support_quote':{'type':'string'},'source_index':{'type':'integer','minimum':1,'maximum':4}},
        'required':['question','options','answer_text','explanation','support_quote','source_index']}}},
    'required':['questions']}


def normalized(value):
    return ' '.join(str(value).casefold().split())


def numbers(value):
    return set(re.findall(r'(?<![\w.])-?\d+(?:\.\d+)?',str(value)))


def validate_questions(parsed, chunks):
    if source_profile(chunks)['kind']=='question_sheet':
        raise AmigoServiceError('The source is an unsolved question sheet. Use original exam practice or topic concepts instead of guessing its answers.')
    questions=parsed.get('questions')
    if not isinstance(questions,list) or len(questions)!=3:
        raise AmigoServiceError('A check needs three complete questions.')
    clean=[];seen=set()
    for question in questions:
        if not isinstance(question,dict):raise AmigoServiceError('A question was malformed.')
        prompt=str(question.get('question') or '').strip()
        options=question.get('options')
        answer=str(question.get('answer_text') or '').strip()
        explanation=str(question.get('explanation') or '').strip()
        quote=str(question.get('support_quote') or '').strip()
        source_index=question.get('source_index')
        if not prompt or len(prompt)>1000 or normalized(prompt) in seen:
            raise AmigoServiceError('Questions must be short and distinct.')
        seen.add(normalized(prompt))
        if not isinstance(options,list) or len(options)!=4 or any(not isinstance(option,str) or not option.strip() or len(option)>500 for option in options):
            raise AmigoServiceError('Each question needs four different short choices.')
        options=[option.strip() for option in options]
        if len({normalized(option) for option in options})!=4:
            raise AmigoServiceError('A question repeated answer choices.')
        keys=[index for index,option in enumerate(options) if normalized(option)==normalized(answer)]
        if len(keys)!=1:raise AmigoServiceError('The answer text must match exactly one answer choice.')
        if not isinstance(source_index,int) or isinstance(source_index,bool) or not 1<=source_index<=len(chunks):
            raise AmigoServiceError('A question referenced a missing source.')
        source=normalized(str(chunks[source_index-1]['body'])[:1000])
        support=normalized(quote)
        if not support or len(quote)>1000 or support not in source:
            raise AmigoServiceError('A supporting quote was not present in the supplied excerpt.')
        if not answer or not re.search(r'(?<!\w)'+re.escape(normalized(answer))+r'(?!\w)',support):
            raise AmigoServiceError('The correct answer must appear directly in its supporting quote.')
        if not explanation or not normalized(explanation).startswith(normalized(answer)):
            raise AmigoServiceError('The explanation must begin with its correct answer text.')
        if not numbers(prompt).issubset(numbers(source)) or not numbers(explanation).issubset(numbers(support)):
            raise AmigoServiceError('A question or explanation introduced unsupported numbers.')
        if numbers(prompt) and re.search(r'probability.*(?:both|a and b)|(?:both|a and b).*probability',prompt,re.I) and len(numbers(prompt))<2:
            raise AmigoServiceError('A joint probability question must state both given probabilities.')
        clean.append({'question':prompt,'options':options,'answer_index':keys[0],
                      'explanation':explanation+f'\nSource [S{source_index}]: '+quote,
                      'practice_kind':'concept_grounded','support_quote':quote,'source_index':source_index})
    errors=quiz_quality(clean)
    if errors:raise AmigoServiceError(errors[0])
    return clean


def recall_questions(chunks, count=3):
    """Build exact-source sentence completions, labelled as recall, without an LLM."""
    import hashlib
    import random
    candidates=[];seen=set()
    if source_profile(chunks)['kind']=='question_sheet':
        raise AmigoServiceError('This is a question sheet, not explanatory notes. Choose topic concepts, original exam questions or viva practice.')
    for source_index,sentence in statement_candidates(chunks[:8]):
        words=sentence.split()
        if normalized(sentence) in seen:continue
        match=re.search(r'\b(?:is|are|means|measures|describes|equals|affect|range from|consists of)\s+',sentence,re.I)
        if match and len(sentence[match.end():].split())>=2:
            prefix=sentence[:match.end()].strip();answer=sentence[match.end():].rstrip('.!?').strip()
        else:
            keep=max(3,len(words)//2);prefix=' '.join(words[:keep]);answer=' '.join(words[keep:]).rstrip('.!?').strip()
        if not answer or len(answer)>220 or len(prefix)<8:continue
        seen.add(normalized(sentence));candidates.append((sentence,prefix,answer,source_index))
    if not candidates:raise AmigoServiceError('Add a few clear sentences to your source or takeaway before making a recall check.')
    results=[]
    for sentence,prefix,answer,index in candidates[:max(1,min(int(count),8))]:
        alternatives=[]
        for other in candidates:
            value=other[2]
            if normalized(value)!=normalized(answer) and normalized(value) not in {normalized(item) for item in alternatives}:alternatives.append(value)
        if not alternatives:continue
        options=[answer]+alternatives[:3]
        random.Random(hashlib.sha256(sentence.encode()).digest()).shuffle(options)
        results.append({'question':f'Complete this exact sentence from your source:\n{prefix} ___',
                        'options':options,'answer_index':options.index(answer),
                        'explanation':f'{answer} completes the original sentence.\nSource [S{index}]: {sentence}',
                        'practice_kind':'source_recall','support_quote':sentence,'source_index':index,'generator_version':'context-practice-2'})
    return results

def fact_questions(chunks,count=5):
    """Ask about explicitly stated subject/relation facts; derive keys without a model."""
    import random,hashlib
    candidates=[];seen=set()
    templates={'is':'What is {subject}, according to your notes?', 'are':'What are {subject}, according to your notes?',
        'describes':'What does {subject} describe?', 'measures':'What does {subject} measure?',
        'means':'What does {subject} mean?', 'has':'What does {subject} have?', 'have':'What do {subject} have?',
        'consists of':'What does {subject} consist of?'}
    if source_profile(chunks)['kind']=='question_sheet':
        raise AmigoServiceError('These are exam questions, not answer facts. Choose topic concepts or practise the complete original questions.')
    for index,sentence in statement_candidates(chunks[:8]):
        match=re.fullmatch(r'(.{4,120}?)\s+(is|are|describes|measures|means|has|have|consists of)\s+(.+?)[.!]?',sentence,re.I)
        if not match:continue
        subject,verb,answer=match.groups();answer=answer.rstrip('.!?').strip()
        if not answer or len(answer)>220 or len(subject.split())>16:continue
        question=templates[verb.casefold()].format(subject=subject[0].lower()+subject[1:])
        if normalized(question) in seen:continue
        seen.add(normalized(question));candidates.append((question,answer,sentence,index))
    if not candidates:
        raise AmigoServiceError('These excerpts do not contain enough stated facts for an instant MCQ. If they are lab questions or tasks, choose Viva or source recall, or add notes with worked explanations.')
    results=[]
    for question,answer,quote,index in candidates[:max(1,min(int(count),8))]:
        alternatives=[]
        for _,other,_,_ in candidates:
            if normalized(other)!=normalized(answer) and normalized(other) not in {normalized(value) for value in alternatives}:alternatives.append(other)
        if len(alternatives)<2:continue
        options=[answer]+alternatives[:3]
        random.Random(hashlib.sha256(question.encode()).digest()).shuffle(options)
        results.append({'question':question,'options':options,'answer_index':options.index(answer),
                        'explanation':f'From your notes: {quote}\nSource [S{index}]',
                        'practice_kind':'source_facts','support_quote':quote,'source_index':index,'generator_version':'context-practice-2'})
    if not results:raise AmigoServiceError('There are not enough clear facts for meaningful MCQ choices. Use viva or add explanatory notes.')
    errors=quiz_quality(results)
    if errors:raise AmigoServiceError(errors[0])
    return results
