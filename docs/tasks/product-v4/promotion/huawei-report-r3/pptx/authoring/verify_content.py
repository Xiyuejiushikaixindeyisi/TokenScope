from pathlib import Path
from zipfile import ZipFile
import hashlib
import json
import xml.etree.ElementTree as ET

base = Path(__file__).resolve().parents[1]
file = base/'output/TokenScope_V4_六页汇报_可编辑.pptx'
scenes = json.loads((base/'build/scenes.json').read_text(encoding='utf-8'))
ns = {'a':'http://schemas.openxmlformats.org/drawingml/2006/main','p':'http://schemas.openxmlformats.org/presentationml/2006/main','r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
records=[]
with ZipFile(file) as z:
    for scene in scenes:
        n=scene['number']
        xml=ET.fromstring(z.read(f'ppt/slides/slide{n}.xml'))
        texts=[t.text for t in xml.findall('.//a:t', ns)]
        expected=[o['text'] for o in scene['objects'] if o['kind']=='text']
        assert texts==expected, n
        assert len(xml.findall('.//p:pic',ns))==0
        records.append({'page':n,'shapes':len(xml.findall('.//p:sp',ns)),'texts':len(texts),'text_exact_match':True})
    slide5=ET.fromstring(z.read('ppt/slides/slide5.xml'))
    rels=ET.fromstring(z.read('ppt/slides/_rels/slide5.xml.rels'))
    link=[r for r in rels if r.get('Type','').endswith('/hyperlink')]
    expected_link=[o['href'] for o in scenes[4]['objects'] if o.get('href')]
    assert len(link)==1 and [r.get('Target') for r in link]==expected_link
    linked_shapes=[s for s in slide5.findall('.//p:sp',ns) if s.find('.//a:hlinkClick',ns) is not None]
    assert len(linked_shapes)==1
    assert '打开用户监控' in ''.join(t.text for t in linked_shapes[0].findall('.//a:t',ns))
    assert sum(1 for o in scenes[0]['objects'] if o.get('record'))==77
    notes=sum(1 for n in z.namelist() if n.startswith('ppt/notesSlides/notesSlide') and n.endswith('.xml'))
    assert notes==6

result={'date':'2026-11-20','sha256':hashlib.sha256(file.read_bytes()).hexdigest(),'pages':records,'native_shapes':sum(r['shapes'] for r in records),'text_objects':sum(r['texts'] for r in records),'images':0,'scatter_points':77,'speaker_notes':notes,'demo_link':link[0].get('Target'),'hyperlink_verified':True,'visual_review':{'application':'WPS Office 12.1.0.29690','method':'all six slides inspected in full-screen slide show','pages':[1,2,3,4,5,6],'visible_clipping_or_unintended_overlap':False,'geometry_warning_review':'Four frame overlap warnings are adjacent number/unit text boxes on pages 2 and 5; visible glyphs do not overlap.'},'production_service_started':False,'microsoft_powerpoint_tested':False}
(base/'build/content-and-visual-review.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'pass':True,'slides':len(records),'shapes':result['native_shapes'],'texts':result['text_objects'],'hyperlink':True}))
