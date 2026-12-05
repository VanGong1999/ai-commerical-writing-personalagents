"""Deterministic manuscript extraction and lossless text-range segmentation."""
from io import BytesIO
from pathlib import PurePosixPath
import codecs
import hashlib
import re
import zipfile

MAX_BYTES=10*1024*1024
MAX_TEXT_BYTES=20*1024*1024
MAX_SECTIONS=2000


class ImportParseError(ValueError):pass


def _number(value):
    if value.isdecimal():
        number=int(value) if len(value)<=7 else 0
        return number if 0<number<=1000000 else None
    digits=dict(zip('零〇一二三四五六七八九两',[0,0,1,2,3,4,5,6,7,8,9,2]));units={'十':10,'百':100,'千':1000,'万':10000}
    if not value or len(value)>20 or any(c not in digits and c not in units for c in value):return None
    if not any(c in units for c in value):
        number=int(''.join(str(digits[c]) for c in value))
        return number if 0<number<=1000000 else None
    total=part=current=0
    for char in value:
        if char in digits:current=digits[char]
        elif char=='万':total+=(part+current)*10000;part=current=0
        else:part+=(current or 1)*units[char];current=0
    number=total+part+current
    return number if 0<number<=1000000 else None


def _docx(raw):
    warnings=['DOCX仅导入正文段落和表格中的文字；格式、图片、页眉页脚和批注不转为正文，请核对预览。']
    try:
        with zipfile.ZipFile(BytesIO(raw)) as archive:
            info=archive.infolist()
            if (len(info)>2048 or sum(item.file_size for item in info)>32*1024*1024
                    or any(item.flag_bits&1 or item.filename.startswith('/') or '..' in PurePosixPath(item.filename).parts for item in info)):
                raise ImportParseError('docx_package_too_large_or_unsafe')
            if 'word/document.xml' not in archive.namelist():raise ImportParseError('invalid_docx')
            xml=archive.read('word/document.xml')
            if b'<!DOCTYPE' in xml or any('vbaproject' in item.filename.lower() for item in info):raise ImportParseError('unsupported_docx_content')
        from docx import Document
        from docx.oxml.ns import qn
        doc=Document(BytesIO(raw));body=doc.element.body
        if any(node.tag in {qn('w:ins'),qn('w:del'),qn('w:moveFrom'),qn('w:moveTo'),qn('w:altChunk')} for node in body.iter()):
            raise ImportParseError('docx_unresolved_revisions')
        from docx.text.paragraph import Paragraph
        from docx.text.run import Run
        def style_values(style):
            chain=[];seen=set()
            while style is not None:
                if style.style_id in seen:raise ImportParseError('docx_visibility_unsupported')
                seen.add(style.style_id);chain.append(style)
                style=style.base_style
            return reversed(chain)
        for node in body.iter(qn('w:r')):
            parent=node.getparent()
            while parent is not None and parent.tag!=qn('w:p'):parent=parent.getparent()
            if parent is None:continue
            paragraph=Paragraph(parent,doc);run=Run(node,doc);hidden=None
            for style in [*style_values(paragraph.style),*style_values(run.style)]:
                if style.font.hidden is not None:hidden=style.font.hidden
            if run.font.hidden is not None:hidden=run.font.hidden
            conditional=any(n.tag==qn('w:webHidden') and n.get(qn('w:val'),'1') not in {'0','false','off'} for n in node.iter())
            if hidden or conditional:raise ImportParseError('docx_hidden_text')
        pieces=[]
        def visit(node):
            if node.tag in {qn('w:pPr'),qn('w:rPr'),qn('w:tblPr'),qn('w:trPr'),qn('w:tcPr'),qn('w:sectPr')}:return
            if node.tag==qn('w:t'):pieces.append(node.text or '')
            elif node.tag==qn('w:tab'):pieces.append('\t')
            elif node.tag in {qn('w:br'),qn('w:cr')}:pieces.append('\n')
            else:
                for child in node:visit(child)
                if node.tag==qn('w:p'):pieces.append('\n')
        visit(body)
        return ''.join(pieces),warnings
    except ImportParseError:raise
    except Exception as exc:raise ImportParseError('invalid_docx') from exc


