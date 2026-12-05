/** artifact-list tool implementations. Admission, role scope and budgets are assembled only in ../tools.js. */
import { Type } from "@sinclair/typebox";
import { api } from "../apiClient.js";
import { artifactTextSource, artifactTextHash, boundedArtifactPacket, reuseArtifactPacket } from '../artifactReadPages.js';
import { artifactBodyPage, artifactReceipt, boundedInteger } from '../writingToolSupport.js';

export function createArtifactListTools(toolContext) {
  return [

    {
      name: "artifact_list",
      label: "List artifacts",
      description: toolContext.knowledge ? "空参数核对本次知识报告的 ID、版本和状态。传 full=true 阅读本次报告，按 bodyOffset 翻页。" :
        "List project generated artifacts/产物 with metadata pagination (default 40). Read one exact artifact with artifactId + full=true; full pages default 3, maximum 10. Locate a literal phrase with query; copy matches[].readHint to read that exact artifact/version/field. Continue using bodyCoverage.<field>.readHint; expectedVersion rejects changed manuscripts. bodyField selects markdown or json. Bodies use UTF-16 bodyOffset/bodyLimit (default 4000, maximum 8000); the complete response is capped at 8192 UTF-8 bytes, so pages and counts may shrink. Use actual cursors. Repeated text may be references or textSegments; reread=true restores full text. Oversized metadata returns an error. Explicit coverage accompanies each field. Oversized JSON is bodyJsonText, not a complete JSON object. Distinct from memory_search.",
      parameters: toolContext.knowledge ? Type.Object({
        full:Type.Optional(Type.Boolean()), bodyOffset:Type.Optional(Type.Integer({minimum:0})),
        artifactId:Type.Optional(Type.String()), expectedVersion:Type.Optional(Type.Integer({minimum:1})),
        reread:Type.Optional(Type.Boolean()), offset:Type.Optional(Type.Integer({minimum:0})), limit:Type.Optional(Type.Integer({minimum:1})),
        bodyLimit:Type.Optional(Type.Integer({minimum:100,maximum:8000})),
        bodyField:Type.Optional(Type.Union([Type.Literal("markdown"),Type.Literal("json")])),
      }, {additionalProperties:false}) : Type.Object({
        type: Type.Optional(Type.String()),
        artifactId: Type.Optional(Type.String()),
        expectedVersion: Type.Optional(Type.Integer({minimum:1})),
        reread: Type.Optional(Type.Boolean()),
        query: Type.Optional(Type.String({minLength:1,maxLength:256})),
        bodyField: Type.Optional(Type.Union([Type.Literal("markdown"),Type.Literal("json")])),
        full: Type.Optional(Type.Boolean()),
        offset: Type.Optional(Type.Integer({ minimum: 0 })),
        limit: Type.Optional(Type.Integer({ minimum: 1 })),
        bodyOffset: Type.Optional(Type.Integer({ minimum: 0 })),
        bodyLimit: Type.Optional(Type.Integer({ minimum: 100, maximum: 8000 })),
      }),
      async execute(_toolCallId, params) {
        const error = (code,extra={}) => {
          let packet={ok:false,error:code,...extra};
          if(Buffer.byteLength(JSON.stringify(packet),'utf8')>8192)packet={ok:false,error:code,
            next:'参数或元数据过长；用目录中的精确稿件 ID 和当前版本重新定向读取。'};
          return {content:[{type:"text",text:JSON.stringify(packet)}],details:{},isError:true};
        };
        if (params.expectedVersion !== undefined && !params.artifactId)
          return error('artifact_identity_required',{next:'版本锁定需指定 artifactId；先列目录确认稿件 ID。'});
        if (params.expectedVersion !== undefined && (!Number.isSafeInteger(params.expectedVersion) || params.expectedVersion < 1))
          return error('invalid_artifact_version');
        if (params.bodyField !== undefined && !['markdown','json'].includes(params.bodyField))
          return error('invalid_artifact_field');
        if (params.query !== undefined && (typeof params.query !== 'string' || !params.query.trim() || params.query.length>256))
          return error('invalid_artifact_query',{next:'使用 1–256 个 UTF-16 单元的非空原文短语定位。'});
        if (toolContext.knowledge && !params.full) {
          const result = await api.knowledgeOutputs(toolContext.runId, toolContext.ctx.jobId, toolContext.knowledge.version);
          if (!Array.isArray(result?.artifacts)) throw new Error("本次报告写入结果暂不可读");
          const filtered=params.artifactId?result.artifacts.filter(row=>row.id===params.artifactId):result.artifacts;
          if(params.expectedVersion!==undefined){
            if(!filtered.length)return error('artifact_not_found',{artifactId:params.artifactId});
            if(filtered[0].version!==params.expectedVersion)return error('artifact_version_conflict',{
              artifactId:filtered[0].id,expectedVersion:params.expectedVersion,currentVersion:filtered[0].version,
              next:'报告已改版；核对当前版本后重新读取。'});
          }
          const offset=boundedInteger(params.offset,0,Number.MAX_SAFE_INTEGER),limit=boundedInteger(params.limit,40,100,1);
          const packet=boundedArtifactPacket(take=>({...result,artifacts:filtered.slice(offset,offset+take),
            offset,returnedCount:filtered.slice(offset,offset+take).length,
            hasMore:offset+take<filtered.length,nextOffset:offset+take<filtered.length?offset+take:null}),limit,2,{hasBodies:false});
          return {content:[{type:"text",text:JSON.stringify(packet)}],details:{},...(packet.error?{isError:true}:{})};
        }
        const rows = toolContext.knowledge ? (await toolContext.reportRows()).filter(row => row.bodyJson?.agentId === toolContext.parentAgentId &&
          row.bodyJson?.roleVersion === toolContext.knowledge.version) : await api.listArtifacts(toolContext.projectId, params.type);
        const sorted = [...(rows || [])].sort((a, b) =>
          String(b.updatedAt || "").localeCompare(String(a.updatedAt || "")),
        );
        const filtered = params.artifactId ? sorted.filter(row => row.id === params.artifactId) : sorted;
        if (params.expectedVersion !== undefined) {
          const current=filtered[0];
          if (!current) return error('artifact_not_found',{artifactId:params.artifactId});
          if (current.version!==params.expectedVersion) return error('artifact_version_conflict',{
            artifactId:current.id,expectedVersion:params.expectedVersion,currentVersion:current.version,
            next:'稿件已改版，丢弃旧位置；用 artifact_list 指定 artifactId 和 query 重新定位当前版本。'});
        }
        const offset = boundedInteger(params.offset, 0, Number.MAX_SAFE_INTEGER);
        const limit = boundedInteger(params.limit, params.full || params.query ? 3 : 40, params.full || params.query ? 10 : 100, 1);
        const bodyOffset = boundedInteger(params.bodyOffset, 0, Number.MAX_SAFE_INTEGER);
        const bodyLimit = boundedInteger(params.bodyLimit, 4000, 8000, 100);
        const snapshots=new Map();
        const snapshot=row=>{
          if(!snapshots.has(row)){
            const texts={markdown:String(row.bodyMarkdown || ''),json:JSON.stringify(row.bodyJson ?? null)};
            snapshots.set(row,{texts,receipt:artifactReceipt(row,texts)});
          }
          return snapshots.get(row);
        };
        const hashes=new Map();
        const hash=(row,field,text)=>{
          const key=JSON.stringify([row.id,row.version,field]);
          if(!hashes.has(key))hashes.set(key,artifactTextHash(text));
          return hashes.get(key);
        };
        const build=(take,fittedBodyLimit)=>{
        let remainingMatches=5;
        const out = filtered.slice(offset, offset + take).map(row => {
          const {receipt,texts}=snapshot(row);
          const readHint=(field,position)=>({artifactId:row.id,expectedVersion:row.version,full:true,
            bodyField:field,bodyOffset:position,bodyLimit:Math.max(100,fittedBodyLimit)});
          if (params.query !== undefined) {
            const matches=[],nextMatchHints=[];
            let hasMoreMatches=false;
            const fields=params.bodyField?[params.bodyField]:['markdown','json'];
            for(const field of fields){
              const text=texts[field];
              let position=text.indexOf(params.query,bodyOffset);
              while(position>=0 && remainingMatches>0){
                matches.push({field,offset:position,endOffset:position+params.query.length,offsetUnit:'UTF-16',
                  readHint:{...readHint(field,Math.max(0,position-80)),bodyLimit:Math.max(bodyLimit,params.query.length+82)}});
                remainingMatches-=1;
                position=text.indexOf(params.query,position+params.query.length);
              }
              if(position>=0){
                hasMoreMatches=true;
                nextMatchHints.push({artifactId:row.id,expectedVersion:row.version,query:params.query,
                  bodyField:field,bodyOffset:position,bodyLimit});
              }
            }
            return {...receipt,matches,hasMoreMatches,nextMatchHints};
          }
          if (!params.full) return receipt;
          const markdown = artifactBodyPage(texts.markdown, bodyOffset, fittedBodyLimit);
          const json = artifactBodyPage(texts.json, bodyOffset, fittedBodyLimit);
          const coverage=(field,page)=>({...page.coverage,sourceId:artifactTextSource(toolContext.readScope,row,field),
            contentHash:hash(row,field,texts[field]),
            ...(toolContext.knowledge?{authorizationVersion:toolContext.knowledge.version}:{}),
            ...(page.coverage.hasMore?{readHint:readHint(field,page.coverage.nextOffset)}:{})});
          return { ...receipt,
            ...(params.bodyField!=='json'?{bodyMarkdown:markdown.text}:{}),
            ...(params.bodyField!=='markdown'?(json.coverage.truncated ? { bodyJsonText: json.text } : { bodyJson: row.bodyJson ?? null }):{}),
            bodyCoverage: {
              ...(params.bodyField!=='json'?{markdown:coverage('markdown',markdown)}:{}),
              ...(params.bodyField!=='markdown'?{json:coverage('json',json)}:{}),
            },
          };
        });
        const hasMore = offset + out.length < filtered.length;
        return {count:filtered.length,totalCount:sorted.length,offset,limit:take,
          returnedCount:out.length,hasMore,nextOffset:hasMore?offset+out.length:null,
          ...(params.full?{bodyOffset,bodyLimit:fittedBodyLimit}:{}),artifacts:out,
          hint:'复制含 artifactId/bodyOffset 的命中或 bodyCoverage 中的 readHint 按相同版本续读；正文缺失时复制原参数并加 reread=true。bodyJsonText 是片段，不能当完整对象写回。'};
        };
        const fitted=boundedArtifactPacket(build,limit,bodyLimit,{hasBodies:!!params.full && params.query===undefined});
        const packet=reuseArtifactPacket(fitted,toolContext.pageCache,_toolCallId,params);
        return {content:[{type:"text",text:JSON.stringify(packet)}],details:{},...(packet.error?{isError:true}:{})};
      },
    }
  ];
}
