"""Deterministic import parser; actual document bytes, no model replacement."""
from io import BytesIO
import pytest
from app.manuscript_import_parse import parse_source,ImportParseError


def test_numbered_volumes_preserve_every_character_and_coordinates():
    text='书名\r\n前言😀\r\n第一卷 初始\r\n第一章 门\r\n原文一。\r\n第二章 路\r\n原文二。\r\n第二卷 转折\r\n第一章 归来\r\n终。'
    parsed=parse_source('小说.txt',text.encode(),'auto','auto')
    assert parsed['text']==text
    sections=parsed['sections']
    assert len(sections)==3
    assert ''.join(text[s['start']:s['end']] for s in sections)==text
    assert sections[0]['start']==0 and sections[-1]['end']==len(text)
    assert sections[0]['volumeTitle']=='第一卷 初始' and sections[-1]['volumeTitle']=='第二卷 转折'
    assert [s['number'] for s in sections]==[1,2,3]
    assert parsed['warnings']


def test_markdown_ignores_code_fences_and_keeps_preamble():
    text='# 作品\n序言\n## 第一幕\n正文😀\n```text\n## 不是章节\n```\n## 第二幕\n末尾\n'
    result=parse_source('book.md',text.encode(),'auto','auto')
    assert len(result['sections'])==2
    assert ''.join(result['text'][s['start']:s['end']] for s in result['sections'])==text


def test_encoding_is_strict_and_can_be_selected_explicitly():
    source='第一章 门\r\n你好，原文。'.encode('gb18030')
    with pytest.raises(ImportParseError):parse_source('book.txt',source,'auto','auto')
    assert parse_source('book.txt',source,'gb18030','auto')['text']=='第一章 门\r\n你好，原文。'
    assert parse_source('book.txt','第一章\n原文'.encode('utf-16'),'auto','auto')['text']=='第一章\n原文'
    with pytest.raises(ImportParseError):parse_source('book.txt',b'a\x00b','utf-8','auto')


def test_unheaded_text_is_one_complete_section():
    text='没有章标题的原稿😀\n\n后续正文。'
    result=parse_source('稿件.txt',text.encode(),'auto','auto')
    assert len(result['sections'])==1 and result['sections'][0]['start']==0
    assert result['sections'][0]['end']==len(text)


def test_docx_extracts_paragraphs_and_tables_in_order():
    from docx import Document
    document=Document();document.add_paragraph('第一章 门');document.add_paragraph('首段😀')
    table=document.add_table(rows=1,cols=2);table.cell(0,0).text='表格甲';table.cell(0,1).text='表格乙'
    document.add_paragraph('第二章 路');document.add_paragraph('末段')
    out=BytesIO();document.save(out)
    result=parse_source('书.docx',out.getvalue(),'auto','auto')
    assert result['text'].index('首段😀')<result['text'].index('表格甲')<result['text'].index('表格乙')<result['text'].index('第二章')
    assert len(result['sections'])==2 and result['warnings']


def test_longer_markdown_fence_cannot_be_closed_by_shorter_fence():
    text='## 真第一章\n````text\n```\n## 假章节\n````\n## 真第二章\n末尾'
    result=parse_source('book.md',text.encode(),'auto','markdown')
    assert len(result['sections'])==2
    assert result['sections'][1]['title']=='真第二章'


def test_unusable_source_numbers_warn_before_reassigning():
    parsed=parse_source('book.txt','第零章 前置\n原文。'.encode(),'auto','auto')
    assert parsed['warnings'] and parsed['sections'][0]['number']==1


def test_docx_pending_revisions_and_oversized_packages_are_rejected():
    import zipfile
    from docx import Document
    doc=Document();doc.add_paragraph('原稿');out=BytesIO();doc.save(out)
    changed=BytesIO()
    with zipfile.ZipFile(BytesIO(out.getvalue())) as original,zipfile.ZipFile(changed,'w',compression=zipfile.ZIP_DEFLATED) as result:
        for info in original.infolist():
            data=original.read(info.filename)
            if info.filename=='word/document.xml':data=data.replace(b'<w:body>',b'<w:body><w:ins w:author="fixture"/>',1)
            result.writestr(info.filename,data)
    with pytest.raises(ImportParseError,match='docx_unresolved_revisions'):parse_source('book.docx',changed.getvalue())
    bomb=BytesIO()
    with zipfile.ZipFile(bomb,'w',compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('word/document.xml','<doc/>');archive.writestr('padding',b'x'*(32*1024*1024))
    with pytest.raises(ImportParseError,match='docx_package_too_large'):parse_source('book.docx',bomb.getvalue())


def test_docx_hidden_text_is_never_imported_as_visible_source():
    from docx import Document
    document=Document();p=document.add_paragraph('对作者可见');run=p.add_run('只供编辑查看');run.font.hidden=True
    out=BytesIO();document.save(out)
    with pytest.raises(ImportParseError,match='docx_hidden_text'):parse_source('hidden.docx',out.getvalue())


def test_docx_paragraph_tab_stops_are_formatting_not_text():
    from docx import Document
    from docx.shared import Inches
    document=Document();p=document.add_paragraph('正文');p.paragraph_format.tab_stops.add_tab_stop(Inches(1))
    out=BytesIO();document.save(out)
    assert parse_source('book.docx',out.getvalue())['text']=='正文\n'


def test_named_markdown_chapters_keep_volume_headers_with_the_following_chapter():
    text='# 第一卷 开端\n## 门\n甲\n# 第二卷 远方\n## 路\n乙'
    result=parse_source('book.md',text.encode())
    assert len(result['sections'])==2
    assert [r['volumeTitle'] for r in result['sections']]==['第一卷 开端','第二卷 远方']
    assert text[result['sections'][1]['start']:].startswith('# 第二卷 远方')


def test_narrative_reference_is_not_an_automatic_chapter_heading_and_large_numbers_warn():
    text='第一章 门\n正文\n第三章讲述的是更早的故事。\n仍是原文'
    assert len(parse_source('book.txt',text.encode())['sections'])==1
    result=parse_source('book.txt','第九九九九九九九九章\n原文'.encode())
    assert 0<result['sections'][0]['number']<=1000000 and result['warnings']
