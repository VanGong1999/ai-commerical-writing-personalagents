import {documentMemoryTab} from './memoryTab';
import {useCallback,useEffect,useRef,useState} from 'react';
import {dirtyMemory,editMemory,finishMemorySave,loadMemoryDraft,observeMemory,storeMemoryDraft,type MemoryDraft,type MemorySave,type MemorySource} from './memoryDraft';

export function useMemoryDraft(){
 const [state,setState]=useState<MemoryDraft|null>(null);
 const [backedUp,setBackedUp]=useState(true);
 const [hasUnbackedDrafts,setHasUnbackedDrafts]=useState(false);
 const failedBackups=useRef(new Set<string>());
 const ref=useRef<MemoryDraft|null>(null);
 const drafts=useRef(new Map<string,MemoryDraft>());
 const [tab,setTab]=useState<string|null>(null);
 const [initialized,setInitialized]=useState(false);
 useEffect(()=>{
  let mounted=true;
  documentMemoryTab().then(id=>{if(mounted){setTab(id);setInitialized(true);}});
  return()=>{mounted=false;};
 },[]);
 const persist=useCallback((next:MemoryDraft)=>{
  let ok=false;
  try{ok=!!tab&&storeMemoryDraft(localStorage,tab,next);}catch{/* unavailable */}
  if(dirtyMemory(next)&&!ok)failedBackups.current.add(next.path);else failedBackups.current.delete(next.path);
  setHasUnbackedDrafts(failedBackups.current.size>0);
  return ok;
 },[tab]);
 const update=useCallback((change:(current:MemoryDraft|null)=>MemoryDraft|null)=>{
  const next=change(ref.current);ref.current=next;setState(next);
  if(next){if(dirtyMemory(next)||next.latest)drafts.current.set(next.path,next);else drafts.current.delete(next.path);}
  if(next)setBackedUp(persist(next));
 },[persist]);
 const receive=useCallback((source:MemorySource)=>{if(!initialized)return;update(current=>{
  let draft=current?.path===source.path?current:drafts.current.get(source.path)??null;
  if(!draft&&tab){try{draft=loadMemoryDraft(localStorage,tab,source.path);}catch{/* unavailable */}}
  return observeMemory(draft,source);
 });},[update,tab,initialized]);
 const edit=useCallback((content:string)=>update(current=>current?editMemory(current,content):null),[update]);
 const finish=useCallback((submitted:MemorySave,row:MemorySource)=>{
  // A save may finish after the author switched to another file. Clear only the
  // exact submitted draft; never remove newer typing in that file or another tab.
  if(ref.current?.path!==submitted.path){
   const cached=drafts.current.get(submitted.path);
   if(cached){
    const next=finishMemorySave(cached,submitted,row)!;
    if(dirtyMemory(next)||next.latest)drafts.current.set(next.path,next);else drafts.current.delete(next.path);
    persist(next);
   }else if(tab){
    try{storeMemoryDraft(localStorage,tab,observeMemory(null,row),{onlyClearContent:submitted.content});}catch{/* current page retained */}
   }
  }
  update(current=>finishMemorySave(current,submitted,row));
 },[tab,update,persist]);
 const discard=useCallback((source:MemorySource)=>{
  const previous=ref.current;
  if(previous?.path===source.path&&tab){
   try{storeMemoryDraft(localStorage,tab,observeMemory(null,source),{onlyClearContent:previous.content});}catch{/* status handled by update */}
  }
  update(()=>observeMemory(null,source));
 },[tab,update]);
 return{state,backedUp,hasUnbackedDrafts,receive,edit,finish,discard,dirty:!!state&&dirtyMemory(state)};
}
