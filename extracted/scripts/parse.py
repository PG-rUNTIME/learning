import pdfplumber, json, sys, os, re
SRC=sys.argv[1]; OUT=sys.argv[2]
os.makedirs(f'{OUT}/images',exist_ok=True)
pdf=pdfplumber.open(SRC)
COLS=dict(test=(0,86),q=(86,296),img=(296,404),opt=(404,614),ans=(614,800))
def col(x):
    for k,(a,b) in COLS.items():
        if a<=x<b: return k
import subprocess
from PIL import Image
RAW=OUT+'/../raw_imgs'; os.makedirs(RAW,exist_ok=True)
subprocess.run(['pdfimages','-png','-p',SRC,RAW+'/i'],check=True)
L=[l.split() for l in subprocess.check_output(['pdfimages','-list',SRC],text=True).splitlines()[2:]]
IMAP={}
for i,l in enumerate(L):
    if l[2]=='image':
        sm=L[i+1][1] if i+1<len(L) and L[i+1][2]=='smask' else None
        pg=int(l[0]); IMAP.setdefault(pg,[]).append((int(l[1]),int(sm) if sm else None))
def full_image(pg,im,dest):
    k=[j for j,x in enumerate(pg.images) if x is im or x==im][0]
    n,sm=IMAP[pg.page_number][k]
    img=Image.open(f'{RAW}/i-{pg.page_number:03d}-{n:03d}.png').convert('RGB')
    if sm is not None:
        a=Image.open(f'{RAW}/i-{pg.page_number:03d}-{sm:03d}.png').convert('L').resize(img.size)
        bg=Image.new('RGB',img.size,'white'); bg.paste(img,mask=a); img=bg
    img.save(dest)
rows=[]  # raw rows in order
for pi,p in enumerate(pdf.pages):
    segs=sorted({(round(r['top'],1),round(r['bottom'],1)) for r in p.rects if 85<r['x0']<88 and r['x1']-r['x0']<2})
    segs=[s for s in segs if s[1]-s[0]>5]
    words=p.extract_words(extra_attrs=['fontname'],keep_blank_chars=False)
    for (t,b) in segs:
        rw=[w for w in words if t-0.2<=w['top']<b+1.2]
        # skip header rows on any page
        if any(w['text']=='POSSIBLE' for w in rw): continue
        bad=[im for im in p.images if t-3<=(im['top']+min(im['bottom'],p.height))/2<b+3 and not 296<=(im['x0']+im['x1'])/2<404]
        ims=[im for im in p.images if t-3<=(im['top']+min(im['bottom'],p.height))/2<b+3 and 296<=(im['x0']+im['x1'])/2<404]
        rows.append(dict(bad=bad,page=pi+1,top=t,bottom=b,words=rw,images=ims,pobj=p))
def lines(ws):
    ws=sorted(ws,key=lambda w:(round(w['top']),w['x0']))
    out=[]
    for w in ws:
        if out and abs(out[-1]['top']-w['top'])<3: out[-1]['words'].append(w)
        else: out.append(dict(top=w['top'],words=[w]))
    for l in out: l['text']=' '.join(x['text'] for x in sorted(l['words'],key=lambda x:x['x0'])); l['bold']=all('Bold' in x['fontname'] for x in l['words'])
    return out
def parse(r):
    ws=r['words']
    q=' '.join(l['text'] for l in lines([w for w in ws if col(w['x0'])=='q']))
    test=' '.join(w['text'] for w in ws if col(w['x0'])=='test')
    ol=lines([w for w in ws if col(w['x0'])=='opt'])
    opts=[]
    for l in ol:
        if opts and l['top']-opts[-1]['last']<12.8 and l['bold']==opts[-1]['bold']:
            opts[-1]['text']+=' '+l['text']; opts[-1]['last']=l['top']; opts[-1]['bold']&=l['bold']
        else: opts.append(dict(text=l['text'],first=l['top'],last=l['top'],bold=l['bold']))
    ys=[w['top'] for w in ws if col(w['x0'])=='ans' and w['text'].upper()=='Y']
    return dict(bad=r['bad'],q=q,test=test,opts=opts,ys=ys,images=r['images'],page=r['page'],pobj=r['pobj'])
