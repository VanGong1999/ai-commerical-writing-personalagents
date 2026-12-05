"""Author-reviewed import plans; source and version writes commit as one unit."""
import hashlib,json,re
from datetime import timezone
from fastapi import HTTPException
from sqlalchemy import update,delete
from sqlalchemy.orm import defer
from sqlalchemy.exc import IntegrityError
from sqlmodel import select
from .models import ManuscriptImport,Project,Artifact,ActivityLog,ProjectStageEvent,utcnow
from .seed import DEMO_USER
from .manuscript_import_parse import parse_source
from .project_lifecycle import guard_project_write

FORMATS={'manju','duanju','short_novel','male_long','female_long','ip_adapt'}


def digest(value):return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def text_hash(value):return hashlib.sha256(value.encode()).hexdigest()
def iso_timestamp(value):return (value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)).isoformat()
def fail(code,status=409):raise HTTPException(status,detail={'code':code,'message':code})


def owned(session,identity,*,expired=False):
    row=session.exec(select(ManuscriptImport).options(defer(ManuscriptImport.raw_source),defer(ManuscriptImport.source_text)).where(
        ManuscriptImport.id==identity,ManuscriptImport.user_id==DEMO_USER).execution_options(populate_existing=True)).first()
    if row is None:fail('import_not_found',404)
    if not expired and row.status!='committed' and row.expires_at.replace(tzinfo=None)<utcnow().replace(tzinfo=None):fail('import_draft_expired',410)
    return row


def create_draft(session,filename,raw,encoding,split_mode):
    parsed=parse_source(filename,raw,encoding,split_mode)
    sections=[{**section,'preview':parsed['text'][section['start']:min(section['end'],section['start']+140)]} for section in parsed['sections']]
    row=ManuscriptImport(user_id=DEMO_USER,filename=parsed['filename'],encoding=parsed['encoding'],split_mode=split_mode,
        source_hash=parsed['sourceHash'],text_hash=parsed['textHash'],raw_source=raw,source_text=parsed['text'],
        sections_json=sections,warnings_json=parsed['warnings'])
    session.add(row);session.commit();return draft_out(row)


def draft_out(row):
    return {'id':row.id,'filename':row.filename,'encoding':row.encoding,'splitMode':row.split_mode,'sourceHash':row.source_hash,
        'textHash':row.text_hash,'status':row.status,'revision':row.revision,'sections':row.sections_json,
        'warnings':row.warnings_json,'sourceDeleted':row.source_deleted,'plan':row.preview_json,'result':row.result_json,
        'createdAt':iso_timestamp(row.created_at),'expiresAt':iso_timestamp(row.expires_at)}


def project_owned(session,identity,*,lock=False):
    row=session.exec(select(Project).where(Project.id==identity,Project.user_id==DEMO_USER,Project.deleted_at.is_(None))
        .execution_options(populate_existing=True)).first()
    if row is None:fail('import_project_unavailable',404)
    if lock:
        guard_project_write(session,row.id);session.refresh(row)
        if row.user_id!=DEMO_USER or row.deleted_at is not None:fail('import_project_unavailable')
    return row


def _unit(values):
    value=next((v for v in values[:4] if v is not None),None)
    try:
        number=float(value)
        if number.is_integer() and 0<number<=1000000:return int(number)
    except (TypeError,ValueError,OverflowError):pass
    match=re.match(r'^\s*(\d+)',str(values[4] or ''))
    return int(match[1]) if match else None


