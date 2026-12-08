#!/usr/bin/env python3
"""Metadata-only Tian Way SEO 2.1. Run AFTER current site/SEO generators.
Usage: python tools/build_seo21.py --root PATH_TO_GENERATED_SITE
No HTML layout, CSS, JS, PHP, links or visible text edits. Stdlib only.
"""
import argparse, html, json, re
from pathlib import Path
from html.parser import HTMLParser

BASE = 'https://tianway.kg'
PAGES = ['index','rent','trips','tour-issyk-ring','tour-issyk-north','tour-issyk-winter','fishing','rent-extras','faq']
META = {
 'index.html': ('Tian Way (Тяньвей) — автодома и туры по Кыргызстану', 'Tian Way (Тяньвей) — аренда автодомов и кемперов, готовые маршруты по Иссык-Кулю и индивидуальные путешествия по Кыргызстану.'),
 'en/index.html': ('Motorhome Travel & Campervan Tours in Kyrgyzstan | Tian Way', 'Explore Kyrgyzstan with Tian Way. Rent a motorhome or campervan, discover Issyk-Kul Lake or request a tailor-made journey.'),
 'rent.html': ('Аренда автодомов и кемперов в Бишкеке, Кыргызстан — Tian Way', 'Аренда и прокат автодомов в Кыргызстане: Forland S1, Great Wall Freedom Cannon и Toyota Prado с кемпером. Цены, даты и доставка по Бишкеку на условиях аренды.'),
 'en/rent.html': ('Motorhome & Campervan Rental in Bishkek, Kyrgyzstan | Tian Way', 'Rent a motorhome, campervan or RV in Kyrgyzstan. Explore our fleet, check rental prices and availability. Delivery in Bishkek subject to rental terms.'),
 'rent-extras.html': ('Снаряжение и услуги для аренды автодома — Tian Way','Дополните аренду автодома в Кыргызстане: кемпинговое снаряжение, велосипеды, SUP, детское кресло, спутниковая связь и доставка по Бишкеку.'),
 'en/rent-extras.html': ('Camping Gear & Motorhome Rental Extras in Kyrgyzstan | Tian Way','Customise your motorhome trip in Kyrgyzstan with camping gear, bikes, SUP boards, child seats, satellite connectivity and delivery in Bishkek.')
}
# Checked against supplied vehicle photos. Decorative assets and icon alts untouched.
ALT = {
 'car-s1.webp': ('Автодом Forland S1 среди деревьев','Forland S1 motorhome among trees'),
 'car-s1-2.webp': ('Обеденная зона автодома Forland S1','Forland S1 motorhome dining area'),
 'car-s1-3.webp': ('Кухня автодома Forland S1','Forland S1 motorhome kitchen'),
 'car-s1-4.webp': ('Интерьер автодома Forland S1','Forland S1 motorhome interior'),
 'car-s1-5.webp': ('Кровать в автодоме Forland S1','Forland S1 motorhome bed'),
 'car-s1-6.webp': ('Санузел автодома Forland S1','Forland S1 motorhome bathroom'),
 'car-s1-7.webp': ('Кабина водителя Forland S1','Forland S1 motorhome driver’s cab'),
 'car-freedom.webp': ('Кемпер Great Wall Freedom Cannon на берегу озера','Great Wall Freedom Cannon pickup camper by a lake'),
 'car-freedom-2.webp': ('Стол и кухня кемпера Freedom Cannon','Freedom Cannon camper table and kitchen'),
 'car-freedom-3.webp': ('Обеденная зона кемпера Freedom Cannon','Freedom Cannon camper dining area'),
 'car-freedom-4.webp': ('Кровать в кемпере Freedom Cannon','Freedom Cannon camper bed'),
 'car-freedom-5.webp': ('Санузел кемпера Freedom Cannon','Freedom Cannon camper bathroom'),
 'car-freedom-6.webp': ('Кабина водителя Great Wall Cannon','Great Wall Cannon driver’s cab'),
 'car-prado.webp': ('Toyota Land Cruiser Prado с кемпером-прицепом на дороге у красных скал','Toyota Land Cruiser Prado with a camper trailer on a road by red rocks'),
 'car-prado-2.webp': ('Toyota Prado с кемпером-прицепом на фоне гор','Toyota Prado with a camper trailer against mountain scenery'),
 'car-prado-3.webp': ('Toyota Land Cruiser Prado: вид спереди','Toyota Land Cruiser Prado front view'),
 'car-prado-4.webp': ('Кухня и стол в жилом прицепе Toyota Prado','Toyota Prado camper trailer kitchen and dining table'),
 'car-prado-5.webp': ('Интерьер жилого прицепа Toyota Prado','Toyota Prado camper trailer interior'),
 'car-prado-6.webp': ('Кухонная зона жилого прицепа Toyota Prado','Toyota Prado camper trailer kitchen area'),
 'car-prado-7.webp': ('Санузел жилого прицепа Toyota Prado','Toyota Prado camper trailer bathroom'),
}
class TagParser(HTMLParser):
 def __init__(self, text):
  super().__init__(convert_charrefs=True); self.tags=[]; self.feed(text)
 def handle_starttag(self, tag, attrs): self.tags.append((tag,dict(attrs)))
 def handle_startendtag(self, tag, attrs): self.handle_starttag(tag,attrs)

