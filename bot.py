"""Vera Challenge HTTP adapter. Start with uvicorn bot:app --host 0.0.0.0 --port 8080."""
import os,time,uuid,json,threading,re
from datetime import datetime,timezone,timedelta
from fastapi import FastAPI,Request
from fastapi.responses import JSONResponse
from composer import compose,consent_ok
from conversation_handlers import respond,end,norm

app=FastAPI(title='Vera Context Assistant',version='1.1.0')
START=time.monotonic(); SCOPES=('category','merchant','customer','trigger'); lock=threading.RLock()
contexts={}; conversations={}; sent=set(); outbound={}; blocked=set(); pauses={}; last_out={}; auto_block={}
def utc(): return datetime.now(timezone.utc).isoformat().replace('+00:00','Z')
def parse(s):
    try:
        d=datetime.fromisoformat(str(s).replace('Z','+00:00')); return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except (ValueError,TypeError): return None
def get(scope,id): return contexts.get((scope,id),{}).get('payload')
def error(reason,status=400,**kwargs): return JSONResponse({'accepted':False,'reason':reason,**kwargs},status_code=status)
@app.get('/v1/healthz')
def healthz():
    with lock: return {'status':'ok','uptime_seconds':int(time.monotonic()-START),'contexts_loaded':{s:sum(1 for sc,_ in contexts if sc==s) for s in SCOPES}}
@app.get('/v1/metadata')
def metadata():
    return {'team_name':os.getenv('TEAM_NAME','Vera Context Assistant'),'team_members':[x.strip() for x in os.getenv('TEAM_MEMBERS','').split(',') if x.strip()],'model':'deterministic context-grounded rules (no external LLM)','approach':'Versioned context store, category-aware composer, urgency and consent routing, deduplication and intent state machine','contact_email':os.getenv('CONTACT_EMAIL',''),'version':'1.1.0','submitted_at':os.getenv('SUBMITTED_AT','')}
@app.post('/v1/context')
async def push(request:Request):
    try:
        raw=await request.body()
        if len(raw)>500*1024: return error('payload_too_large',413)
        b=json.loads(raw)
        if not isinstance(b,dict): return error('invalid_body')
    except (ValueError,TypeError): return error('invalid_json')
    scope=b.get('scope'); cid=b.get('context_id'); v=b.get('version'); payload=b.get('payload')
    if scope not in SCOPES: return error('invalid_scope')
    if not isinstance(cid,str) or not cid or not isinstance(v,int) or isinstance(v,bool) or v<0 or not isinstance(payload,dict) or not parse(b.get('delivered_at')): return error('invalid_context')
    with lock:
        key=(scope,cid); cur=contexts.get(key)
        if cur and v<cur['version']: return error('stale_version',409,current_version=cur['version'])
        if cur and v==cur['version']: return cur['ack']
        ack={'accepted':True,'ack_id':f'ack_{cid}_v{v}','stored_at':utc()}; contexts[key]={'version':v,'payload':payload,'ack':ack}; return ack
