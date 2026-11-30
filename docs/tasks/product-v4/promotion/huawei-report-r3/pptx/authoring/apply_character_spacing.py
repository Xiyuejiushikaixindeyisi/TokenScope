# -*- coding: utf-8 -*-
"""Preserve HTML letter-spacing in native DrawingML text without rasterizing."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import json
import xml.etree.ElementTree as ET

base=Path(__file__).resolve().parents[1]/'build'
scenes=json.loads((base/'scenes.json').read_text(encoding='utf-8'))
ns={'p':'http://schemas.openxmlformats.org/presentationml/2006/main','a':'http://schemas.openxmlformats.org/drawingml/2006/main'}
for k,v in ns.items(): ET.register_namespace(k,v)
counter=0
patches={}
for scene in scenes:
    for obj in scene['objects']:
        counter+=1
        if obj['kind']=='text' and obj.get('letterSpacing','normal') not in ['normal','0px']:
            name='p{}-{:03d}-{}'.format(scene['number'],counter,obj.get('name') or obj['kind'])
            patches[name]=round(float(obj['letterSpacing'].replace('px',''))*.75*100)
changed=[]
with ZipFile(base/'candidate.pptx') as src, ZipFile(base/'candidate-spaced.pptx','w',ZIP_DEFLATED) as dst:
    for info in src.infolist():
        data=src.read(info.filename)
        if info.filename in ['ppt/slides/slide{}.xml'.format(n) for n in range(1,7)]:
            root=ET.fromstring(data)
            for shape in root.findall('.//p:sp',ns):
                props=shape.find('p:nvSpPr/p:cNvPr',ns)
                if props is not None and props.get('name') in patches:
                    for r in shape.findall('.//a:rPr',ns)+shape.findall('.//a:defRPr',ns):
                        r.set('spc',str(patches[props.get('name')]))
                    changed.append(props.get('name'))
            data=ET.tostring(root,encoding='utf-8',xml_declaration=True)
        dst.writestr(info,data)
assert len(changed)==len(patches),(changed,patches)
(base/'character-spacing.json').write_text(json.dumps({'changed':changed,'spacing_hundredths_pt':patches},ensure_ascii=False,indent=2),encoding='utf-8')
print('Applied spacing to {} text objects'.format(len(changed)))
