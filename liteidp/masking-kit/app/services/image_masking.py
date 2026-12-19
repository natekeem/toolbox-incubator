import asyncio, base64, io, time, hashlib
from PIL import Image, ImageOps, ImageDraw
from app.models.image_masking import Region
from app.services.masking_rules import BUILTINS, spans

MAX_BYTES=12*1024*1024
MAX_PIXELS=12_000_000

def decode(raw):
    if len(raw)>MAX_BYTES: raise ValueError('file too large')
    with Image.open(io.BytesIO(raw)) as src:
        if src.format not in ('PNG','JPEG','WEBP') or getattr(src,'n_frames',1)!=1: raise ValueError('unsupported image')
        if src.width*src.height>MAX_PIXELS: raise ValueError('pixel limit')
        src=ImageOps.exif_transpose(src).convert('RGBA')
        canvas=Image.new('RGBA',src.size,'white'); canvas.alpha_composite(src)
        return canvas.convert('RGB')

def png(image):
    clean=Image.new('RGB',image.size); clean.paste(image)
    buf=io.BytesIO(); clean.save(buf,format='PNG'); return buf.getvalue()

def render(image,regions):
    result=image.copy(); draw=ImageDraw.Draw(result)
    for r in regions:
        x,y,X,Y=r.bbox
        if not (0<=x<X<=image.width and 0<=y<Y<=image.height): raise ValueError('invalid region')
        draw.rectangle((x,y,X-1,Y-1),fill='black')
    return png(result)

class MaskingEngine:
    def __init__(self,ocr,llm=None): self.ocr=ocr; self.llm=llm
    async def run(self,raw,policy,include_image=True):
        start=time.monotonic(); image=await asyncio.to_thread(decode,raw)
        blocks=await self.ocr.recognize(image)
        if len(blocks)>2000 or len({b.id for b in blocks})!=len(blocks): raise ValueError('invalid OCR blocks')
        if any(not (0<=b.bbox[0]<b.bbox[2]<=image.width and 0<=b.bbox[1]<b.bbox[3]<=image.height) for b in blocks): raise ValueError('invalid OCR geometry')
        rules=BUILTINS+policy.rules; rule_map={r.id:r for r in rules}; warnings=[]; hits={}
        def add(b,r,source):
            key=(b.id,r.category); entry=hits.setdefault(key,(b,set(),set())); entry[1].add(source); entry[2].add(r.id)
        # Match both individual and split OCR blocks; conservative whole-block coverage.
        text='\n'.join(b.text for b in blocks); offsets=[]; pos=0
        for b in blocks: offsets.append((pos,pos+len(b.text),b)); pos+=len(b.text)+1
        for a,z,rid,_ in await asyncio.to_thread(spans,text,rules):
            for s,e,b in offsets:
                if a<e and z>s: add(b,rule_map[rid],'rule')
        semantic=[r for r in rules if r.type=='semantic']; by_id={b.id:b for b in blocks}
        if not blocks: warnings.append('no_ocr_blocks')
        if any(b.confidence<.75 for b in blocks): warnings.append('low_ocr_confidence')
        if semantic and not policy.enable_text_llm: warnings.append('semantic_detection_disabled')
        for source,enabled in [('text_llm',policy.enable_text_llm),('vision_llm',policy.enable_vision_llm)]:
            if not enabled: continue
            if self.llm is None: warnings.append(source+'_unavailable'); continue
            try:
                payload=await asyncio.to_thread(png,image) if source=='vision_llm' else None
                selections=await asyncio.wait_for(self.llm.classify(blocks,semantic,payload),timeout=70)
                allowed={r.id for r in semantic}
                for s in selections:
                    if s.block_id not in by_id or s.rule_id not in allowed: warnings.append(source+'_invalid_selection'); continue
                    add(by_id[s.block_id],rule_map[s.rule_id],source)
            except Exception: warnings.append(source+'_failed')
        regions=[]; p=policy.padding_px
        for (bid,category),(b,sources,ids) in sorted(hits.items()):
            x,y,X,Y=b.bbox
            regions.append(Region(id=f'mask-{len(regions)+1}',bbox=(max(0,x-p),max(0,y-p),min(image.width,X+p),min(image.height,Y+p)),category=category,sources=sorted(sources),rule_ids=sorted(ids)))
        result={'status':'partial' if warnings else 'completed','requires_review':True,'image':{'width':image.width,'height':image.height,'coordinate_system':'pixel_xyxy_exclusive','sha256':hashlib.sha256(raw).hexdigest()},'regions':[r.model_dump() for r in regions],'warnings':sorted(set(warnings)),'elapsed_ms':round((time.monotonic()-start)*1000)}
        if include_image: result['masked_image_base64']=base64.b64encode(await asyncio.to_thread(render,image,regions)).decode()
        return result