def parse_source(filename,raw,encoding='auto',split_mode='auto'):
    if not isinstance(raw,bytes) or not raw or len(raw)>MAX_BYTES:raise ImportParseError('file_empty_or_too_large')
    filename=str(filename or '').replace('\\','/').rsplit('/',1)[-1][:240]
    suffix=PurePosixPath(filename).suffix.lower()
    if suffix not in {'.txt','.md','.docx'}:raise ImportParseError('unsupported_file_type')
    if split_mode not in {'auto','numbered','markdown','whole'}:raise ImportParseError('invalid_split_mode')
    warnings=[]
    if suffix=='.docx':text,warnings=_docx(raw);used='docx'
    else:
        if encoding not in {'auto','utf-8','utf-16','gb18030'}:raise ImportParseError('unsupported_encoding')
        used=encoding
        if used=='auto':used='utf-16' if raw.startswith((codecs.BOM_UTF16_LE,codecs.BOM_UTF16_BE)) else 'utf-8-sig'
        elif used=='utf-8':used='utf-8-sig'
        try:text=raw.decode(used,errors='strict')
        except (UnicodeError,LookupError) as exc:raise ImportParseError('encoding_error_select_utf8_utf16_or_gb18030') from exc
    if not text.strip():raise ImportParseError('empty_manuscript')
    if len(text.encode('utf-8'))>MAX_TEXT_BYTES:raise ImportParseError('extracted_text_too_large')
    if any(ord(c)<32 and c not in '\n\r\t' for c in text):raise ImportParseError('binary_or_wrong_encoding')
    if '\ufffd' in text:warnings.append('原文包含替换字符�，可能已有乱码；请确认编码和原文件。')
    numeric=r'[0-9零〇一二三四五六七八九十百千万两]{1,20}'
    suffix=r'(?:\s|[：:、.．—-])?.{0,160}' if split_mode=='numbered' else r'(?:[\s：:、.．—-].{0,160})?'
    numbered=re.compile(rf'^(?:第(?P<cn>{numeric})[章集场回幕]{suffix}|Chapter\s+(?P<en>\d{{1,7}})(?:\s.*)?|(?:序章|楔子|引子|尾声|后记)(?:[\s：:].*)?)$',re.I)
    volume=re.compile(rf'^第{numeric}[卷部篇]{suffix}$')
    records=[];position=0;fence=None;current_volume=None;current_volume_start=None;pending_volume=None;volume_rows=[];markdown=[]
    if split_mode=='numbered':warnings.append('宽松编号模式可识别无空格标题，也可能把正文中的章节引用当作标题，请核对分节。')
    for line in text.splitlines(keepends=True):
        stripped=line.rstrip('\r\n').strip();opening=re.match(r'^(`{3,}|~{3,})',stripped)
        if opening:
            marker=opening[1][0]
            if fence is None:fence=(marker,len(opening[1]))
            elif fence[0]==marker and len(opening[1])>=fence[1] and not stripped[len(opening[1]):].strip():fence=None
            position+=len(line);continue
        if fence is None:
            heading=re.match(r'^(#{1,6})\s+(.+?)\s*#*$',stripped)
            label=heading[2] if heading else stripped
            if len(label)<=180 and volume.fullmatch(label):
                current_volume=label;current_volume_start=position;pending_volume=position if pending_volume is None else pending_volume
                volume_rows.append({'start':position,'title':label,'sourceNumber':None,'volumeTitle':label})
            elif len(label)<=180 and (match:=numbered.fullmatch(label)):
                raw_number=match['cn'] or match['en'] or ''
                source_number=_number(raw_number)
                if raw_number and (source_number is None or source_number<1):warnings.append('源编号超出范围或不能用作目标编号，暂按出现顺序分配，请核对。')
                records.append({'start':pending_volume if pending_volume is not None else position,'title':label,
                    'sourceNumber':source_number,'volumeTitle':current_volume})
                pending_volume=None
            if heading:markdown.append({'start':position,'title':label[:200],'sourceNumber':None,'volumeTitle':current_volume,'volumeStart':current_volume_start,'level':len(heading[1])})
        position+=len(line)
    if split_mode=='whole':records=[]
    elif split_mode=='markdown' or (split_mode=='auto' and not records and markdown):
        level=2 if any(row['level']==2 for row in markdown) else min((row['level'] for row in markdown),default=1)
        selected=[row for row in markdown if row['level']==level]
        records=[];previous_heading=-1
        for item in selected:
            item={**item};heading_start=item['start'];volume_start=item.pop('volumeStart',None)
            if volume_start is not None and volume_start>previous_heading:item['start']=volume_start
            records.append(item);previous_heading=heading_start
        pending_volume=current_volume_start if current_volume_start is not None and current_volume_start>previous_heading else None
    elif split_mode=='auto' and not records and volume_rows:
        records=volume_rows;warnings.append('仅识别到卷标题，暂按卷分节，请核对是否需要按章节导入。')
    if pending_volume is not None and records and pending_volume>records[-1]['start'] and split_mode in {'auto','numbered'}:
        records.append({'start':pending_volume,'title':current_volume,'sourceNumber':None,'volumeTitle':current_volume})
        warnings.append('末卷未识别到章标题，其原文单独保留为一节。')
    if not records:
        records=[{'start':0,'title':PurePosixPath(filename).stem or '正文','sourceNumber':None,'volumeTitle':None}]
        warnings.append('未按标题分章，原文完整保留为一节；可切换分章方式后重新上传。')
    if len(records)>MAX_SECTIONS:raise ImportParseError('too_many_sections')
    records[0]['start']=0
    source_numbers=[row.get('sourceNumber') for row in records]
    keep_numbers=all(type(n) is int and n>0 for n in source_numbers) and len(set(source_numbers))==len(source_numbers)
    if any(source_numbers) and not keep_numbers:warnings.append('源编号重复、重置或含未编号章节，目标编号暂按出现顺序分配；确认前可修改。')
    if keep_numbers and source_numbers!=sorted(source_numbers):warnings.append('源章节编号不是递增顺序，请核对目标编号。')
    sections=[]
    for i,row in enumerate(records):
        start=row['start'];end=records[i+1]['start'] if i+1<len(records) else len(text)
        body=text[start:end];body_hash=hashlib.sha256(body.encode()).hexdigest()
        sections.append({**{k:v for k,v in row.items() if k!='level'},'end':end,'bodyHash':body_hash,
            'sectionId':hashlib.sha256(f'{i}:{start}:{end}:{body_hash}'.encode()).hexdigest()[:32],
            'number':source_numbers[i] if keep_numbers else i+1})
    return {'filename':filename,'text':text,'encoding':used,'splitMode':split_mode,'sections':sections,
        'warnings':warnings,'sourceHash':hashlib.sha256(raw).hexdigest(),'textHash':hashlib.sha256(text.encode()).hexdigest()}
