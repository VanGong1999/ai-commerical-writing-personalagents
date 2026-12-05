type TabStorage={getItem(key:string):string|null;setItem(key:string,value:string):void};
type TabLocks={request(name:string,options:{ifAvailable:true},callback:(lock:unknown|null)=>Promise<never>|null):Promise<unknown>};

/** A cloned sessionStorage ID is a candidate, never proof of tab ownership. */
export function claimMemoryTab(storage:TabStorage,locks:TabLocks,random:()=>string):Promise<string|null>{
 return new Promise(resolve=>{
  try{
   const candidate=storage.getItem('memory-editor-tab')||random();
   const claim=(id:string)=>{
    locks.request('memory-editor-owner:'+id,{ifAvailable:true},lock=>{
     if(!lock){claim(random());return null;}
     try{storage.setItem('memory-editor-tab',id);resolve(id);}catch{resolve(null);}
     // The browser releases the lock on document destruction. Holding it for the
     // document also survives React StrictMode remounts and SPA route changes.
     return new Promise<never>(()=>{});
    }).catch(()=>resolve(null));
   };
   claim(candidate);
  }catch{resolve(null);}
 });
}
let owner:Promise<string|null>|undefined;
export function documentMemoryTab(){
 if(!owner){
  try{owner=navigator.locks?claimMemoryTab(sessionStorage,navigator.locks,()=>crypto.randomUUID()):Promise.resolve(null);}
  catch{owner=Promise.resolve(null);}
 }
 return owner;
}
