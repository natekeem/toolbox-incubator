import asyncio
import hashlib
import io
import unicodedata

from PIL import Image

from app.models.image_masking import Block, DetectionSettings, Policy, Selection
from app.services.image_masking import MaskingEngine, render_plan


def block(index, text, x, y, width=100):
    return Block(id=index, text=text, bbox=(x, y, x+width, y+26), confidence=.99)


class OCR:
    async def recognize(self, image):
        return [
            block(1, unicodedata.normalize('NFD', '예금주'), 10, 12),
            block(2, '가\u200b상명', 280, 12),
            block(3, '계좌번호', 10, 55),
            block(4, '１２３４-５６', 280, 55),
            block(5, '７８９０', 280, 100),
            block(6, '진단명', 10, 146),
            block(7, '합성 증상', 280, 146),
        ]


def raw_bytes():
    original = Image.new('RGB', (400, 200), '#e5e5e5')
    buffer = io.BytesIO()
    original.save(buffer, format='PNG')
    return buffer.getvalue()


def test_normalized_label_split_financial_value_and_optional_medical():
    raw = raw_bytes()
    engine = MaskingEngine(OCR())
    fast = asyncio.run(engine.run(raw, Policy(), False, DetectionSettings(mode='fast')))
    layout = asyncio.run(engine.run(raw, Policy(), False, DetectionSettings(mode='balanced', medical_layout=True)))
    assert fast['image']['sha256'] == hashlib.sha256(raw).hexdigest()
    names = [r for r in fast['regions'] if r['category'] == 'person_name']
    account = [r for r in fast['regions'] if r['category'] == 'account_number']
    assert len(names) == 1 and names[0]['bbox'][0] >= 275 and names[0]['mandatory']
    assert len(account) == 2 and all(r['mandatory'] for r in account)
    assert not any(r['category'] == 'diagnosis' for r in fast['regions'])
    assert any(r['category'] == 'diagnosis' and r['coverage'] == 'ocr_block' for r in layout['regions'])


def test_vision_can_add_but_not_replace_and_crop_maps_back():
    class Small:
        async def recognize(self, image):
            return [block(1, 'a@example.test', 0, 0)]

    class Vision:
        async def classify(self, *args):
            return [Selection(bbox=(1, 1, 9, 9), rule_id='builtin.person'),
                    Selection(bbox=(4, 4, 999, 999), rule_id='builtin.person')]

    output = asyncio.run(MaskingEngine(Small(), Vision()).run(raw_bytes(), Policy(), False,
        DetectionSettings(mode='balanced', vision=True, crop=(10, 20, 220, 120))))
    regions = output['regions']
    assert output['status'] == 'partial' and 'vision_llm_invalid_selection' in output['warnings']
    assert {r['coverage'] for r in regions} == {'ocr_block', 'vision_box'}
    assert all(r['bbox'][0] >= 10 and r['bbox'][1] >= 20 for r in regions)
    assert any(r['category'] == 'email' and r['mandatory'] for r in regions)


def test_export_pattern_does_not_leave_source_pixels_inside():
    raw = raw_bytes()
    region = dict(bbox=(10, 10, 34, 23), category='email', shape='rectangle', style='pattern',
                  points=None, color='#000000')
    output = render_plan(raw, [region])
    with Image.open(io.BytesIO(output)) as image:
        assert not image.info and image.mode == 'RGB'
        assert image.getpixel((9, 9)) == (229, 229, 229)
        assert set(image.crop(region['bbox']).getdata()) == {(0, 0, 0), (255, 255, 255)}


def test_overlapping_address_boxes_continue_without_adjacent_cells():
    from app.services.masking_layout import layout_blocks, reading_rows

    blocks = [
        block(1, '주소', 20, 20, 60),
        block(2, '가상시 검증구', 260, 22, 120),
        block(3, '검증로 101', 261, 44, 100),
        block(4, '공개 승인', 500, 44, 120),
        block(5, '연락처', 20, 100, 90),
        block(6, '010-0000-0000', 260, 100, 150),
    ]
    addresses = [bid for bid, _, category in layout_blocks(reading_rows(blocks), medical=True) if category == 'address']
    assert addresses == [2, 3]


def test_edit_shapes_are_opaque_and_preserve_pixels_outside():
    raw = raw_bytes()
    box = (10, 10, 70, 70)
    for shape, points in [('rectangle', None), ('ellipse', None),
                          ('polygon', [(0,.5),(.5,0),(1,.5),(.5,1)])]:
        config = dict(bbox=box, color='#1a7c4e', shape=shape, points=points, style='solid', category='test')
        output = render_plan(raw, [config])
        with Image.open(io.BytesIO(output)) as image:
            assert image.crop((35,35,46,46)).getextrema() == ((26,26), (124,124), (78,78))
            assert image.getpixel((9,9)) == (229,229,229)
            assert image.getpixel((10,10)) == ((26,124,78) if shape == 'rectangle' else (229,229,229))
            assert image.mode == 'RGB' and not image.info


def test_ocr_failure_returns_unavailable():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.routes.image_masking import router

    class Failed:
        async def recognize(self, image):
            raise RuntimeError("private inference diagnostic")

    app = FastAPI()
    app.state.masking_engine = MaskingEngine(Failed())
    app.state.masking_slots = asyncio.Semaphore(1)
    app.include_router(router)
    with TestClient(app) as client:
        response = client.post('/utils/image_masking/detect', files={'file': ('sample.png', raw_bytes(), 'image/png')})
    assert response.status_code == 503 and 'private' not in response.text


def test_rescaled_ocr_recovers_exclusive_pixel_coordinates():
    from app.services.image_masking import restore_ocr_boxes

    source = Block(id=1, text='synthetic', bbox=(1, 2, 149, 99), confidence=.99,
                   polygon=[(1,2), (149,2), (149,99), (1,99)])
    output, = restore_ocr_boxes([source], (150,100), (401,301))
    assert output.bbox == (2, 6, 399, 298)
    assert output.polygon[0] == (401/150, 2*301/100)
