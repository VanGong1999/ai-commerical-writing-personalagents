"""One embedding recipe for index/query, with explicit lexical degradation."""
from dataclasses import dataclass
import hashlib
import json
import logging
import math
import re
from app import llm_service
from app.job_worker_lease import WorkerLeaseLost
from app.kb_work_scope import KbSourceRevoked
from llm_gateway.embedding import parse_embedding_response, EmbeddingResponseError

logger=logging.getLogger(__name__)


class EmbeddingPolicyError(ValueError):
    def __init__(self,code,message):
        super().__init__(message);self.code=code


@dataclass(frozen=True)
class EmbeddingBatch:
    vectors:list[list[float]]
    space_id:str
    dimension:int
    mode:str
    degraded:bool=False
    reason:str|None=None

    def receipt(self):
        return {'spaceId':self.space_id,'dimension':self.dimension,'mode':self.mode,
                'semantic':self.mode=='remote','degraded':self.degraded,
                **({'reason':self.reason} if self.reason else {})}


def local_hash(texts,dim=64):
    vectors=[]
    for text in texts:
        vector=[0.0]*dim
        for token in re.findall(r'[\w\u4e00-\u9fff]+',(text or '').lower()):
            vector[int(hashlib.md5(token.encode()).hexdigest(),16)%dim]+=1
        norm=math.sqrt(sum(x*x for x in vector)) or 1
        vectors.append([x/norm for x in vector])
    return vectors


def collection_name(base,space_id):
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]{0,199}',base):
        raise ValueError('Invalid vector collection namespace')
    return base+'__'+hashlib.sha256(space_id.encode()).hexdigest()[:16]


def clip_utf8(text,budget):
    return str(text or '').encode('utf-8')[:budget].decode('utf-8','ignore')


async def embed_texts(texts, *, guard=None):
    if guard:guard()
    gateway=llm_service.get_gateway()
    base=gateway.settings.embedding_base_url.strip().rstrip('/')
    model=gateway.settings.embedding_model.strip()
    reason=None;degraded=False
    if base and model and texts:
        try:
            vectors=[];batch=[];size=0
            async def send():
                if guard:guard()
                vectors.extend(await gateway.embed(batch))
                if guard:guard()
            for text in texts:
                if len(text)>32000:
                    raise EmbeddingPolicyError('embedding_input_budget_exceeded','Embedding source exceeds bounded input batch')
                if batch and (len(batch)>=32 or size+len(text)>32000):
                    await send();batch=[];size=0
                batch.append(text);size+=len(text)
            if batch:await send()
            vectors=parse_embedding_response({'data':[{'index':i,'embedding':v} for i,v in enumerate(vectors)]},len(texts))
            dimension=len(vectors[0])
            if dimension<8:raise EmbeddingPolicyError('embedding_dimension_unsupported','Embedding dimension below supported index minimum')
            normalized=[]
            for vector in vectors:
                scale=max(abs(value) for value in vector)
                if not scale:raise EmbeddingResponseError('Embedding has no usable direction')
                scaled=[value/scale for value in vector]
                norm=math.sqrt(sum(value*value for value in scaled))
                normalized.append([value/norm for value in scaled])
            vectors=normalized
            identity=json.dumps(['remote-l2-v1',base,model,dimension],ensure_ascii=False,separators=(',',':'))
            return EmbeddingBatch(vectors,'remote_'+hashlib.sha256(identity.encode()).hexdigest(),dimension,'remote')
        except (WorkerLeaseLost,KbSourceRevoked):
            raise
        except Exception as exc:
            reason=getattr(exc,'code','embedding_unavailable')
            if not isinstance(reason,str) or not re.fullmatch('[a-z_]{1,64}',reason):reason='embedding_unavailable'
            degraded=True
            logger.warning('Remote embedding unavailable (%s); using explicitly lexical hash space',reason)
    else:reason='embedding_not_configured' if not base or not model else 'empty_batch'
    return EmbeddingBatch(local_hash(texts),'local_hash_v1_64',64,'local_hash',degraded,reason)
