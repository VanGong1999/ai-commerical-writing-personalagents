/** kb-read tool implementations. Admission, role scope and budgets are assembled only in ../tools.js. */
import { Type } from "@sinclair/typebox";
import { api } from "../apiClient.js";

export function createKbReadTools(toolContext) {
  return [

    {
      name: "kb_read",
      label: "KB read doc",
      description: "按明确来源读取知识库原文，位置为从0起的Unicode码点。query可在长文定位命中附近；expectedHash固定原文版本；按nextOffset续读。相同版本已覆盖页返回引用；部分重叠时textSegments仅含新增正文，reusedRanges标明已读区间；正文被压缩时传reread=true。整页有字节预算。sourceScope=documents读上传库，methodology读完整蒸馏ID/path。",
      parameters: Type.Object({
        docId: Type.String(),
        sourceScope: Type.Optional(Type.Union([Type.Literal("methodology"),Type.Literal("documents")])),
        offset: Type.Optional(Type.Integer({minimum:0})),
        limit: Type.Optional(Type.Integer({minimum:1,maximum:12000})),
        query: Type.Optional(Type.String({minLength:1,maxLength:500})),
        expectedHash: Type.Optional(Type.String({pattern:"^[a-f0-9]{64}$"})),
        reread: Type.Optional(Type.Boolean()),
      }),
      async execute(toolCallId,params){
        const id=String(params.docId || '').trim();
        const fail=(error,message)=>({content:[{type:'text',text:JSON.stringify({ok:false,isError:true,error,message,retryable:false,
          next:'核对kb_search返回的完整来源与哈希后定向读取；不要原样重复失败调用。'})}],details:{},isError:true});
        if(!id)return fail('invalid_args','docId required');
        const page={offset:params.offset ?? 0,limit:params.limit ?? 6000,max_bytes:7600,
          ...(params.query!=null?{query:params.query}:{}),...(params.expectedHash!=null?{expected_hash:params.expectedHash}:{})};
        const missing=error=>error?.status===404 || /^404(?:\s|$)/.test(String(error?.message || error));
        const emit=value=>toolContext.pageResult({...value,...(toolContext.knowledge?{authorizationVersion:toolContext.knowledge.version}:{})},toolCallId,params);
        try{
          if(toolContext.knowledge){
            if(!toolContext.knowledge.documentIds.includes(id))throw new Error('文档不在本次授权范围');
            return emit(await api.knowledgePage(toolContext.runId,toolContext.ctx.jobId,id,page.offset,page.limit,toolContext.knowledge.version,page));
          }
          if(params.sourceScope!=='documents'){
            try{return emit({...await api.getKnowledgeDoc(id,page),source:'methodology'});}
            catch(error){
              if(!missing(error))throw error;
              if(params.sourceScope==='methodology')return fail('doc_not_found','所选蒸馏来源不存在，请使用完整ID/path；不会改读上传库。');
            }
          }
          return emit(await api.getKbDocText(id,page));
        }catch(error){
          if(['kb_content_changed','kb_source_ambiguous'].includes(error?.code))return fail(error.code,error.message);
          if(!missing(error))throw error;
          return fail('doc_not_found',`所选来源中找不到文档 ${id}，请使用kb_search返回的完整ID/path。`);
        }
      },
    }
  ];
}
