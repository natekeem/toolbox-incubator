import asyncio,io,base64
from PIL import Image
from app.models.image_masking import Block,Policy,Rule,Selection
from app.services.image_masking import MaskingEngine,decode,render
from app.services.masking_providers import normalize_paddle
from app.services.masking_rules import spans
class OCR:
    async def recognize(self,image): return [Block(id=1,text='user1@example.com',bbox=(10,10,40,20),confidence=.99),Block(id=2,text='PROJECT-ALPHA',bbox=(50,10,90,20),confidence=.99)]
class LLM:
    async def classify(self,blocks,rules,image_png=None): return [Selection(block_id=2,rule_id='builtin.person')]
def raw():
    b=io.BytesIO(); Image.new('RGB',(100,50),'white').save(b,format='PNG'); return b.getvalue()
def test_rule_and_pixels():
    p=Policy(rules=[Rule(id='project',type='keyword',category='project',values=['PROJECT-ALPHA'])]); r=asyncio.run(MaskingEngine(OCR(),LLM()).run(raw(),p)); assert r['status']=='completed'; assert len(r['regions'])==3
    im=decode(base64.b64decode(r['masked_image_base64'])); assert im.getpixel((10,10))==(0,0,0); assert im.getpixel((0,0))==(255,255,255)
def test_partial():
    r=asyncio.run(MaskingEngine(OCR()).run(raw(),Policy())); assert r['status']=='partial'; assert len(r['regions'])==1
def test_paddle():
    b=normalize_paddle({'rec_texts':['x'],'rec_scores':[.9],'rec_polys':[[[1,2],[8,2],[8,9],[1,9]]]},10,10); assert b[0].bbox==(1,2,8,9)
def test_context():
    assert spans('a\nRecipe: synthetic\nb',[Rule(id='r',type='context',category='process',values=['Recipe:'])])==[(2,19,'r','process')]
def test_invalid_llm():
    class Bad:
        async def classify(self,*args): return [Selection(block_id=999,rule_id='builtin.person')]
    r=asyncio.run(MaskingEngine(OCR(),Bad()).run(raw(),Policy())); assert r['status']=='partial'; assert len(r['regions'])==1
