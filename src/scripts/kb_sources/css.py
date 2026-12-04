"""Fetch a CSS page (DE URL) and its FR/IT versions via hreflang; print url and main text as JSON."""
import html, json, re, subprocess, sys

def get(url):
    return subprocess.run(['curl', '-sSL', '-m', '40', url], capture_output=True, text=True).stdout

def text(page):
    m = re.search(r'<main.*?</main>', page, re.S)
    s = m.group(0) if m else page
    s = re.sub(r'<(script|style|nav|svg|noscript|form)[^>]*>.*?</\1>', '', s, flags=re.S)
    def table(m):
        rows = []
        for tr in re.findall(r'<tr.*?</tr>', m.group(0), re.S):
            cells = [re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', c))).strip()
                     for c in re.findall(r'<t[dh][^>]*>(.*?)</t[dh]>', tr, re.S)]
            rows.append('| ' + ' | '.join(cells) + ' |')
        return '\n' + '\n'.join(rows) + '\n'
    s = re.sub(r'<table.*?</table>', table, s, flags=re.S)
    s = re.sub(r'</(p|h[1-6]|li|div|tr)>', '\n', s)
    s = re.sub(r'<h([1-6])[^>]*>', lambda m: '\n' + '#' * (int(m.group(1)) + 1) + ' ', s)
    s = re.sub(r'<li[^>]*>', '- ', s)
    s = re.sub(r'<[^>]+>', '', s)
    s = html.unescape(s).replace('\xa0', ' ').replace('­', '')
    s = re.sub(r'[ \t]+', ' ', s)
    s = re.sub(r'\n\s*\n+', '\n', s).strip()
    s = re.sub(r'\n-\s*\n', '\n', s)
    return s

page = get(sys.argv[1])
out = {'de': {'url': sys.argv[1], 'text': text(page)}}
for lang in ('fr', 'it'):
    m = re.search(rf'hreflang="{lang}" href="([^"]+)"', page)
    if m:
        out[lang] = {'url': m.group(1), 'text': text(get(m.group(1)))}
print(json.dumps(out, ensure_ascii=False, indent=1))
