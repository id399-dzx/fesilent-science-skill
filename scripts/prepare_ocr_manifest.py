"""Import OCR candidates losslessly. Nothing is approved, corrected or discarded."""
from __future__ import annotations
import argparse, hashlib, json, math
from pathlib import Path
from PIL import Image, ImageOps

def build(candidates, width, height):
    if not isinstance(candidates,list):raise ValueError('OCR input must be a list of [quadrilateral, text, confidence]')
    result={'schema_version':'2.0','ocr_review_required':True,'ocr_candidates':[], 'text_elements':[]}
    for i,record in enumerate(candidates):
        if not isinstance(record,list) or len(record)!=3:raise ValueError(f'Invalid OCR record {i}')
        polygon,content,confidence=record
        if not isinstance(content,str) or not isinstance(polygon,list) or len(polygon)!=4:raise ValueError(f'Invalid OCR record {i}')
        if not isinstance(confidence,(int,float)) or not math.isfinite(confidence) or not 0<=confidence<=1:raise ValueError('Invalid OCR confidence')
        for pair in polygon:
            if len(pair)!=2 or any(not isinstance(n,(int,float)) or not math.isfinite(n) for n in pair):raise ValueError('Invalid OCR polygon')
        xs=[v[0] for v in polygon];ys=[v[1] for v in polygon]
        x,y=min(xs),min(ys);w,h=max(xs)-x,max(ys)-y
        if w<=0 or h<=0 or x<0 or y<0 or x+w>width or y+h>height:raise ValueError(f'OCR polygon outside source canvas: {i}')
        id=f'ocr-{i+1:05d}'
        result['ocr_candidates'].append({'id':id,'raw_content':content,'confidence':confidence,'polygon':polygon,
                                         'disposition':'text','reviewed':False})
        angle=math.degrees(math.atan2(polygon[1][1]-polygon[0][1],polygon[1][0]-polygon[0][0]))
        glyph_height=math.dist(polygon[0],polygon[3])
        result['text_elements'].append({'id':id,'content':content,'bbox':[x,y,w,h],'glyph_polygons':[polygon],
            'x':polygon[3][0],'y':polygon[3][1],'coordinate_space':'pixel','font_family':'Arial',
            'font_size':max(1,glyph_height*.8),'font_style':'Regular','fill':'#000000','rotation':angle,
            'text_anchor':'start','paint_order':100000+i,'review_note':'Check content, font, color, baseline and curvature against source; OCR geometry is provisional'})
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--image',type=Path,required=True)
    p.add_argument('--ocr-json',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    if a.output.resolve() in {a.image.resolve(),a.ocr_json.resolve()}:raise ValueError('Output must not overwrite input')
    with Image.open(a.image) as im:canonical=ImageOps.exif_transpose(im).convert('RGBA')
    w,h=canonical.size
    m=build(json.loads(a.ocr_json.read_text(encoding='utf-8-sig')),w,h)
    m['ocr_source']={'width':w,'height':h,'sha256':hashlib.sha256(a.image.read_bytes()).hexdigest(),
                     'canonical_pixel_sha256':hashlib.sha256(canonical.tobytes()).hexdigest()}
    a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'candidates_retained':len(m['ocr_candidates']),'review_required':True}))
if __name__=='__main__':main()
