import asyncio
from fastapi import FastAPI
from fastapi.testclient import TestClient
from app.routes.image_masking import router
from app.services.image_masking import MaskingEngine
from test_masking import OCR,LLM,raw

def test_api():
    app=FastAPI(); app.state.masking_engine=MaskingEngine(OCR(),LLM()); app.state.masking_slots=asyncio.Semaphore(2); app.include_router(router)
    with TestClient(app) as c:
        r=c.post('/utils/image_masking/detect',files={'file':('sample.png',raw(),'image/png')}); assert r.status_code==200; assert 'masked_image_base64' not in r.json(); assert 'user1@example.com' not in r.text
        r=c.post('/utils/image_masking',files={'file':('sample.png',raw(),'image/png')}); assert r.status_code==200; assert r.json()['masked_image_base64']; assert r.headers['cache-control']=='no-store'
        r=c.post('/utils/image_masking',files={'file':('sample.png',raw(),'image/png')},data={'policy':'{"bad":1}'}); assert r.status_code==422
