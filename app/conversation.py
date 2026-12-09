"""Resolve common human replies to a concrete list of file choices."""
import re


def choose_item(prompt: str, matches: list) -> dict | None:
    text = prompt.strip().casefold().rstrip('.!?')
    text = re.sub(r'^(?:please\s+)?(?:open|choose|select|use)\s+', '', text)
    text = re.sub(r'^(?:the|option|number)\s+', '', text)
    text = re.sub(r'\s+(?:one|file|folder|option)$', '', text)
    words = {'one':1,'first':1,'1st':1,'two':2,'second':2,'2nd':2,'three':3,'third':3,'3rd':3,
             'four':4,'fourth':4,'4th':4,'five':5,'fifth':5,'5th':5,'six':6,'sixth':6,'seven':7,'seventh':7,'eight':8,'eighth':8}
    index = int(text) if text.isdigit() else words.get(text)
    if index is not None and 1 <= index <= len(matches): return matches[index-1]
    normalized = re.sub(r'[^a-z0-9]+','',text)
    candidates=[]
    for item in matches:
        path = str(item['path']).replace('\\','/')
        if normalized in {re.sub(r'[^a-z0-9]+','',part.casefold()) for part in (path,path.rsplit('/',1)[-1])}:
            candidates.append(item)
    return candidates[0] if len(candidates)==1 else None