@app.post('/v1/tick')
async def tick(request:Request):
    try: b=await request.json(); now=parse(b.get('now')); ids=b.get('available_triggers',[])
    except (ValueError,AttributeError): return JSONResponse({'actions':[]},status_code=400)
    if not now or not isinstance(ids,list): return JSONResponse({'actions':[]},status_code=400)
    with lock:
        actions=[]; used=set(); available=[]
        for tid in dict.fromkeys(x for x in ids if isinstance(x,str)):
            t=get('trigger',tid)
            if t: available.append((tid,t))
        available.sort(key=lambda x:(-x[1].get('urgency',0),x[0]))
        for tid,t in available:
            if len(actions)>=20: break
            p=t.get('payload') or {}; mid=t.get('merchant_id') or p.get('merchant_id'); cid=t.get('customer_id') or p.get('customer_id'); m=get('merchant',mid)
            if not m: continue
            c=get('category',m.get('category_slug')); u=get('customer',cid) if cid else None
            if not c or (cid and not u) or (t.get('scope')=='customer' and not u): continue
            if u and u.get('merchant_id')!=mid: continue
            expiry=parse(t.get('expires_at')); starts=parse(t.get('starts_at') or t.get('not_before'))
            if expiry and now>=expiry or starts and now<starts: continue
            recipient=(mid,cid); suppression=(mid,cid,t.get('suppression_key') or tid)
            if recipient in used or recipient in blocked or suppression in sent or (mid,cid,tid) in sent: continue
            if pauses.get(recipient,now)>now or auto_block.get(recipient,now)>now: continue
            previous=last_out.get(recipient)
            # High urgency alerts can bypass the ordinary 15-minute spacing, not opt-outs/dedup.
            if previous and (now-previous).total_seconds()<900 and t.get('urgency',0)<4: continue
            try: result=compose(c,m,t,u)
            except (TypeError,ValueError,KeyError,AttributeError): continue
            body=result.get('body',''); n=norm(body)
            if not body or not n: continue
            if n in outbound.get(recipient,set()) or any(norm(h.get('body',''))==n for h in (m.get('conversation_history') or []) if isinstance(h,dict) and h.get('from')=='vera'): continue
            conv='conv_'+uuid.uuid4().hex; family=re.sub(r'[^a-z0-9_]','_',str(t.get('kind','update')).lower()); template=('merchant_' if u else 'vera_')+family+'_v1'
            conversations[conv]={'merchant_id':mid,'customer_id':cid,'trigger_id':tid,'trigger':t,'sent_bodies':{n},'replies':{},'created_at':now,'inbound':[]}
            actions.append({'conversation_id':conv,'merchant_id':mid,'customer_id':cid,'trigger_id':tid,'template_name':template,'template_params':[body],**result}); sent.update((suppression,(mid,cid,tid))); outbound.setdefault(recipient,set()).add(n); last_out[recipient]=now; used.add(recipient)
        return {'actions':actions}
@app.post('/v1/reply')
async def reply(request:Request):
    try: b=await request.json(); conv=b.get('conversation_id'); msg=b.get('message'); received=parse(b.get('received_at')); turn=b.get('turn_number'); mid=b.get('merchant_id'); cid=b.get('customer_id')
    except (ValueError,AttributeError): return JSONResponse(end('Malformed reply.'),status_code=400)
    if not isinstance(conv,str) or not isinstance(msg,str) or not received or not isinstance(turn,int): return JSONResponse(end('Malformed reply.'),status_code=400)
    with lock:
        st=conversations.setdefault(conv,{'merchant_id':mid,'customer_id':cid,'trigger':{},'sent_bodies':set(),'replies':{},'inbound':[],'created_at':received}); mid=st.get('merchant_id') or mid; cid=st.get('customer_id') or cid; recipient=(mid,cid)
        if b.get('merchant_id') and b.get('merchant_id')!=mid or b.get('customer_id') and b.get('customer_id')!=cid: return JSONResponse(end('Conversation identity mismatch.'),status_code=400)
        if turn in st['replies']: return st['replies'][turn]
        if recipient in blocked: return end('Recipient opted out.')
        m=get('merchant',mid) or {}; c=get('category',m.get('category_slug')) or {}; u=get('customer',cid) if cid else None; st.update(merchant=m,category=c,customer=u,trigger=get('trigger',st.get('trigger_id')) or st.get('trigger',{}))
        if cid and (not u or u.get('merchant_id')!=mid): return end('Customer context is unavailable or mismatched.')
        if cid and st.get('trigger') and not consent_ok(st['trigger'],u): return end('Customer consent no longer covers this conversation.')
        result=respond(st,msg)
        if st.get('optout'): blocked.add(recipient)
        if st.get('auto'): auto_block[recipient]=received+timedelta(hours=24)
        if result['action']=='wait': pauses[recipient]=received+timedelta(seconds=result['wait_seconds'])
        if result['action']=='send':
            n=norm(result['body']);
            if not n or n in st['sent_bodies']: result=end('Duplicate follow-up avoided; conversation closed.')
            else: st['sent_bodies'].add(n); outbound.setdefault(recipient,set()).add(n)
        if result['action']=='end': st['closed']=True
        st['replies'][turn]=result; return result
@app.post('/v1/teardown')
def teardown():
    with lock:
        for store in (contexts,conversations,sent,outbound,blocked,pauses,last_out,auto_block): store.clear()
        return {'accepted':True,'status':'cleared'}
@app.get('/')
def home(): return {'service':'Vera Context Assistant','status':'ready','health':'/v1/healthz','metadata':'/v1/metadata'}
