import asyncio
import base64
import hashlib
import io
import json
import math
import os
import time
from collections import defaultdict

from PIL import Image, ImageDraw, ImageOps

from app.models.image_masking import DetectionSettings, Region
from app.services.masking_codes import locate_codes
from app.services.masking_layout import layout_blocks, layout_padding, normalized, reading_rows, rule_blocks
from app.services.masking_providers import OCRProvider
from app.services.masking_rules import BUILTINS

MAX_BYTES = int(os.getenv('MASKING_MAX_BYTES', str(20 * 1024 * 1024)))
MAX_PIXELS = int(os.getenv('MASKING_MAX_PIXELS', '12000000'))
OCR_MAX_SIDE = max(0, int(os.getenv('MASKING_OCR_MAX_SIDE', '0')))


FORMATS = {'image/png': 'PNG', 'image/jpeg': 'JPEG', 'image/webp': 'WEBP'}


def decode(raw, media_type=None):
    if len(raw) > MAX_BYTES:
        raise ValueError('file too large')
    with Image.open(io.BytesIO(raw)) as src:
        if (src.format not in FORMATS.values() or (media_type and FORMATS.get(media_type) != src.format)
                or getattr(src, 'n_frames', 1) != 1):
            raise ValueError('unsupported image')
        if src.width * src.height > MAX_PIXELS:
            raise ValueError('pixel limit')
        upright = ImageOps.exif_transpose(src) if 2 <= src.getexif().get(274, 1) <= 8 else src
        if 'A' in upright.getbands() or 'transparency' in upright.info:
            rgba = upright.convert('RGBA')
            flattened = Image.new('RGB', rgba.size, 'white')
            flattened.paste(rgba, mask=rgba.getchannel('A'))
        else:
            flattened = upright.convert('RGB')
        flattened.info.clear()
        return flattened


def png(image):
    if image.info:
        image = image.copy()
        image.info.clear()
    buf = io.BytesIO()
    image.save(buf, format='PNG')
    return buf.getvalue()


def in_image(box, image):
    x, y, right, bottom = box
    return 0 <= x < right <= image.width and 0 <= y < bottom <= image.height


def render(image, regions):
    result = image.copy()
    draw = ImageDraw.Draw(result)
    for box in dict.fromkeys(region.bbox for region in regions):
        x, y, right, bottom = box
        if not in_image(box, image):
            raise ValueError('invalid region')
        draw.rectangle((x, y, right - 1, bottom - 1), fill='black')
    return png(result)


def restore_ocr_boxes(blocks, working_size, output_size):
    sx, sy = (target/source for source, target in zip(working_size, output_size, strict=True))
    def scale_box(box):
        x, y, right, bottom = box
        return math.floor(x*sx), math.floor(y*sy), math.ceil(right*sx), math.ceil(bottom*sy)

    return [block.model_copy(update={
        "bbox": scale_box(block.bbox),
        "polygon": [(x*sx, y*sy) for x, y in block.polygon] if block.polygon else None,
        "word_boxes": [scale_box(box) for box in block.word_boxes],
    }) for block in blocks]


def review_geometry(blocks, dx, dy, include_text=False):
    # Leave room for one box per OCR block if the engine yields many words.
    remaining = 2000 - len(blocks)
    geometry = []
    for block in blocks:
        use_words = bool(block.word_boxes and len(block.word_boxes) - 1 <= remaining)
        boxes = block.word_boxes if use_words else [block.bbox]
        remaining -= len(boxes) - 1
        for index, (x, y, right, bottom) in enumerate(boxes):
            entry = {
                "id": len(geometry) + 1,
                "bbox": [x + dx, y + dy, right + dx, bottom + dy],
                "kind": "word" if use_words else "block",
                "confidence": block.confidence,
            }
            if include_text:
                value = block.word_texts[index] if use_words and index < len(block.word_texts) else (
                    None if use_words else block.text
                )
                if value:
                    entry["text"] = value[:512]
            geometry.append(entry)
    return geometry