def esc(s): return html.escape(s,quote=True)
def replace_one(pat, repl, text):
 result,n=re.subn(pat, repl, text, flags=re.S)
 if n!=1: raise ValueError(f'Expected one match; got {n}: {pat}')
 return result

def transform(text, rel):
 head,sep,body=text.partition('</head>')
 if not sep: raise ValueError(f'No head: {rel}')
 en=rel.startswith('en/'); loc='en_US' if en else 'ru_RU'
 stem=Path(rel).stem; url=BASE+('/en/' if en else '/')+('' if stem=='index' else stem)
 tags=TagParser(head).tags
 canon=[a['href'] for t,a in tags if t=='link' and a.get('rel')=='canonical']
 if canon!=[url]: raise ValueError(f'Unexpected canonical: {rel}')
 title=html.unescape(re.search(r'<title>(.*?)</title>',head,re.S).group(1))
 descs=[a.get('content') for t,a in tags if t=='meta' and a.get('name')=='description']
 if len(descs)!=1: raise ValueError(f'Description count: {rel}')
 title,desc=META.get(rel,(title,descs[0]))
 head=replace_one(r'<title>.*?</title>',lambda m:'<title>'+esc(title)+'</title>',head)
 def update_meta(attr,key,value):
  nonlocal head
  pat=r'(<meta\s+'+attr+r'="'+re.escape(key)+r'"\s+content=")[^"]*("\s*/?>)'
  matches=re.findall(pat,head)
  if len(matches)>1: raise ValueError(f'Duplicate {key}: {rel}')
  if matches: head=re.sub(pat,lambda m:m[1]+esc(value)+m[2],head)
  else:
   # Reject a tag in an unexpected attribute order rather than duplicate it.
   if any(t=='meta' and a.get(attr)==key for t,a in TagParser(head).tags): raise ValueError(f'Unexpected tag order: {key}')
   head+=f'  <meta {attr}="{key}" content="{esc(value)}">\n'
 update_meta('name','description',desc)
 for key,value in {'og:type':'website','og:locale':loc,'og:locale:alternate':'ru_RU' if en else 'en_US','og:site_name':'Tian Way','og:title':title,'og:description':desc,'og:url':url,'og:image':BASE+'/img/meta/og-image.jpg','og:image:width':'1200','og:image:height':'630'}.items(): update_meta('property',key,value)
 for key,value in {'twitter:card':'summary_large_image','twitter:title':title,'twitter:description':desc,'twitter:image':BASE+'/img/meta/og-image.jpg'}.items(): update_meta('name',key,value)
 def schema(m):
  obj=json.loads(m[2]); graph=obj.get('@graph',[])
  if sum(x.get('@type')=='WebPage' for x in graph)!=1: raise ValueError(f'Unexpected WebPage: {rel}')
  for node in graph:
   typ=node.get('@type')
   if typ=='WebPage': node.update(name=title,description=desc)
   if typ=='Service': node['description']=desc
   if typ in ('Organization','WebSite'):
    old=node.get('alternateName',[]); old=[old] if isinstance(old,str) else old
    node['alternateName']=list(dict.fromkeys(old+['Тяньвей','Tianway']))
  return m[1]+'\n'+json.dumps(obj,ensure_ascii=False,indent=2)+'\n  '+m[3]
 head=replace_one(r'(<script type="application/ld\+json">)(.*?)(</script>)',schema,head)
 if stem=='rent':
  def img(m):
   raw=m[0]; a=TagParser(raw).tags[0][1]; name=Path(a.get('src','')).name
   if not re.search(r'(?:^|/)img/rent/',a.get('src','')) or name not in ALT: return raw
   return replace_one(r'(\balt=")[^"]*(")',lambda m:m[1]+esc(ALT[name][int(en)])+m[2],raw)
  body=re.sub(r'<img\b[^>]*>',img,body,flags=re.S)
 return head+sep+body

def main():
 parser=argparse.ArgumentParser(); parser.add_argument('--root',required=True,type=Path); args=parser.parse_args()
 root=args.root
 assert (root/'img/meta/og-image.jpg').is_file(), 'Missing social preview image'
 paths=[root/(prefix+stem+'.html') for prefix in ('','en/') for stem in PAGES]
 updates=[]
 for p in paths:
  old=p.read_bytes(); new=transform(old.decode('utf-8'),p.relative_to(root).as_posix()).encode('utf-8')
  updates.append((p,old,new))
 for p,old,new in updates:
  if old!=new: p.write_bytes(new)
 print(f'SEO 2.1: {sum(old!=new for _,old,new in updates)} changed, {len(updates)} validated pages')
if __name__=='__main__': main()