def targets(session,project_id,format,numbers,sections=None,source_hash=None):
    kind='scene' if format=='duanju' else 'manuscript';grouped={};sections=sections or []
    selected={section['sectionId']:section for section in sections if section.get('enabled',True)}
    hashes={}
    for identity,section in selected.items():hashes.setdefault(section['bodyHash'],[]).append(identity)
    origins={}
    if selected and source_hash:
        receipts=session.exec(select(ManuscriptImport.result_json).where(ManuscriptImport.project_id==project_id,
            ManuscriptImport.user_id==DEMO_USER,ManuscriptImport.source_hash==source_hash,ManuscriptImport.status=='committed'))
        for receipt in receipts:
            for entry in (receipt or {}).get('rows',[]):
                if entry.get('action') in {'create','replace','copy'} and entry.get('sectionId') in selected and entry.get('artifactId'):
                    origins.setdefault(entry['artifactId'],set()).add(entry['sectionId'])
    columns=[Artifact.id,Artifact.title,Artifact.version,Artifact.status,*[Artifact.body_json[key].as_string() for key in
        ['episodeNo','episode_no','chapterNo','chapter_no','scene_header']],Artifact.body_json['importSource']['sectionHash'].as_string()]
    rows=session.exec(select(*columns).where(Artifact.project_id==project_id,Artifact.type==kind,Artifact.deleted_at.is_(None)).order_by(Artifact.id))
    chosen=[]
    for row in rows:
        number=_unit(row[4:9]);related=set(origins.get(row[0],set()))
        if isinstance(row[9],str):related.update(hashes.get(row[9],[]))
        if number in numbers or related:chosen.append((row,number,related))
    if not chosen:return grouped
    ids=[row[0] for row,_,_ in chosen]
    bodies={row[0]:row[1:] for row in session.exec(select(Artifact.id,Artifact.body_markdown,
        Artifact.body_json['script_body'].as_string(),Artifact.body_json['importSource']).where(Artifact.id.in_(ids)))}
    for row,number,related in chosen:
        markdown,script,source=bodies[row[0]];body=script if kind=='scene' else markdown
        target={'id':row[0],'title':row[1],'number':number,'version':row[2],'status':row[3],
            'bodyHash':text_hash(body if isinstance(body,str) else ''),'preview':body[:100] if isinstance(body,str) else '',
            'importSource':source if isinstance(source,dict) else {},'originSections':sorted(origins.get(row[0],set()))}
        grouped.setdefault(number,[]).append(target)
        for identity in related:grouped.setdefault(('origin',identity),[]).append(target)
    return grouped


def section_targets(existing,section):
    rows=[*existing.get(section['number'],[]),*existing.get(('origin',section['sectionId']),[])]
    return list({row['id']:row for row in rows}.values())


def preview(session,row,config):
    if row.status!='pending':fail('import_already_committed')
    if config['expectedRevision']!=row.revision:fail('import_preview_changed')
    title=config['title'].strip()
    if not title:fail('import_title_required',422)
    project=project_owned(session,config['projectId']) if config.get('projectId') else None
    if project and project.format!=config['format']:fail('import_format_mismatch',422)
    overrides={}
    for mapping in config.get('mappings',[]):
        if mapping['sectionId'] in overrides:fail('duplicate_import_section',422)
        overrides[mapping['sectionId']]=mapping
    known={section['sectionId'] for section in row.sections_json}
    if set(overrides)-known:fail('unknown_import_section',422)
    chosen=[];numbers=set()
    for section in row.sections_json:
        mapping=overrides.get(section['sectionId'],{})
        number=mapping.get('number',section['number']);name=mapping.get('title',section['title']).strip();enabled=mapping.get('enabled',True)
        if not name:fail('import_title_required',422)
        if enabled and number in numbers:fail('duplicate_import_number',422)
        if enabled:numbers.add(number)
        chosen.append({**section,'number':number,'title':name,'enabled':enabled})
    if not numbers:fail('no_import_sections_selected',422)
    existing=targets(session,project.id,config['format'],numbers,chosen,row.source_hash) if project else {}
    for section in chosen:
        found=section_targets(existing,section) if section['enabled'] else []
        section['targets']=[{k:v for k,v in target.items() if k!='importSource'}|{'sameBody':target['bodyHash']==section['bodyHash'],'sameOrigin':section['sectionId'] in target['originSections']} for target in found]
        section['defaultAction']='skip' if found or not section['enabled'] else 'create'
    plan={'projectId':project.id if project else None,'format':config['format'],'title':title,'revision':row.revision+1,'sections':chosen}
    plan['planHash']=digest({'draftId':row.id,'sourceHash':row.source_hash,'textHash':row.text_hash,**plan})
    changed=session.execute(update(ManuscriptImport).where(ManuscriptImport.id==row.id,ManuscriptImport.status=='pending',
        ManuscriptImport.revision==row.revision).values(revision=row.revision+1,preview_json=plan,project_id=plan['projectId']).execution_options(synchronize_session=False))
    if changed.rowcount!=1:fail('import_preview_changed')
    session.commit();return plan