def deterministic(blocks, rules, settings, *, layout_only=False):
    rows = reading_rows(blocks)
    if not layout_only:
        for block_id, rid, category in rule_blocks(rows, rules):
            yield block_id, rid, category, 'rule'
    medical = settings.medical_layout or any(r.category in {'patient_id', 'diagnosis', 'disease_code', 'medical'} for r in rules)
    for block_id, rid, category in layout_blocks(rows, medical, settings.sensitivity):
        if settings.mode != 'fast' or category in {'person_name', 'account_number', 'identity_number', 'phone'}:
            yield block_id, rid, category, 'layout'


class MaskingEngine:
    def __init__(self, ocr: OCRProvider, llm=None, ner=None, shared=None):
        self.ocr = ocr
        self.llm = llm
        self.ner = ner
        self.shared = shared

    async def run(self, raw, policy, include_image=True, settings=None, media_type=None, shared_policy=None):
        settings = settings or DetectionSettings()
        start = time.monotonic()
        original = await asyncio.to_thread(decode, raw, media_type)
        decode_ms = round((time.monotonic()-start)*1000)
        crop = settings.crop
        if crop and (include_image or not in_image(crop, original)):
            raise ValueError('invalid detection crop')
        image = original.crop(crop) if crop else original
        ocr_start = time.monotonic()
        working = image
        limited = OCR_MAX_SIDE and max(image.size) > OCR_MAX_SIDE
        if limited:
            factor = OCR_MAX_SIDE / max(image.size)
            target = tuple(max(1, round(side*factor)) for side in image.size)
            working = await asyncio.to_thread(image.resize, target, Image.Resampling.LANCZOS)
        blocks = await self.ocr.recognize(working)
        if limited:
            blocks = restore_ocr_boxes(blocks, working.size, image.size)
        ocr_ms = round((time.monotonic() - ocr_start) * 1000)
        by_id = {b.id: b for b in blocks}
        if len(blocks) > 2000 or len(by_id) != len(blocks):
            raise ValueError('invalid OCR blocks')
        if any(not in_image(b.bbox, image) for b in blocks):
            raise ValueError('invalid OCR geometry')

        if shared_policy is not None and self.shared is None:
            raise RuntimeError("Shared Masking Core unavailable")
        shared = shared_policy is not None
        rules = BUILTINS + policy.rules
        semantic = {r.id: r for r in rules if r.type == 'semantic'}
        warnings = ['ocr_downscaled'] if limited else []
        if not blocks:
            warnings.append('no_ocr_blocks')
        if any(b.confidence < .75 for b in blocks):
            warnings.append('low_ocr_confidence')
        if not shared and settings.mode == 'legacy' and semantic and not policy.enable_text_llm:
            warnings.append('semantic_detection_disabled')
        if not shared and settings.mode in ('fast', 'balanced') and any(r.type == 'semantic' for r in policy.rules):
            warnings.append('semantic_detection_disabled')
        text = not shared and (settings.mode == 'semantic' or (settings.mode == 'legacy' and policy.enable_text_llm))
        vision = settings.vision or (settings.mode == 'legacy' and policy.enable_vision_llm)
        hits = defaultdict(lambda: (set(), set()))
        def timed_rules():
            begin = time.monotonic()
            result = list(deterministic(blocks, rules, settings, layout_only=shared))
            return result, round((time.monotonic()-begin)*1000)

        rule_task = asyncio.to_thread(timed_rules)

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

        async def codes():
            try:
                boxes = await asyncio.to_thread(locate_codes, image)
                return [(box, "image.layout." + category, category, "code") for category, box in boxes]
            except (ImportError, AttributeError):
                warnings.append("code_detector_unavailable")
            except Exception:
                warnings.append("code_detector_failed")
            return []

        tasks = [rule_task]
        if settings.codes:
            tasks.append(codes())
        if text:
            tasks.append(classify('text_llm', self.llm))
        if vision:
            tasks.append(classify('vision_llm', self.llm))
        if self.ner and not shared and settings.mode in ('balanced', 'semantic'):
            tasks.append(classify('ner', self.ner))

        if shared:
            tasks.append(self.shared([b for row in reading_rows(blocks) for b in row], image.size, shared_policy, settings))
        (detected, rules_ms), *other_detections = await asyncio.gather(*tasks)
        shared_meta = {}
        if shared:
            common_regions, common_warnings = other_detections.pop()
            warnings.extend(common_warnings)
            for region in common_regions:
                key = (int(region["block_ids"][0]), region["category"])
                sources, ids = hits[key]
                sources.update(region["sources"])
                ids.update(region["rule_ids"])
                prior = shared_meta.get(key)
                if not prior or (region["mandatory"], region["confidence_score"]) > (prior["mandatory"], prior["confidence_score"]):
                    shared_meta[key] = region
        for found in [detected, *other_detections]:
            for key, rid, category, source in found:
                sources, ids = hits[key, category]
                sources.add(source)
                ids.add(rid)

        groups = {}
        regions = []
        dx, dy = crop[:2] if crop else (0, 0)
        for (key, category), (sources, ids) in hits.items():
            block = by_id[key] if isinstance(key, int) else None
            x, y, right, bottom = block.bbox if block else key
            padding = 0 if 'code' in sources else layout_padding(block, policy.padding_px)
            group = groups.setdefault(normalized(block.text).strip().casefold(), len(groups) + 1) if block else None
            polygon = [(p[0]+dx, p[1]+dy) for p in block.polygon] if block and block.polygon else None
            common = shared_meta.get((key, category), {})
            regions.append(Region(
                id=f'mask-{len(regions)+1}',
                bbox=(max(0, x-padding)+dx, max(0, y-padding)+dy,
                      min(image.width, right+padding)+dx, min(image.height, bottom+padding)+dy),
                category=category, sources=sorted(sources), rule_ids=sorted(ids),
                block_group=group, ocr_confidence=block.confidence if block else None,
                coverage='ocr_block' if block else 'code_box' if 'code' in sources else 'vision_box', polygon=polygon,
                confidence_type=common.get('confidence_type'), confidence_score=common.get('confidence_score'),
                mandatory=common.get('mandatory', False) or 'code' in sources or bool(sources & {'rule', 'layout'} and any(r.startswith('builtin.') or r == 'image.layout.account_number' for r in ids)),
            ))
        result = {
            'status': 'partial' if warnings or crop else 'completed',
            'requires_review': True,
            'image': {'width': original.width, 'height': original.height, 'coordinate_system': 'pixel_xyxy_exclusive',
                      'sha256': hashlib.sha256(raw).hexdigest()},
            'regions': [region.model_dump() for region in regions],
            'ocr_blocks': review_geometry(blocks, dx, dy, settings.include_ocr_text),
            'effective_policy_digest': hashlib.sha256(json.dumps(shared_policy, sort_keys=True).encode()).hexdigest() if shared else None,
            'warnings': sorted(set(warnings + (['crop_only'] if crop else []))),
            'elapsed_ms': round((time.monotonic()-start)*1000),
            'ocr_ms': ocr_ms, 'decode_ms': decode_ms, 'rules_ms': rules_ms,
        }
        if include_image:
            render_start = time.monotonic()
            masked = await asyncio.to_thread(render, image, regions)
            result['render_ms'] = round((time.monotonic()-render_start)*1000)
            encoding_start = time.monotonic()
            result['masked_image_base64'] = await asyncio.to_thread(lambda: base64.b64encode(masked).decode('ascii'))
            result['base64_ms'] = round((time.monotonic()-encoding_start)*1000)
            result['elapsed_ms'] = round((time.monotonic()-start)*1000)
        return result


def render_plan(raw, plan, media_type=None):
    image = decode(raw, media_type)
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
