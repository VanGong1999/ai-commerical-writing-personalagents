"""Canonical source selection and bounded, versioned Unicode KB text pages."""
import hashlib,json,re
from fastapi import HTTPException


def resolve_knowledge_article(articles,key):
    key=str(key or '').strip().lstrip('/')
    if not key or '\\' in key or any(p in {'.','..'} for p in key.split('/')):
        raise HTTPException(400,{'code':'invalid_knowledge_source','message':'请使用检索返回的完整ID或相对路径'})
    matches=[a for a in articles if key in {str(a.get('id') or ''),str(a.get('path') or '').lstrip('/')}]
    if len(matches)>1:raise HTTPException(409,{'code':'kb_source_ambiguous','message':'知识库来源ID或路径不唯一，请核对索引'})
    if not matches:raise HTTPException(404,'knowledge doc not found; use the complete source ID or path')
    return dict(matches[0])


def kb_text_page(text,*,source,identity,title='',offset=0,limit=6000,query=None,expected_hash=None,max_bytes=8192,metadata=None):
    version=hashlib.sha256(text.encode('utf-8')).hexdigest()
    if isinstance(expected_hash,str) and version!=expected_hash:
        raise HTTPException(409,{'code':'kb_content_changed','message':'原文版本已变化，请刷新来源后使用新哈希读取'})
    start=min(len(text),max(0,int(offset) if type(offset) is int else 0))
    count=min(12000,max(1,limit if type(limit) is int else 6000))
    budget=min(8192,max(1024,max_bytes if type(max_bytes) is int else 8192))
    meta={**(metadata or {}),'source':source,'sourceId':source+':'+str(identity),'contentHash':version,
          'offsetUnit':'unicode_codepoint','title':str(title or '')[:240],'totalChars':len(text)}
    if len(str(title or ''))>240:meta['titleTruncated']=True
    if isinstance(query,str) and query:
        meta.update(query=query,searchedStartOffset=start)
        hit=re.search(re.escape(query),text[start:],flags=re.IGNORECASE)
        if not hit:
            value={**meta,'text':'','offset':start,'endCharOffset':start,'nextOffset':None,'truncated':False,'matched':False}
            if _size(value)>budget:raise HTTPException(422,'KB source metadata exceeds read budget; narrow the query')
            return value
        pos=start+hit.start();meta.update(matched=True,matchOffset=pos,nextSearchOffset=start+hit.end())
        start=max(start,pos-80)
    end=min(len(text),start+count)
    def build(stop):
        return {**meta,'text':text[start:stop],'offset':start,'endCharOffset':stop,
                'nextOffset':stop if stop<len(text) else None,'truncated':stop<len(text),
                'readComplete':start==0 and stop==len(text),
                'truncationReason':('byte_budget' if stop<end else 'character_limit') if stop<len(text) else None}
    if _size(build(start))>budget:raise HTTPException(422,'KB source metadata exceeds read budget; narrow the query')
    low,high=start,end
    while low<high:
        middle=(low+high+1)//2
        if _size(build(middle))<=budget:low=middle
        else:high=middle-1
    if low==start and end>start:raise HTTPException(422,'KB read budget cannot fit source text')
    return build(low)


def _size(value):
    return len(json.dumps(value,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode('utf-8'))
