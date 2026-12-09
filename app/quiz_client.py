"""Cancellable structured-output transport for local practice generation."""
import json
import time
import requests
from .config import OLLAMA_BASE_URL,OLLAMA_PRACTICE_MODEL,OLLAMA_NUM_CTX
from .domain import AmigoServiceError


class OllamaQuizClient:
    def __init__(self,cancelled=lambda:False,*,max_tokens=1200,include_schema=True):
        self.cancelled=cancelled;self.response=None;self.model=OLLAMA_PRACTICE_MODEL;self.max_tokens=max_tokens;self.include_schema=include_schema
    def __call__(self,schema,system,user):
        if self.cancelled():return {}
        payload={'model':self.model,'think':False,'keep_alive':'2m','stream':True,'format':schema,
                 'messages':[{'role':'system','content':system},{'role':'user','content':user+('\nOutput schema: '+json.dumps(schema) if self.include_schema else '')}],
                 'options':{'temperature':0,'num_ctx':OLLAMA_NUM_CTX,'num_predict':self.max_tokens}}
        started=time.monotonic();parts=[];size=0;done=False
        try:
            with requests.post(OLLAMA_BASE_URL+'/api/chat',json=payload,stream=True,timeout=(5,180)) as response:
                self.response=response;response.raise_for_status()
                for line in response.iter_lines():
                    if self.cancelled():return {}
                    if time.monotonic()-started>300:raise AmigoServiceError('The local model took too long. Please retry preparation.')
                    if not line:continue
                    packet=json.loads(line)
                    if packet.get('error'):raise AmigoServiceError(str(packet['error']))
                    part=str(packet.get('message',{}).get('content') or '');parts.append(part);size+=len(part)
                    if size>24000:raise ValueError('Generated response exceeded the question limit.')
                    if packet.get('done'):
                        if packet.get('done_reason')=='length':raise ValueError('The model response was incomplete; retry with shorter items.')
                        done=True;break
            if not done:raise ValueError('The model stopped before completing its response.')
            value=json.loads(''.join(parts).rsplit('</think>',1)[-1].strip())
            if not isinstance(value,dict):raise ValueError('The model returned an invalid response object.')
            return value
        finally:self.response=None
