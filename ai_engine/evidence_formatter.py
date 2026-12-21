"""Select evidence eligible for prompting; never modify approved text."""
import re

CATEGORIES = {'tajweed', 'story', 'emotion'}
VERSE_COUNTS = (40,46,42,29,19,36,25,22,17,19,26,30,20,15,21,11,8,8,19,5,8,8,11,11,8,3,9,5,4,7,3,6,3,5,4,5,6)


def valid_verse_id(value):
    if not isinstance(value, str) or not re.fullmatch(r'[0-9]{1,3}:[0-9]{1,3}', value):
        return False
    s, a = map(int, value.split(':'))
    return 78 <= s <= 114 and 1 <= a <= VERSE_COUNTS[s-78] and value == f'{s}:{a}'


def format_evidence(records, category, verse_id=None):
    if category not in CATEGORIES:
        raise ValueError('Unknown evidence category')
    if verse_id is not None and not valid_verse_id(verse_id):
        raise ValueError('Invalid or outside Juz 30 verse_id')
    if not isinstance(records, list):
        raise TypeError('records must be a list')
    selected = []
    seen = set()
    for row in records:
        if not isinstance(row, dict) or row.get('category') != category:
            continue
        if row.get('language') not in {'en', 'ms'}:
            continue
        rid, sid, text = (row.get(k) for k in ('record_id','source_id','snippet'))
        if not all(isinstance(x, str) and x.strip() for x in (rid,sid,text)):
            continue
        if rid in seen:
            continue
        ids = row.get('verse_ids')
        if not isinstance(ids, list) or not all(valid_verse_id(x) for x in ids):
            continue
        if not ids:
            continue
        if verse_id is not None and verse_id not in ids:
            continue
        mock = rid.startswith('MOCK-') and sid.startswith('MOCK-')
        if row.get('verified') is not True or mock:
            continue
        # Do not strip, translate, or rewrite source passages.
        selected.append({'record_id':rid, 'source_id':sid, 'category':category,
                         'verse_ids':list(ids), 'language':row['language'],
                         'snippet':text, 'verified':row['verified']})
        seen.add(rid)
    return selected
