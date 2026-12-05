export type MemorySource = {path:string;hash:string|null;content:string};
export type MemoryDraft = {path:string;base:MemorySource;content:string;latest:MemorySource|null};
export type MemorySave = {path:string;content:string;expectedHash:string|null};
type Storage = {getItem(key:string):string|null;setItem(key:string,value:string):void;removeItem(key:string):void};
const key=(tab:string,path:string)=>JSON.stringify(['memory-draft',1,tab,path]);
const equal=(a:MemorySource,b:MemorySource)=>a.path===b.path&&a.hash===b.hash&&a.content===b.content;
export const dirtyMemory=(draft:MemoryDraft)=>draft.content!==draft.base.content;

export function observeMemory(state:MemoryDraft|null,source:MemorySource):MemoryDraft {
 const next={path:source.path,hash:source.hash??null,content:source.content??''};
 if(!state||state.path!==next.path)return{path:next.path,base:next,content:next.content,latest:null};
 if(state.content===next.content||!dirtyMemory(state))return{path:next.path,base:next,content:next.content,latest:null};
 return{...state,latest:equal(state.base,next)?null:next};
}
export function editMemory(state:MemoryDraft,content:string):MemoryDraft{return{...state,content};}
export function finishMemorySave(state:MemoryDraft|null,submitted:MemorySave,row:MemorySource):MemoryDraft|null {
 if(!state||state.path!==submitted.path||row.path!==submitted.path)return state;
 return{...state,base:{path:row.path,hash:row.hash,content:row.content},
  latest:state.latest&&state.latest.hash!==submitted.expectedHash&&!equal(state.latest,row)?state.latest:null};
}
export function loadMemoryDraft(storage:Pick<Storage,'getItem'>,tab:string,path:string):MemoryDraft|null {
 try {
  const value=JSON.parse(storage.getItem(key(tab,path))||'null');
  if(value?.path!==path||value?.base?.path!==path||typeof value.content!=='string'||typeof value.base.content!=='string'||
   !(value.base.hash===null||typeof value.base.hash==='string'))return null;
  return{path,content:value.content,base:value.base,latest:null};
 }catch{return null;}
}
export function storeMemoryDraft(storage:Storage,tab:string,state:MemoryDraft,options:{onlyClearContent?:string}={}):boolean {
 try {
  if(dirtyMemory(state))storage.setItem(key(tab,state.path),JSON.stringify({path:state.path,base:state.base,content:state.content}));
  else {
   const old=loadMemoryDraft(storage,tab,state.path);
   if(options.onlyClearContent===undefined||!old||old.content===options.onlyClearContent)storage.removeItem(key(tab,state.path));
  }
  return true;
 }catch{return false;}
}
