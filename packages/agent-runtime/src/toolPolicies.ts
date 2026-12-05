import {readFileSync} from 'node:fs';

export type ToolEffect = 'none'|'artifact_write'|'memory_write'|'job_enqueue'|'external_api';
export type ToolPolicy = {risk:'read'|'write'|'meta';effect:ToolEffect;actionField?:string;
  readActions?:string[];validActions?:string[];entriesField?:string;nonemptyEntriesAction?:string;defaultAction?:string};
const manifest=JSON.parse(readFileSync(new URL('../tool-policies.json',import.meta.url),'utf8')) as
  {version:number;unknownEffect:ToolEffect;tools:Record<string,ToolPolicy>};
if (manifest.version!==1 || manifest.unknownEffect!=='artifact_write' || !manifest.tools) throw new Error('Invalid tool policy manifest');
for (const [name,policy] of Object.entries(manifest.tools)) {
  if (!/^[a-z][a-z0-9_]*$/.test(name) || !['read','write','meta'].includes(policy.risk) ||
      !['none','artifact_write','memory_write','job_enqueue','external_api'].includes(policy.effect)) throw new Error('Invalid tool policy: '+name);
}
export function toolPolicy(name:string):ToolPolicy|undefined {
  const canonical=String(name || '').trim().replace(/\./g,'_').toLowerCase();
  return Object.hasOwn(manifest.tools,canonical) ? manifest.tools[canonical] : undefined;
}
export function toolPolicyAction(name:string,args?:Record<string,unknown>) {
  const p=toolPolicy(name);
  if (!p?.actionField || !args || typeof args!=='object' || Array.isArray(args)) return undefined;
  const entries=p.entriesField ? args[p.entriesField] : undefined;
  if (entries!==undefined && !Array.isArray(entries)) return undefined;
  const action=args[p.actionField]===undefined ? (Array.isArray(entries) && entries.length ? p.nonemptyEntriesAction : p.defaultAction) : args[p.actionField];
  return typeof action==='string' && p.validActions?.includes(action) ? action : undefined;
}
export function declaredToolEffect(name:string,args?:Record<string,unknown>):ToolEffect {
  const p=toolPolicy(name);
  if (!p) return manifest.unknownEffect;
  if (p.actionField) {
    const action=toolPolicyAction(name,args);
    return action && p.readActions?.includes(action) ? 'none' : p.effect;
  }
  return p.effect;
}

export function readonlyToolNames():string[] {
  return Object.entries(manifest.tools).filter(([,policy])=>policy.effect==='none' || policy.readActions?.length).map(([name])=>name);
}