P=[parse(r) for r in rows]
for a,b in zip(P,P[1:]):
    if a['page']==b['page'] and a['opts'] and b['opts']:
        la,fb=a['opts'][-1],b['opts'][0]
        if 0<fb['first']-la['last']<12.8 and fb['bold']==la['bold'] and len(b['opts'])>3 or (0<fb['first']-la['last']<12.8 and fb['bold']==la['bold'] and fb['first']<min([w['top'] for w in b['words'] if col(w['x0'])=='q'] or [1e9])-2):
            la['text']+=' '+fb['text']; la['last']=fb['first']; b['opts'].pop(0)
# merge rows split across pages: a row without question text continues the previous one
M=[]
for x in P:
    if not x['q'] and M and x['page']!=M[-1]['page'][-1]:
        prev=M[-1]
        for o in x['opts']: o['cont']=True
        prev['parts'].append(x); prev['page'].append(x['page']); continue
    if not x['q'] and not x['opts']: continue
    M.append(dict(parts=[x],page=[x['page']],q=x['q'],test=x['test']))
qs=[]; test_no=None; imgn=0
for i,m in enumerate(M):
    opts=[];flags=[];imgs=[]
    for part in m['parts']:
        for o in part['opts']:
            o2=dict(o); o2['correct']=any(o['first']-4<=y<=o['last']+4 for y in part['ys'])
            # continuation of option text cut by page break
            if o.get('cont') and opts and len(opts)>=3: opts[-1]['text']+=' '+o['text']; opts[-1]['correct']|=o2['correct']; continue
            opts.append(o2)
        imgs+= [(part['pobj'],im) for im in part['images']]
    if m['test'].strip().isdigit(): test_no=int(m['test'])
    corr=[j for j,o in enumerate(opts) if o['correct']]
    bold=[j for j,o in enumerate(opts) if o['bold']]
    if len(opts)!=3: flags.append(f'{len(opts)} options found (expected 3)')
    if len(corr)!=1: flags.append(f'{len(corr)} answers marked Y')
    if corr and bold and corr!=bold: flags.append('Y mark and bold text disagree')
    if not corr and len(bold)==1: corr=bold; flags.append('answer taken from bold text (no Y)')
    qid=f'q{len(qs)+1:03d}'
    files=[]
    import hashlib
    seen=set(); u=[]
    for pg,im in imgs:
        h=hashlib.md5(im['stream'].get_data()).hexdigest()
        if h not in seen: seen.add(h); u.append((pg,im))
    imgs=u
    for k,(pg,im) in enumerate(imgs):
        name=f'{qid}{"" if k==0 else "_"+str(k+1)}'; ext='png'
        full_image(pg,im,f'{OUT}/images/{name}.png')
        files.append(f'images/{name}.{ext}')
    if any(part['bad'] for part in m['parts']): flags.append('picture is broken/misplaced in the source PDF')
    if not files and (re.search(r'this (sign|picture|diagram|marking|traffic light)|the sign indicates',m['q'],re.I) or any(re.fullmatch(r'car [abc]',o['text'].strip(),re.I) for o in opts)): flags.append('question refers to a picture but none was found')
    if len(imgs)>1: flags.append(f'{len(imgs)} images in row')
    clean=lambda s: re.sub(r'^[ABC]\.\s*','',s).strip()
    if len(set(clean(o['text']).lower() for o in opts))<len(opts): flags.append('duplicate options in source')
    qs.append(dict(bold_answer_index=bold[0] if len(bold)==1 else None,id=qid,test_number=test_no,question=m['q'].strip(),
        options=[clean(o['text']) for o in opts],
        answer_index=corr[0] if len(corr)==1 else None,
        answer=clean(opts[corr[0]]['text']) if len(corr)==1 else None,
        image=files[0] if files else None, extra_images=files[1:],
        source_pages=sorted(set(m['page'])), flags=flags))
json.dump(qs,open(f'{OUT}/questions.json','w'),indent=2,ensure_ascii=False)
print(len(qs),'questions;',sum(1 for q in qs if q['image']),'with images;',sum(1 for q in qs if q['flags']),'flagged')
from collections import Counter
print(Counter(f for q in qs for f in q['flags']))
print(Counter(q['test_number'] for q in qs))
