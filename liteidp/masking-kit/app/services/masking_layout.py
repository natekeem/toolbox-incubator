"""Map normalized text and nearby field values back to complete OCR blocks."""
import unicodedata

import regex

from app.services.masking_rules import spans


def normalized(text):
    return ''.join(
        c for c in unicodedata.normalize('NFKC', text) if unicodedata.category(c) != 'Cf'
    )


def reading_rows(blocks):
    rows = []
    for block in sorted(blocks, key=lambda b: (b.bbox[1], b.bbox[0], b.id)):
        _, top, _, bottom = block.bbox
        for row in reversed(rows):
            _, y, _, end = row[0].bbox
            if min(end, bottom) - max(y, top) >= min(end - y, bottom - top) * .55:
                row.append(block)
                break
        else:
            rows.append([block])
    return [sorted(row, key=lambda b: b.bbox[0]) for row in rows]


def rule_blocks(rows, rules):
    blocks = [block for row in rows for block in row]
    offsets = []
    position = 0
    pieces = []
    for block in blocks:
        phrase = normalized(block.text)
        pieces.append(phrase)
        offsets.append((position, position + len(phrase), block.id))
        position += len(phrase) + 1
    for start, end, rule_id, category in spans('\n'.join(pieces), rules):
        for left, right, block_id in offsets:
            if left >= end:
                break
            if start < right and left < right:
                yield block_id, rule_id, category


# Existing semantic rules supply the canonical name and ID categories.
FIELDS = {
    'person_name': (r'예금주|고객명|성명|이름|환자명|수취인|account\s*holder|patient\s*name|customer\s*name|full\s*name',
                    r'(?:[가-힣]{2,8}(?:\s*(?:님|씨))?|[A-Za-z][A-Za-z .\x27-]{1,60})'),
    'account_number': (r'계좌\s*번호|계좌\s*No\.?|account\s*(?:number|no\.?|#)|iban',
                       r'(?:[A-Z]{2}\d{2}[\d A-Z]{8,30}|[\d\s-]{8,30})'),
    'identity_number': (r'주민\s*등록\s*번호|주민\s*번호|resident\s*(?:id|number)', r'[\d\s-]{13,21}'),
    'phone': (r'전화\s*번호|연락처|휴대\s*전화|phone(?:\s*number)?|mobile', r'\+?[\d ()-]{8,20}'),
    'address': (r'(?:환자\s*)?주소|address', r'.{4,120}'),
    'patient_id': (r'환자\s*번호|환자\s*ID|patient\s*(?:number|id)', r'[\w -]{2,32}'),
    'diagnosis': (r'진단명|상병명|diagnosis', r'.{2,80}'),
    'disease_code': (r'질병\s*코드|상병\s*코드|icd(?:-10)?', r'[A-Z]\d{2}(?:\.[A-Z0-9]{1,4})?'),
}
FIELD_PATTERN = regex.compile(
    r'^\s*(?P<label>' + '|'.join(label for label, _ in FIELDS.values())
    + r')(?=\s|[:=：]|$|[가-힣\d])\s*[:=]?\s*(?P<value>.*)$', regex.IGNORECASE
)
MEDICAL = {'patient_id', 'diagnosis', 'disease_code'}
RULE_IDS = {'person_name': 'builtin.person', 'identity_number': 'builtin.identity', 'phone': 'builtin.phone'}


def layout_blocks(rows, medical=False, sensitivity='normal'):
    parsed = {}
    for row in rows:
        for block in row:
            match = FIELD_PATTERN.fullmatch(normalized(block.text))
            if match:
                category = next(cat for cat, (label, _) in FIELDS.items()
                                if regex.fullmatch(label, match['label'], regex.I))
                parsed[block.id] = (category, match['value'].strip())

    def matches(category, value):
        if category in ('account_number', 'identity_number', 'phone') and sum(c.isdecimal() for c in value) < 8:
            return False
        return bool(regex.fullmatch(FIELDS[category][1], value, regex.I))

    for index, row in enumerate(rows):
        for i, label in enumerate(row):
            if label.id not in parsed:
                continue
            category, inline = parsed[label.id]
            if category in MEDICAL and not medical:
                continue
            rid = RULE_IDS.get(category, f'image.layout.{category}')
            if inline and matches(category, inline):
                yield label.id, rid, category
                # A numeric continuation still needs coverage when the prefix is valid alone.
                if category not in ('account_number', 'identity_number', 'address'):
                    continue
            left, top, right, bottom = label.bbox
            height = bottom - top
            following = []
            edge = right
            gap = {'low': 7, 'normal': 9, 'high': 12}[sensitivity]
            if category in ('person_name', 'account_number', 'identity_number', 'phone'):
                gap = max(gap, 9)
            for candidate in row[i+1:]:
                if candidate.id in parsed or candidate.bbox[0] - edge > height * gap:
                    break
                following.append(candidate)
                edge = candidate.bbox[2]
                if len(following) == 3:
                    break
            left_neighbor = max((b.bbox[0] for b in row[:i] if b.id in parsed), default=-1)
            right_neighbor = min((b.bbox[0] for b in row[i+1:] if b.id in parsed), default=float('inf'))
            below = []
            for next_row in rows[index+1:index+3]:
                for candidate in next_row:
                    x, y, end, _ = candidate.bbox
                    if (candidate.id not in parsed and left_neighbor < x < right_neighbor
                            and x <= right + height and end > left - height * .5
                            and 0 <= y - bottom <= height * (4 if sensitivity == 'high' else 2.5)):
                        below.append(candidate)
                        break
                if below and category not in ('account_number', 'identity_number', 'address'):
                    break
            continuation = []
            if following and category in ('account_number', 'identity_number', 'address'):
                anchor = following[0].bbox[0]
                edge = following[-1].bbox[3]
                for next_row in rows[index+1:index+3]:
                    adjacent = next((b for b in next_row if b.id not in parsed
                                     and abs(b.bbox[0] - anchor) <= height
                                     and 0 <= b.bbox[1] - edge <= height * 1.3), None)
                    if not adjacent or any(b.id in parsed for b in next_row):
                        break
                    continuation.append(adjacent)
                    edge = adjacent.bbox[3]
            for candidates in (following + continuation, below):
                if not candidates or (inline and category not in ('account_number', 'identity_number', 'address')):
                    continue
                accepted = []
                prefix = [inline] if inline else []
                for candidate in candidates:
                    prefix.append(normalized(candidate.text).strip())
                    if matches(category, ' '.join(prefix)):
                        accepted = list(prefix)
                    if category not in ('account_number', 'identity_number', 'address'):
                        break
                if accepted:
                    if inline:
                        yield label.id, rid, category
                    for candidate in candidates[:len(accepted) - bool(inline)]:
                        yield candidate.id, rid, category
                    break
