"""Print the plain text of given article ids from a Fedlex HTML file (footnote refs dropped)."""
import html, re, sys
from pathlib import Path

def article(src, aid):
    i = src.find(f'<article id="{aid}"')
    if i < 0: return ''
    depth, j = 0, i
    for m in re.finditer(r'<(/?)article\b', src[i:]):
        depth += -1 if m.group(1) else 1
        if depth == 0: j = i + m.end(); break
    s = src[i:j]
    s = re.split(r'<div class="footnotes"', s)[0]
    s = re.sub(r'<sup><a [^>]*>.*?</a></sup>', '', s, flags=re.S)       # footnote refs
    s = re.sub(r'<sup>(\d+(?:bis|ter|quater|quinquies)?)</sup>', r'\n(\1) ', s)  # paragraph numbers
    s = re.sub(r'<sup>([^<]*)</sup>', r'\1', s)                                     # 13e, 1er ...
    s = re.sub(r'</?(p|dt|h6|h5|br|div)[^>]*>', '\n', s)
    s = re.sub(r'<dd[^>]*>', ' ', s)
    s = re.sub(r'<[^>]+>', '', s)
    s = html.unescape(s).replace('\xa0', ' ')
    s = re.sub(r'[ \t]+', ' ', s)
    s = re.sub(r'\n\s*', '\n', s).strip()
    s = re.sub(r'\n([a-z]\.|[a-z]bis\.) \n?', r'\n\1 ', s)
    return s

src = Path(sys.argv[1]).read_text(encoding='utf-8')
for k in sys.argv[2:]:
    print(f'=== {k}\n{article(src, k)}\n')
