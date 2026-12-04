"""Fetch a BAG page (DE URL) plus its FR and IT versions; print url, last update and main text as JSON."""
import html, json, re, subprocess, sys

def get(url):
    r = subprocess.run(['curl', '-sSL', '-m', '40', '-w', '\n%{http_code}', url], capture_output=True, text=True)
    body, _, code = r.stdout.rpartition('\n')
    return body, code

def text(page):
    m = re.search(r'<main.*?</main>', page, re.S)
    s = m.group(0) if m else page
    s = re.sub(r'<(script|style|nav|svg)[^>]*>.*?</\1>', '', s, flags=re.S)
    s = re.sub(r'</(p|h[1-6]|li|div|tr)>', '\n', s)
    s = re.sub(r'<h([1-6])[^>]*>', lambda m: '\n' + '#' * (int(m.group(1)) + 1) + ' ', s)
    s = re.sub(r'<li[^>]*>', '- ', s)
    s = re.sub(r'<[^>]+>', '', s)
    s = html.unescape(s).replace('\xa0', ' ')
    s = re.sub(r'[ \t]+', ' ', s)
    s = re.sub(r'\n\s*\n+', '\n', s).strip()
    s = s.split('Weitere Informationen')[0].split('Informations complémentaires')[0].split('Ulteriori informazioni')[0]
    return s.strip()

def dates(page):
    return sorted(set(re.findall(r'20\d\d-\d\d-\d\dT\d\d:\d\d', page)))[-1:]  # newest timestamp in the page data

out = {}
de_url = sys.argv[1]
page, code = get(de_url)
out['de'] = {'url': de_url, 'code': code, 'updated': dates(page), 'text': text(page)}
for slug in re.findall(r'\{"lang":\d+,"slug":\d+\},"([a-z0-9-]+)"', page):
    for lang in ('fr', 'it'):
        if lang in out: continue
        url = f'https://www.bag.admin.ch/{lang}/{slug}'
        p, c = get(url)
        if c == '200' and f'lang="{lang}' in p:
            out[lang] = {'url': url, 'code': c, 'updated': dates(p), 'text': text(p)}
            break
print(json.dumps(out, ensure_ascii=False, indent=1))
