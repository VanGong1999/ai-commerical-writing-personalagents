import type { ManuscriptsApi } from "../contracts/manuscripts.ts";
import { http } from "../transport.ts";

export const manuscriptsApi: ManuscriptsApi = {
  createManuscriptImport: (file,encoding,splitMode)=>{
    const form=new FormData();form.append("file",file);form.append("encoding",encoding);form.append("split_mode",splitMode);
    return http("/manuscript-imports",{method:"POST",body:form});
  },
  getManuscriptImport:(id)=>http(`/manuscript-imports/${encodeURIComponent(id)}`),
  listManuscriptImports:()=>http("/manuscript-imports"),
  previewManuscriptImport:(id,input)=>http(`/manuscript-imports/${encodeURIComponent(id)}/preview`,{method:"POST",body:JSON.stringify(input)}),
  commitManuscriptImport:(id,input)=>http(`/manuscript-imports/${encodeURIComponent(id)}/commit`,{method:"POST",body:JSON.stringify(input)}),
  getImportSection:(id,sectionId,offset=0)=>http(`/manuscript-imports/${encodeURIComponent(id)}/sections/${encodeURIComponent(sectionId)}?offset=${offset}`),
  deleteManuscriptImportSource:(id)=>http(`/manuscript-imports/${encodeURIComponent(id)}/source`,{method:"DELETE"}),
  discardManuscriptImport:(id)=>http(`/manuscript-imports/${encodeURIComponent(id)}`,{method:"DELETE"}),
};
