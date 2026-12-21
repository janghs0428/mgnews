import datetime as dt,json,re,time,hashlib
from pathlib import Path
from urllib.parse import urlparse,parse_qs,urlencode,urlunparse
from urllib.robotparser import RobotFileParser
import requests
from bs4 import BeautifulSoup
ROOT=Path(__file__).parent
UA='MGNewsPublicBoardMonitor/1.0'
PATS=[('사행성·도박',r'카지노|토토|바카라|도박|슬롯',85),('성인·유해',r'성인사이트|조건만남|성매매|음란|출장마사지',85),('사기 의심',r'원금보장|무조건수익|고수익보장|선입금',70),('상업적 홍보',r'최저가|특가|무료상담|파격할인|시공문의',32),('자격증·교육 홍보',r'사회복지사|학점은행제|자격증취득|교육비면제',35),('태양광 영업',r'태양광|태/양/광|주택용태양광',35)]
def clean(x):return re.sub(r'\s+',' ',x or '').strip()
def mask(x):
 x=re.sub(r'01[016789][- ]?\d{3,4}[- ]?\d{4}','[연락처 비공개]',x)
 x=re.sub(r'[\w.%-]+@[\w.-]+\.[A-Za-z]{2,}','[이메일 비공개]',x)
 return x[:180]
def classify(title,body='',policy='general'):
 t=clean(title+' '+body[:1200]).replace(' ','').lower()
 score=0;reasons=[]
 for label,pattern,n in PATS:
  if re.search(pattern,t,re.I):score+=n;reasons.append(label)
 if re.search(r'https?://|www\.|01[016789][- ]?\d{3,4}[- ]?\d{4}',title+' '+body,re.I):score+=8;reasons.append('외부 연락처·링크')
 if policy=='promotion_allowed' and not any(x in reasons for x in ('사행성·도박','성인·유해','사기 의심')):score=max(0,score-38)
 score=min(100,score)
 return score,('높음' if score>=70 else '주의' if score>=30 else '일반'),reasons
def allowed(session,url,cache):
 p=urlparse(url);base=p.scheme+'://'+p.netloc
 if base not in cache:
  try:
   r=session.get(base+'/robots.txt',timeout=12)
   if r.status_code==404:cache[base]=None
   elif r.ok:
    rp=RobotFileParser();rp.parse(r.text.splitlines());cache[base]=rp
   else:cache[base]=False
  except requests.RequestException:cache[base]=False
 rp=cache[base]
 return rp is None or (rp is not False and rp.can_fetch(UA,url))
def soup_for(session,url,cache):
 if not allowed(session,url,cache):raise PermissionError('robots.txt 제한 또는 확인 불가')
 r=session.get(url,timeout=20);r.raise_for_status()
 if r.encoding is None or r.encoding.lower()=='iso-8859-1':r.encoding=r.apparent_encoding
 return BeautifulSoup(r.text,'html.parser')
def posts(soup,source):
 found=[]
 for tr in soup.select('tr'):
  cells=tr.find_all('td',recursive=False)
  if len(cells)<3:continue
  for a in tr.select('a'):
   href=a.get('href','');js=a.get('onclick','');s=href+' '+js
   key='bIdx' if source['kind']=='gbmg' else 'bbsIdx'
   m=re.search(key+r'[=\s\x27\x22(),:]+(\d+)',s,re.I)
   if not m and source['kind']=='gbmg':m=re.search(r'(?:fnView|goView|fn_view)\s*\(\s*[\x27\x22]?(\d{4,})',js,re.I)
   if not m:continue
   title=clean(a.get_text(' ',strip=True))
   if not title:continue
   if source['kind']=='gbmg':
    base=urlparse(source['url']);link=base.scheme+'://'+base.netloc+base.path.replace('list.do','view.do')+'?'+urlencode({'bIdx':m.group(1),'mId':source['menu_id'],'ptIdx':source['board_id']})
   else:link='https://www.mgtpcr.or.kr/web/board.do?'+urlencode({'bbsIdx':m.group(1),'menuIdx':341})
   dat=re.search(r'20\d{2}[./-]\s?\d{1,2}[./-]\s?\d{1,2}',tr.get_text(' ',strip=True))
   found.append((title,link,dat.group().replace('.','-').replace('/','-') if dat else ''))
   break
 return found
def body_text(soup):
 for sel in ['.board_view .view_content','.board_view .cont','.bbs_view .content','.board-view .contents','.viewCont','.view_content','.bbsContent','.boardContent']:
  el=soup.select_one(sel)
  if el:return clean(el.get_text(' ',strip=True))[:4000]
 return ''
def main():
 session=requests.Session();session.headers.update({'User-Agent':UA,'Accept-Language':'ko-KR,ko;q=0.9'})
 cache={};seen={};stats=[];errors=[]
 sources=json.loads((ROOT/'sources.json').read_text('utf-8'))
 for src in sources:
  count=0;failed=False
  for page in range(1,min(int(src.get('pages',1)),5)+1):
   p=urlparse(src['url']);q=parse_qs(p.query)
   if page>1:q['page']=[str(page)]
   url=urlunparse(p._replace(query=urlencode(q,doseq=True)))
   try:
    soup=soup_for(session,url,cache)
    if soup.select_one('form input[type=password], #loginForm input[type=password]') and not posts(soup,src):
     raise PermissionError('로그인 필요: 공개 목록이 아니므로 수집 제외')
    ls=posts(soup,src)
    if page==1 and not ls:raise ValueError('목록 링크를 파싱하지 못함: 게시판 HTML 확인 필요')
    for title,link,date in ls:
     count+=1;key=hashlib.sha256(link.encode()).hexdigest()[:16]
     if key in seen:continue
     body=''
     if count<=50:
      try:time.sleep(1.2);body=body_text(soup_for(session,link,cache))
      except Exception:pass
     score,risk,reasons=classify(title,body,src.get('policy','general'))
     seen[key]={'id':key,'source':src['name'],'sourceId':src['id'],'title':mask(title),'date':date,'url':link,'score':score,'risk':risk,'reasons':reasons}
    time.sleep(1.2)
   except Exception as e:
    errors.append({'source':src['name'],'page':page,'message':str(e)[:160]});failed=True;break
  stats.append({'id':src['id'],'name':src['name'],'url':src['url'],'count':count,'status':'오류' if failed else '정상'})
 items=sorted(seen.values(),key=lambda x:(x['date'],x['score']),reverse=True)
 out={'updatedAt':dt.datetime.now(dt.timezone.utc).isoformat(),'posts':items,'sources':stats,'errors':errors,'counts':{risk:sum(p['risk']==risk for p in items) for risk in ('높음','주의','일반')}}
 (ROOT/'data.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n','utf-8')
 print('게시물',len(items),'건 / 오류',len(errors),'건')
 for err in errors:print('수집 상태:',err['source'],err['message'])
if __name__=='__main__':main()