def _body_json(section,row,kind):
    source={'importId':row.id,'sourceHash':row.source_hash,'textHash':row.text_hash,'sectionId':section['sectionId'],
        'sectionHash':section['bodyHash'],'start':section['start'],'end':section['end'],'offsetUnit':'unicode_codepoint'}
    result={'episodeNo':section['number'],'chapterNo':section['number'],'volumeTitle':section.get('volumeTitle'),
        'wordCount':section['end']-section['start'],'importSource':source,'sourceRefs':[],
        'provenance':{'kind':'author_import',**source}}
    if kind=='scene':result.update(scene_header=f"{section['number']} {section['title']}")
    return result


def commit(session,row,request):
    from .routers.projects import INITIAL_STAGE,PACK_ID_BY_FORMAT,_snapshot_version,_capture_baseline,_record_content_edits
    from .ontology.runtime import sync_artifact_to_object
    decisions=request.get('decisions',[]);by_section={}
    for decision in decisions:
        if decision['sectionId'] in by_section:fail('duplicate_import_decision',422)
        by_section[decision['sectionId']]=decision
    fingerprint=digest({'planHash':request['planHash'],'decisions':sorted(decisions,key=lambda d:d['sectionId'])})
    if row.status=='committed':
        if row.commit_hash!=fingerprint:fail('import_already_committed')
        return row.result_json
    plan=row.preview_json
    if row.status!='pending' or not plan or plan['planHash']!=request['planHash']:fail('import_preview_changed')
    known={s['sectionId'] for s in plan['sections']}
    if set(by_section)-known:fail('unknown_import_section',422)
    duplicate=session.exec(select(ManuscriptImport.id).where(ManuscriptImport.commit_request_id==request['requestId'],ManuscriptImport.id!=row.id)).first()
    if duplicate:fail('import_request_id_reused')
    try:
        claimed=session.execute(update(ManuscriptImport).where(ManuscriptImport.id==row.id,ManuscriptImport.status=='pending',
            ManuscriptImport.revision==plan['revision']).values(status='committing',commit_request_id=request['requestId'],commit_hash=fingerprint)
            .execution_options(synchronize_session=False))
    except IntegrityError as exc:
        session.rollback();fail('import_request_id_reused')
    if claimed.rowcount!=1:
        session.rollback();latest=owned(session,row.id)
        if latest.status=='committed' and latest.commit_hash==fingerprint:return latest.result_json
        fail('import_preview_changed')
    if plan['projectId']:
        project=project_owned(session,plan['projectId'],lock=True)
        if project.format!=plan['format']:fail('import_format_changed')
    else:
        project=Project(user_id=DEMO_USER,title=plan['title'],format=plan['format'],stage=INITIAL_STAGE[plan['format']],
            prompt_pack_id=PACK_ID_BY_FORMAT[plan['format']],cover_meta={'importedManuscript':True})
        session.add(project);session.flush()
        session.add(ProjectStageEvent(project_id=project.id,to_stage=project.stage,actor='user',reason='导入作者手稿'))
    source=row.source_text
    if text_hash(source)!=row.text_hash:fail('import_source_changed')
    enabled=[s for s in plan['sections'] if s['enabled']]
    fresh=targets(session,project.id,plan['format'],{s['number'] for s in enabled},enabled,row.source_hash)
    selected=[]
    for section in plan['sections']:
        choice=by_section.get(section['sectionId'],{'action':section['defaultAction']})
        action=choice['action'];target=None
        if not section['enabled']:
            if action!='skip':fail('import_section_not_selected',422)
            selected.append((section,'excluded',None));continue
        current=section_targets(fresh,section)
        if action=='replace':
            expected=next((t for t in section['targets'] if t['id']==choice.get('targetId')),None)
            target=next((t for t in current if t['id']==choice.get('targetId')),None)
            if not target or not expected or target['version']!=expected['version']:fail('import_artifact_version_conflict')
        elif action=='create' and current:
            target=next((t for t in current if t['bodyHash']==section['bodyHash'] and section['sectionId'] in t['originSections']),None)
            if not target:fail('import_new_chapter_conflict')
            action='skip'
        elif action=='skip':target=next((t for t in current if t['bodyHash']==section['bodyHash']),current[0] if current else None)
        selected.append((section,action,target))
    kind='scene' if project.format=='duanju' else 'manuscript';result_rows=[];content_edits=[]
    for section,action,target in selected:
        if action in {'skip','excluded'}:
            result_rows.append({'sectionId':section['sectionId'],'number':section['number'],'title':section['title'],'action':action,
                'artifactId':target['id'] if target else None,'version':target['version'] if target else None});continue
        body=source[section['start']:section['end']]
        if text_hash(body)!=section['bodyHash']:fail('import_source_changed')
        payload=_body_json(section,row,kind)
        if kind=='scene':payload['script_body']=body
        if action=='replace':
            artifact=session.get(Artifact,target['id'],populate_existing=True)
            if not artifact or artifact.deleted_at is not None:fail('import_artifact_version_conflict')
            previous=artifact.version;_capture_baseline(session,artifact,'before author import',previous)
            changed=session.execute(update(Artifact).where(Artifact.id==artifact.id,Artifact.version==target['version'],Artifact.deleted_at.is_(None))
                .values(title=section['title'],body_markdown=body,body_json=payload,status='draft',adopted_at=None,version=previous+1,updated_at=utcnow())
                .execution_options(synchronize_session=False))
            if changed.rowcount!=1:fail('import_artifact_version_conflict')
            session.refresh(artifact);content_edits.append((artifact,previous,True))
        else:
            artifact=Artifact(project_id=project.id,type=kind,title=section['title'],status='draft',body_markdown=body,body_json=payload)
            session.add(artifact);session.flush()
        _snapshot_version(session,artifact,actor='user',note='作者手稿导入')
        sync_artifact_to_object(session,artifact=artifact,user_id=DEMO_USER,via_action=True)
        result_rows.append({'sectionId':section['sectionId'],'number':section['number'],'title':section['title'],'action':action,
            'artifactId':artifact.id,'version':artifact.version})
    _record_content_edits(session,content_edits)
    result={'importId':row.id,'projectId':project.id,'format':project.format,'sourceHash':row.source_hash,'rows':result_rows,
        'created':sum(r['action'] in {'create','copy'} for r in result_rows),'replaced':sum(r['action']=='replace' for r in result_rows),
        'skipped':sum(r['action']=='skip' for r in result_rows),'excluded':sum(r['action']=='excluded' for r in result_rows),
        'message':'导入完成，正文均为草稿；结果记录导入时版本，不代表当前已采纳或QA通过。'}
    row.project_id=project.id;row.status='committed';row.commit_request_id=request['requestId'];row.commit_hash=fingerprint;row.result_json=result;session.add(row)
    project.updated_at=utcnow();session.add(project)
    session.add(ActivityLog(actor='user',action='manuscript_import',summary=f"导入作者手稿：新增{result['created']}、替换{result['replaced']}、跳过{result['skipped']}",
        project_id=project.id,detail={'importId':row.id,'sourceHash':row.source_hash,'artifactVersions':{r['artifactId']:r['version'] for r in result_rows if r['artifactId']}}))
    session.commit();return result


def discard_pending(session,row):
    removed=session.execute(delete(ManuscriptImport).where(ManuscriptImport.id==row.id,
        ManuscriptImport.user_id==DEMO_USER,ManuscriptImport.status=='pending'))
    if removed.rowcount!=1:session.rollback();fail('import_already_committed')
    session.commit();return {'status':'discarded'}


def delete_source(session,row):
    if row.status!='committed':fail('import_not_committed')
    sections=[{**s,'preview':''} for s in row.sections_json]
    plan={**(row.preview_json or {})}
    if 'sections' in plan:plan['sections']=[{**s,'preview':'','targets':[{**target,'preview':''} for target in s.get('targets',[])]} for s in plan['sections']]
    changed=session.execute(update(ManuscriptImport).where(ManuscriptImport.id==row.id,
        ManuscriptImport.user_id==DEMO_USER,ManuscriptImport.status=='committed').values(
            raw_source=b'',source_text='',source_deleted=True,sections_json=sections,preview_json=plan))
    if changed.rowcount!=1:session.rollback();fail('import_not_found',404)
    session.commit();return {'sourceDeleted':True}
