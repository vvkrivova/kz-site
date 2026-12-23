"""Final SEO build step. Run AFTER tools/build.py (RU/EN generation and clean URLs).
Python 3, standard library only. Operates on public HTML and sitemap, never PHP.
"""
import argparse
import hashlib
import html
import json
import re
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree as ET
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from langs import BY_CODE, DEFAULT, ENABLED, OTHERS  # реестр языков data/i18n/languages.json (21.12.2026)

SITE = 'https://tianway.kg/'
SM = 'http://www.sitemaps.org/schemas/sitemap/0.9'
XH = 'http://www.w3.org/1999/xhtml'
BLOCK = re.compile(r'\n?  <!-- TW SEO JSON-LD -->.*?<!-- /TW SEO JSON-LD -->\n?', re.S)

class Head(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.metas = []
        self.links = []
        self.feed(text.split('</head>', 1)[0])
    def handle_starttag(self, tag, attrs):
        if tag == 'meta': self.metas.append(dict(attrs))
        if tag == 'link': self.links.append(dict(attrs))
    def noindex(self):
        return any(m.get('name','').lower() in ('robots','googlebot','yandex','yandexbot') and re.search(r'\b(noindex|none)\b',m.get('content',''),re.I) for m in self.metas)
    def canon(self):
        return [l.get('href') for l in self.links if 'canonical' in l.get('rel','').lower().split()]


def url(stem, lang):
    return SITE + BY_CODE[lang]['prefix'] + ('' if stem == 'index' else stem)



def plain(s):
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', s)).split())


def replace_one(s, pattern, replacement):
    s, n = re.subn(pattern, lambda m: replacement(m) if callable(replacement) else replacement, s, count=1, flags=re.I | re.S)
    if n != 1: raise ValueError('Missing expected HTML: ' + pattern)
    return s


def set_meta(s, attr, key, value):
    pat = r'<meta\b(?=[^>]*\b' + attr + r'="' + re.escape(key) + r'")[^>]*>'
    tag = f'<meta {attr}="{key}" content="{html.escape(value, quote=True)}">'
    if re.search(pat,s,re.I): return replace_one(s,pat,tag)
    return s.replace('</head>', '  ' + tag + '\n</head>',1)


def schema(stem, lang, meta, text, site, root):
    u = url(stem,lang)
    org_id = SITE+'#organization'; web_id = SITE+'#website'
    h = re.search(r'<h1\b[^>]*>(.*?)</h1>',text,re.I|re.S)
    heading = plain(h.group(1)) if h else meta['title']
    page = {'@type':'WebPage','@id':u+'#webpage','url':u,'name':meta['title'],'description':meta['description'],'inLanguage':BY_CODE[lang]['hreflang'],'isPartOf':{'@id':web_id},'publisher':{'@id':org_id}}
    graph = [page]
    if stem == 'index':
        org = {'@type':'Organization','@id':org_id,'name':'Tian Way','url':SITE}
        if (root/'img/meta/icon-192.png').is_file(): org['logo']=SITE+'img/meta/icon-192.png'
        if site.get('phone_tel'): org['telephone']=site['phone_tel']
        if site.get('email'): org['email']=site['email']
        profiles=[site[k] for k in ('instagram','telegram') if isinstance(site.get(k),str) and site[k].startswith('https://')]
        if profiles: org['sameAs']=profiles
        graph += [org, {'@type':'WebSite','@id':web_id,'url':SITE,'name':'Tian Way','publisher':{'@id':org_id},'inLanguage':[l['hreflang'] for l in ENABLED]}]
    elif meta.get('service'):
        entity={'@type':'Service','@id':u+'#service','name':meta['service'],'description':meta['description'],'url':u,'provider':{'@id':org_id},'areaServed':{'@type':'Country','name':'Kyrgyzstan'}}
        graph.append(entity); page['mainEntity']={'@id':entity['@id']}
    elif stem.startswith('tour-'):
        entity={'@type':'TouristTrip','@id':u+'#trip','name':heading,'description':meta['description'],'url':u,'provider':{'@id':org_id}}
        graph.append(entity); page['mainEntity']={'@id':entity['@id']}
        # The site's tour pages link to the catalogue via their dates/CTA links.
        bc={'@type':'BreadcrumbList','@id':u+'#breadcrumb','itemListElement':[
            {'@type':'ListItem','position':1,'name':BY_CODE[lang].get('tours_word','Tours'),'item':url('trips',lang)},
            {'@type':'ListItem','position':2,'name':heading,'item':u}]}
        graph.append(bc); page['breadcrumb']={'@id':bc['@id']}
    return {'@context':'https://schema.org','@graph':graph}


def main(root):
    manifest=json.loads((root/'data/seo.json').read_text(encoding='utf-8'))
    site=json.loads((root/'data/site.json').read_text(encoding='utf-8'))
    js=root/'js/lang-detect.js'; stamp=hashlib.md5(js.read_bytes()).hexdigest()[:8]
    paths=sorted([*root.glob('*.html'),*[q for l in OTHERS for q in (root/l['prefix'].rstrip('/')).glob('*.html')]])
    assert paths, 'No HTML pages'
    planned={}; eligible={}; changed=[]
    for p in paths:
        lang=next((l['code'] for l in OTHERS if p.parent.name==l['prefix'].rstrip('/')),DEFAULT['code']); stem=p.stem; u=url(stem,lang)
        s=p.read_text(encoding='utf-8'); old=s; h=Head(s)
        # Fail before writing on unexpected canonical, rather than publishing wrong URLs.
        if h.canon()!=[u]: raise ValueError(f'{p}: expected self-canonical {u}, got {h.canon()}')
        blocked=h.noindex() or stem=='rent-booking'
        if stem=='rent-booking' and not h.noindex(): raise ValueError(f'{p}: booking page must retain noindex')
        m=manifest.get(stem,{}).get(lang)
        if m and not blocked:
            s=replace_one(s,r'<title\b[^>]*>.*?</title>',f'<title>{html.escape(m["title"],quote=False)}</title>')
            s=set_meta(s,'name','description',m['description'])
            if m.get('h1'):
                def update_heading(match):
                    allowed = {m['old_h1'], m['h1']}
                    if lang != DEFAULT['code']:
                        ru = manifest[stem]['ru']
                        allowed.update(x for x in (ru.get('old_h1'),ru.get('h1')) if x)
                    if plain(match.group(2)) not in allowed:
                        print(f'Preserved custom H1: {p.name} ({lang})'); return match.group(0)
                    return match.group(1)+html.escape(m['h1'],quote=False)+match.group(3)
                s=replace_one(s,r'(<h1\b[^>]*>)(.*?)(</h1>)',update_heading)
            if stem=='index':
                for k,v in [('og:title',m['title']),('og:description',m['description']),('og:url',u)]: s=set_meta(s,'property',k,v)
            s=BLOCK.sub('\n',s)
            if not re.search(r'<script\b[^>]*type=["\']application/ld\+json["\']',s,re.I):
                graph=json.dumps(schema(stem,lang,m,s,site,root),ensure_ascii=False,indent=2).replace('<','\\u003c')
                s=s.replace('</head>','  <!-- TW SEO JSON-LD -->\n  <script type="application/ld+json">\n'+graph+'\n  </script>\n  <!-- /TW SEO JSON-LD -->\n</head>',1)
            else: print(f'Existing external JSON-LD retained: {p.name} ({lang})')
        s=re.sub(r'(js/lang-detect\.js\?v=)[\w-]+',lambda x:x.group(1)+stamp,s)
        planned[p]=s
        if s!=old: changed.append(p)
        if not blocked: eligible[(stem,lang)]=u
    # Only real indexable canonical URLs. Hreflang pairs must also be eligible.
    ET.register_namespace('',SM); ET.register_namespace('xhtml',XH)
    tree=ET.Element(f'{{{SM}}}urlset')
    for (stem,lang),u in sorted(eligible.items(),key=lambda x:(x[0][0],x[0][1]!='ru')):
        elem=ET.SubElement(tree,f'{{{SM}}}url'); ET.SubElement(elem,f'{{{SM}}}loc').text=u
        if all((stem,l['code']) in eligible for l in ENABLED):
            for alt,target in [(l['hreflang'],eligible[(stem,l['code'])]) for l in ENABLED]+[('x-default',eligible[(stem,DEFAULT['code'])])]:
                ET.SubElement(elem,f'{{{XH}}}link',{'rel':'alternate','hreflang':alt,'href':target})
    ET.indent(tree,space='  ')
    xml='<?xml version="1.0" encoding="UTF-8"?>\n'+ET.tostring(tree,encoding='unicode')+'\n'
    for p in changed: p.write_text(planned[p],encoding='utf-8')
    sp=root/'sitemap.xml'
    if not sp.exists() or sp.read_text(encoding='utf-8')!=xml: sp.write_text(xml,encoding='utf-8')
    print(f'SEO: {len(paths)} HTML checked, {len(changed)} changed, {len(eligible)} sitemap URLs')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path(__file__).resolve().parent.parent)
    main(p.parse_args().root.resolve())
