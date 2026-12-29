from flask import Flask, render_template, request, redirect, url_for, flash, send_file, jsonify
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlparse, quote_plus
from bs4 import BeautifulSoup
import requests, feedparser, socket, ipaddress, re, json, io, csv, os

ROOT=Path(__file__).resolve().parent
app=Flask(__name__); app.secret_key=os.environ.get('SECRET_KEY','truthlens-local-demo-key-change-before-deployment')
HISTORY=ROOT/'storage'/'history.json'; MAX_TEXT=15000
HEADERS={'User-Agent':'Mozilla/5.0 (compatible; TruthLensAI/1.0; educational project)'}
TRUSTED_HINTS=('reuters.com','apnews.com','bbc.com','bbc.co.uk','thehindu.com','indianexpress.com','pib.gov.in','who.int','un.org',' nasa.gov','gov.in','eci.gov.in','factcheck.org','snopes.com','afp.com')
STOP=set('the a an and or but of in on to for from with by is are was were be been being this that these those it its as at into after before over under about says said according their his her they them he she we our you your has have had will would could should may might can not no'.split())

def clean(s): return re.sub(r'\s+',' ',BeautifulSoup(s or '', 'html.parser').get_text(' ',strip=True)).strip()[:MAX_TEXT]
def terms(s): return {w for w in re.findall(r'[a-zA-Z][a-zA-Z0-9]{2,}',(s or '').lower()) if w not in STOP}
def safe_url(url):
    p=urlparse(url)
    if p.scheme not in ('http','https') or not p.hostname: raise ValueError('Please provide a valid public http/https URL.')
    try:
        for item in socket.getaddrinfo(p.hostname,None):
            ip=ipaddress.ip_address(item[4][0])
            if not ip.is_global: raise ValueError('Private/local URLs are blocked for safety.')
    except socket.gaierror: raise ValueError('The website hostname could not be resolved.')
    return url

def fetch_article(url):
    safe_url(url)
    r=requests.get(url,headers=HEADERS,timeout=12,allow_redirects=True); r.raise_for_status()
    if 'text/html' not in r.headers.get('content-type','').lower(): raise ValueError('The URL did not return an HTML article page. Paste the article text or upload a TXT file instead.')
    soup=BeautifulSoup(r.text[:1500000],'html.parser')
    for x in soup(['script','style','nav','footer','header','aside','form','noscript']): x.decompose()
    title=(soup.title.get_text(' ',strip=True) if soup.title else '')
    for key in [('property','og:title'),('name','twitter:title')]:
        tag=soup.find('meta',attrs={key[0]:key[1]})
        if tag and tag.get('content'): title=tag['content']; break
    article=soup.find('article') or soup.find('main') or soup.body or soup
    paras=[p.get_text(' ',strip=True) for p in article.find_all(['p','h1','h2'])]
    body=clean(' '.join(paras))
    if len(body)<80: body=clean(article.get_text(' ',strip=True))
    if len(body)<80: raise ValueError('Could not extract enough readable article text from this page.')
    return title,body

def search_evidence(query):
    # Google News RSS is used as a no-key discovery source; results are leads, not proof.
    q=' '.join(re.findall(r'[\w\s-]{2,}',query)[:1])[:180]
    url='https://news.google.com/rss/search?q='+quote_plus(q)+'&hl=en-IN&gl=IN&ceid=IN:en'
    feed=feedparser.parse(requests.get(url,headers=HEADERS,timeout=12).content)
    items=[]; seen=set()
    for e in feed.entries[:15]:
        link=e.get('link',''); title=clean(e.get('title','')); summary=clean(e.get('summary',''))
        if not title or not link or link in seen: continue
        seen.add(link)
        host=urlparse(link).hostname or ''
        text=title+' '+summary
        qt,et=terms(query),terms(text)
        overlap=len(qt&et)/max(1,len(qt))
        publisher=''
        if ' - ' in title: publisher=title.rsplit(' - ',1)[-1]
        trusted=any(h in host for h in TRUSTED_HINTS) or any(h in publisher.lower() for h in ['reuters','associated press','bbc','the hindu','indian express','press information bureau'])
        items.append({'title':title,'summary':summary[:500],'url':link,'publisher':publisher or host,'published':e.get('published',''),'overlap':round(overlap,2),'trusted_hint':trusted})
    items.sort(key=lambda x:(x['trusted_hint'],x['overlap']),reverse=True)
    return items[:8]

def verify(title,text):
    # Conservative retrieval-based corroboration: does not assert factual truth or infer contradiction from low similarity.
    query=(title+' '+text[:900]).strip()
    try: evidence=search_evidence(query)
    except Exception as exc: return {'status':'UNVERIFIED','reason':f'Live evidence search was unavailable: {str(exc)[:180]}','evidence':[],'checked':False}
    useful=[e for e in evidence if e['overlap']>=0.12]
    trusted=[e for e in useful if e['trusted_hint']]
    if len(trusted)>=2: status='SUPPORTED'
    elif useful: status='POSSIBLE MATCH'
    else: status='UNVERIFIED'
    reason={'SUPPORTED':'Multiple results from sources with recognised publisher/domain indicators mention overlapping terms. This is corroboration, not proof of every claim.',
            'POSSIBLE MATCH':'Some related coverage was found, but there is not enough independent high-confidence evidence to confirm the claim.',
            'UNVERIFIED':'No sufficiently relevant evidence was found. This does not mean the story is false.'}[status]
    return {'status':status,'reason':reason,'evidence':evidence,'checked':True}

