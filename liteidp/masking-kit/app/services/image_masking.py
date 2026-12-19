import asyncio
import base64
import hashlib
import io
import os
import time
from collections import defaultdict

from PIL import Image, ImageDraw, ImageOps

from app.models.image_masking import DetectionSettings, Region
from app.services.masking_layout import layout_blocks, normalized, reading_rows, rule_blocks
from app.services.masking_providers import OCRProvider
from app.services.masking_rules import BUILTINS

MAX_BYTES = int(os.getenv('MASKING_MAX_BYTES', str(20 * 1024 * 1024)))
MAX_PIXELS = int(os.getenv('MASKING_MAX_PIXELS', '12000000'))


def decode(raw):
    if len(raw) > MAX_BYTES:
        raise ValueError('file too large')
    with Image.open(io.BytesIO(raw)) as src:
        if src.format not in ('PNG', 'JPEG', 'WEBP') or getattr(src, 'n_frames', 1) != 1:
            raise ValueError('unsupported image')
        if src.width * src.height > MAX_PIXELS:
            raise ValueError('pixel limit')
        src = ImageOps.exif_transpose(src).convert('RGBA')
        canvas = Image.new('RGBA', src.size, 'white')
        canvas.alpha_composite(src)
        return canvas.convert('RGB')


def png(image):
    clean = Image.new('RGB', image.size)
    clean.paste(image)
    buf = io.BytesIO()
    clean.save(buf, format='PNG')
    return buf.getvalue()


def in_image(box, image):
    x, y, right, bottom = box
    return 0 <= x < right <= image.width and 0 <= y < bottom <= image.height


def render(image, regions):
    result = image.copy()
    draw = ImageDraw.Draw(result)
    for region in regions:
        x, y, right, bottom = region.bbox
        if not in_image(region.bbox, image):
            raise ValueError('invalid region')
        draw.rectangle((x, y, right - 1, bottom - 1), fill='black')
    return png(result)


def deterministic(blocks, rules, settings):
    rows = reading_rows(blocks)
    for block_id, rid, category in rule_blocks(rows, rules):
        yield block_id, rid, category, 'rule'
    medical = settings.medical_layout or any(r.category in {'patient_id', 'diagnosis', 'disease_code', 'medical'} for r in rules)
    for block_id, rid, category in layout_blocks(rows, medical, settings.sensitivity):
        if settings.mode != 'fast' or category in {'person_name', 'account_number', 'identity_number', 'phone'}:
            yield block_id, rid, category, 'layout'


