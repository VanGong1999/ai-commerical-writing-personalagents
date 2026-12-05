/** Conflict text is a preview unless the server explicitly proves complete coverage. */
export function conflictReadEvidence(detail) {
  const raw=String(detail.current_content ?? detail.currentContent ?? '');
  let text='',bytes=0,chars=0;
  for(const point of raw){
    const size=Buffer.byteLength(JSON.stringify(point))-2;
    if(bytes+size>4096)break;
    text+=point;bytes+=size;chars++;
  }
  const complete=(detail.current_content_truncated ?? detail.currentContentTruncated)===false && text===raw;
  const contentHash=detail.current_content_hash ?? detail.currentContentHash ?? null;
  const totalChars=detail.current_total_chars ?? detail.currentTotalChars ?? null;
  return {
    currentContentComplete:complete,
    ...(complete ? {currentContent:text} : {}),
    currentPreview:{...(complete ? {} : {content:text}),contentHash,charOffset:0,endCharOffset:chars,totalChars,
      nextCharOffset:complete ? null : chars,offsetUnit:'unicode_codepoint',truncated:!complete},
    next:'预览不代表全文。先 memory_get/bible_read 按 query 定位并核对 contentHash；局部修改优先 memory_merge(old,new,expectedHash)。不得自动采用新 hash 重试旧全文。',
  };
}

/** Keep internal write evidence intact while omitting redundant prose from model history. */
export function memoryWriteReceipt(result) {
  if(!result?.row || typeof result.row!=='object')return result;
  const {content,...row}=result.row;
  return {...result,row,...(typeof content==='string'?{contentOmitted:true}:{})};
}