def history():
    try: return json.loads(HISTORY.read_text(encoding='utf-8'))
    except Exception: return []
def save(row):
    rows=history(); rows.insert(0,row); HISTORY.parent.mkdir(parents=True,exist_ok=True); HISTORY.write_text(json.dumps(rows[:200],ensure_ascii=False,indent=2),encoding='utf-8')
def analyze(title,text,mode,source_url=''):
    text=clean(text)
    if len(text)<30: raise ValueError('Please enter a headline and a meaningful article paragraph (at least 30 characters).')
    ev=verify(title,text)
    result={'id':datetime.now().strftime('%Y%m%d%H%M%S%f'),'timestamp':datetime.now(timezone.utc).astimezone().isoformat(timespec='seconds'),'title':title or 'Untitled news claim','text':text[:MAX_TEXT],'mode':mode,'source_url':source_url,'status':ev['status'],'reason':ev['reason'],'evidence':ev['evidence'],'checked':ev['checked'],'word_count':len(text.split())}
    save({k:result[k] for k in ['id','timestamp','title','mode','source_url','status','reason','word_count']})
    return result

@app.get('/')
def home(): return render_template('index.html',result=None,history=history()[:8],stats=stats())
@app.post('/analyze')
def analyze_text():
    title=request.form.get('title','').strip(); text=request.form.get('article','').strip()
    try: result=analyze(title,text,'Pasted text')
    except Exception as e: flash(str(e),'error'); return redirect(url_for('home'))
    return render_template('index.html',result=result,history=history()[:8],stats=stats())
@app.post('/url')
def analyze_url():
    url=request.form.get('url','').strip()
    try:
        title,text=fetch_article(url); result=analyze(title,text,'Article URL',url)
    except Exception as e: flash(str(e),'error'); return redirect(url_for('home'))
    return render_template('index.html',result=result,history=history()[:8],stats=stats())

@app.post('/upload')
def upload():
    f = request.files.get('file')

    if not f or not f.filename:
        flash('Please select a TXT file.', 'error')
        return redirect(url_for('home'))

    if not f.filename.lower().endswith('.txt'):
        flash('Only .txt files are supported.', 'error')
        return redirect(url_for('home'))

    try:
        file_data = f.read(100001)

        if len(file_data) > 100000:
            raise ValueError('File is too large. Please upload a TXT file smaller than 100 KB.')

        text = file_data.decode('utf-8-sig')

        lines = [line.strip() for line in text.splitlines() if line.strip()]

        if not lines:
            raise ValueError('The uploaded TXT file is empty.')

        title = lines[0]
        if title.lower().startswith('headline:'):
            title = title.split(':', 1)[1].strip()

        article_text = ' '.join(lines[1:])

        if len(article_text) < 30:
            raise ValueError('Please include a headline followed by a meaningful article paragraph.')

        result = analyze(title, article_text, 'TXT upload')

    except UnicodeDecodeError:
        flash('Invalid text encoding. Please save your file using UTF-8 encoding.', 'error')
        return redirect(url_for('home'))
    except Exception as e:
        flash(str(e), 'error')
        return redirect(url_for('home'))

    return render_template(
        'index.html',
        result=result,
        history=history()[:8],
        stats=stats()
    )

def stats():
    rows=history(); return {'total':len(rows),'supported':sum(x.get('status')=='SUPPORTED' for x in rows),'possible':sum(x.get('status')=='POSSIBLE MATCH' for x in rows),'unverified':sum(x.get('status')=='UNVERIFIED' for x in rows)}
@app.get('/history')
def history_page(): return render_template('history.html',history=history(),stats=stats())
@app.get('/history/export.csv')
def export_csv():
    out=io.StringIO(); fields = ['id', 'timestamp', 'title', 'mode', 'source_url', 'status', 'reason', 'word_count']; w=csv.DictWriter(out,fieldnames=fields); w.writeheader(); w.writerows(history()); mem=io.BytesIO(out.getvalue().encode('utf-8-sig')); mem.seek(0); return send_file(mem,mimetype='text/csv',as_attachment=True,download_name='truthlens_history.csv')
@app.get('/history/export.xlsx')
def export_xlsx():
    from openpyxl import Workbook
    from openpyxl.styles import Font,PatternFill,Alignment
    wb=Workbook(); ws=wb.active; ws.title='Analysis History'; heads=['Timestamp','Headline','Input type','Source URL','Evidence status','Explanation','Word count']; ws.append(heads)
    for c in ws[1]: c.font=Font(bold=True,color='FFFFFF'); c.fill=PatternFill('solid',fgColor='172B4D'); c.alignment=Alignment(wrap_text=True)
    for r in history(): ws.append([r.get('timestamp'),r.get('title'),r.get('mode'),r.get('source_url'),r.get('status'),r.get('reason'),r.get('word_count')])
    for col,width in {'A':28,'B':55,'C':18,'D':55,'E':20,'F':75,'G':12}.items(): ws.column_dimensions[col].width=width
    mem=io.BytesIO(); wb.save(mem); mem.seek(0); return send_file(mem,mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',as_attachment=True,download_name='truthlens_history.xlsx')
@app.get('/api/health')
def health(): return jsonify({'status':'ok','evidence_provider':'Google News RSS','history_records':len(history()),'limitations':'Search-result corroboration is not definitive fact-checking.'})
@app.get('/about')
def about(): return render_template('about.html')
if __name__=='__main__': app.run(host='127.0.0.1',port=5000,debug=False)
