"""Rebuild library/books.json from an export of the private library store.

Usage: python3 tools/build_library.py EXPORT_DIR [EXTRA_QUOTES_JSON]
EXPORT_DIR holds books/, sums/, quotes/, thumbs/ (one JSON file per document).
Public-copy rules: no personal fields, no low-confidence AI summaries,
covers downscaled to 110px JPEG.
"""
import base64, datetime, glob, io, json, os, re, sys
from PIL import Image

src = sys.argv[1]
extra = sys.argv[2] if len(sys.argv) > 2 else None
out_path = os.path.join(os.path.dirname(__file__), '..', 'library', 'books.json')

def load(sub):
    return {os.path.basename(f)[:-5]: json.load(open(f, encoding='utf-8'))
            for f in glob.glob(os.path.join(src, sub, '*.json'))}

B, S, T, Q = load('books'), load('sums'), load('thumbs'), load('quotes')
BAD = ['자료가 부족', '확인하지 못', '제공된', '검색 결과', '확인되지 않', '정보가 없',
       '알 수 없', '확인할 수 없', '직접 확인']

def clean_summary(s, basis):
    if not s or basis == 'limited':
        return ''
    lines = []
    for l in s.split('\n'):
        if l.strip().startswith('(') and '자료' in l:
            continue
        if l.startswith('###') or not l.strip():
            lines.append(l); continue
        sents = [x for x in re.split(r'(?<=[.다요])\s+', l) if not any(w in x for w in BAD)]
        if sents:
            lines.append(' '.join(sents))
    secs = re.split(r'(?=^### )', '\n'.join(lines), flags=re.M)
    secs = [x for x in secs if x.strip() and (not x.startswith('###') or ('\n' in x and x.split('\n', 1)[-1].strip()))]
    out = '\n'.join(secs).strip().replace('�', '')
    return out if len(out) >= 120 else ''

def cover(i):
    t = (T.get(i) or {}).get('t', '')
    if not t.startswith('data:image'):
        return ''
    try:
        im = Image.open(io.BytesIO(base64.b64decode(t.split(',', 1)[1]))).convert('RGB')
        w = 110; h = max(1, int(im.height * w / im.width))
        im = im.resize((w, h), Image.LANCZOS)
        bb = io.BytesIO(); im.save(bb, 'JPEG', quality=58, optimize=True, progressive=True)
        return 'data:image/jpeg;base64,' + base64.b64encode(bb.getvalue()).decode()
    except Exception:
        return ''

books = []
for i, b in B.items():
    info = b.get('info') or {}
    books.append({
        'id': i, 't': b.get('title', ''), 'st': b.get('subtitle', ''), 'a': b.get('author', ''),
        'pb': b.get('publisher', ''), 'c': b.get('category', ''), 'tg': b.get('tags', []),
        'y': (info.get('pubDate') or '')[:4], 'pg': info.get('pages', ''), 'ot': info.get('originalTitle', ''),
        'rd': b.get('reviewDate') or b.get('wpDate') or '',
        'u': b.get('wpUrl') or b.get('reviewUrl') or '',
        'pk': 1 if b.get('pick') else 0, 'tr': 1 if b.get('toRead') else 0,
        'cv': cover(i), 's': clean_summary((S.get(i) or {}).get('s', ''), b.get('summaryBasis')),
    })
books.sort(key=lambda x: x['rd'] or '0000', reverse=True)

ids = {b['id'] for b in books}
by_title = {b['t']: b['id'] for b in books}
qsrc = list(Q.values()) + (json.load(open(extra, encoding='utf-8')) if extra else [])
quotes = []
for q in qsrc:
    bid = q.get('bookId') or ''
    if bid not in ids:
        bid = by_title.get(q.get('book', ''), '')
    quotes.append({'b': q.get('book', ''), 'bid': bid, 't': (q.get('text') or q.get('raw') or '').strip(),
                   'p': str(q.get('page', '') or ''), 'd': q.get('srcDate', '') or '', 'm': q.get('mark', '')})
quotes.sort(key=lambda x: x['d'], reverse=True)
for b in books:
    b['qn'] = sum(1 for q in quotes if q['bid'] == b['id'])

today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).date().isoformat()
json.dump({'books': books, 'quotes': quotes, 'updated': today},
          open(out_path, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
print(f'{len(books)} books, {len(quotes)} quotes, {sum(1 for b in books if b["s"])} summaries, updated {today}')