class MaskingEngine:
    def __init__(self, ocr: OCRProvider, llm=None, ner=None):
        self.ocr = ocr
        self.llm = llm
        self.ner = ner

    async def run(self, raw, policy, include_image=True, settings=None):
        settings = settings or DetectionSettings()
        start = time.monotonic()
        original = await asyncio.to_thread(decode, raw)
        crop = settings.crop
        if crop and (include_image or not in_image(crop, original)):
            raise ValueError('invalid detection crop')
        image = original.crop(crop) if crop else original
        ocr_start = time.monotonic()
        blocks = await self.ocr.recognize(image)
        ocr_ms = round((time.monotonic() - ocr_start) * 1000)
        by_id = {b.id: b for b in blocks}
        if len(blocks) > 2000 or len(by_id) != len(blocks):
            raise ValueError('invalid OCR blocks')
        if any(not in_image(b.bbox, image) for b in blocks):
            raise ValueError('invalid OCR geometry')

        rules = BUILTINS + policy.rules
        semantic = {r.id: r for r in rules if r.type == 'semantic'}
        warnings = []
        if not blocks:
            warnings.append('no_ocr_blocks')
        if any(b.confidence < .75 for b in blocks):
            warnings.append('low_ocr_confidence')
        if settings.mode == 'legacy' and semantic and not policy.enable_text_llm:
            warnings.append('semantic_detection_disabled')
        if settings.mode in ('fast', 'balanced') and any(r.type == 'semantic' for r in policy.rules):
            warnings.append('semantic_detection_disabled')
        text = settings.mode == 'semantic' or (settings.mode == 'legacy' and policy.enable_text_llm)
        vision = settings.vision or (settings.mode == 'legacy' and policy.enable_vision_llm)
        hits = defaultdict(lambda: (set(), set()))
        rule_task = asyncio.to_thread(lambda: list(deterministic(blocks, rules, settings)))

        async def classify(source, provider):
            if provider is None or (hasattr(provider, 'vision_model') and not (
                provider.vision_model if source == 'vision_llm' else provider.text_model
            )):
                warnings.append(source + '_unavailable')
                return []
            try:
                payload = await asyncio.to_thread(png, image) if source == 'vision_llm' else None
                selections = await asyncio.wait_for(provider.classify(blocks, list(semantic.values()), payload), 70)
                found = []
                for s in selections:
                    if s.rule_id in semantic and s.block_id in by_id:
                        key = s.block_id
                    elif (s.rule_id in semantic and source == 'vision_llm' and s.bbox
                          and in_image(s.bbox, image)):
                        key = s.bbox
                    else:
                        warnings.append(source + '_invalid_selection')
                        continue
                    found.append((key, s.rule_id, semantic[s.rule_id].category, source))
                return found
            except Exception:
                warnings.append(source + '_failed')
                return []

        tasks = [rule_task]
        if text:
            tasks.append(classify('text_llm', self.llm))
        if vision:
            tasks.append(classify('vision_llm', self.llm))
        if self.ner and settings.mode in ('balanced', 'semantic'):
            tasks.append(classify('ner', self.ner))

        for found in await asyncio.gather(*tasks):
            for key, rid, category, source in found:
                sources, ids = hits[key, category]
                sources.add(source)
                ids.add(rid)

        groups = {}
        regions = []
        padding = policy.padding_px
        dx, dy = crop[:2] if crop else (0, 0)
        for (key, category), (sources, ids) in hits.items():
            block = by_id[key] if isinstance(key, int) else None
            x, y, right, bottom = block.bbox if block else key
            group = groups.setdefault(normalized(block.text).strip().casefold(), len(groups) + 1) if block else None
            polygon = [(p[0]+dx, p[1]+dy) for p in block.polygon] if block and block.polygon else None
            regions.append(Region(
                id=f'mask-{len(regions)+1}',
                bbox=(max(0, x-padding)+dx, max(0, y-padding)+dy,
                      min(image.width, right+padding)+dx, min(image.height, bottom+padding)+dy),
                category=category, sources=sorted(sources), rule_ids=sorted(ids),
                block_group=group, ocr_confidence=block.confidence if block else None,
                coverage='ocr_block' if block else 'vision_box', polygon=polygon,
                mandatory=bool(sources & {'rule', 'layout'} and any(r.startswith('builtin.') or r == 'image.layout.account_number' for r in ids)),
            ))
        result = {
            'status': 'partial' if warnings or crop else 'completed',
            'requires_review': True,
            'image': {'width': original.width, 'height': original.height, 'coordinate_system': 'pixel_xyxy_exclusive',
                      'sha256': hashlib.sha256(raw).hexdigest()},
            'regions': [region.model_dump() for region in regions],
            'warnings': sorted(set(warnings + (['crop_only'] if crop else []))),
            'elapsed_ms': round((time.monotonic()-start)*1000),
            'ocr_ms': ocr_ms,
        }
        if include_image:
            result['masked_image_base64'] = base64.b64encode(await asyncio.to_thread(render, image, regions)).decode()
        return result


def render_plan(raw, plan):
    image = decode(raw)
    for region in plan:
        x, y, right, bottom = box = region['bbox']
        if not in_image(box, image):
            raise ValueError('invalid region')
        width, height = right-x, bottom-y
        fill = region['color']
        layer = Image.new('RGB', (width, height), fill)
        draw = ImageDraw.Draw(layer)
        contrast = '#111111' if int(fill[1:], 16) > 0x888888 else '#ffffff'
        if region['style'] == 'pattern':
            for col in range(5, width, 12):
                draw.rectangle((col, 0, col+2, height-1), fill=contrast)
        if region['style'] == 'label' and width >= 12 and height >= 10:
            paint_label(draw, region['category'], width, height, contrast)
        mask = None
        if region['shape'] != 'rectangle':
            mask = Image.new('1', layer.size)
            shape = ImageDraw.Draw(mask)
            if region['shape'] == 'ellipse':
                shape.ellipse((0, 0, width-1, height-1), fill=1)
            elif region['shape'] == 'polygon':
                points = region['points'] or [[.5, 0], [1, .3], [.8, 1], [.2, 1], [0, .3]]
                shape.polygon([(round(px*(width-1)), round(py*(height-1))) for px, py in points], fill=1)
            else:
                raise ValueError('invalid shape')
        image.paste(layer, (x, y), mask)
    return png(image)


def paint_label(draw, label, width, height, color):
    from PIL import ImageFont

    size = min(18, height-4)
    try:
        font = ImageFont.truetype(os.getenv('MASKING_LABEL_FONT', 'malgun.ttf'), size)
    except OSError:
        font = ImageFont.load_default(size=size)
        label = label if label.isascii() else 'Mask'
    while label and draw.textlength(label, font=font) > width-6:
        label = label[:-1]
    if label:
        draw.text((3, height//2), label, font=font, fill=color, anchor='lm')
