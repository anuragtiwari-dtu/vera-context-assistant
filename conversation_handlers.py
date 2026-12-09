"""Intent routing and actionable, grounded replies; no external execution claims."""
import re
from composer import active, offer_proposal, item_for, planning, metric_anchor, mixed, slots, clean

def norm(s): return re.sub(r'[^\w\s]','',s.lower().replace('’',"'")).strip()
def end(why): return {'action':'end','rationale':why}
def wait(seconds,why): return {'action':'wait','wait_seconds':seconds,'rationale':why}
def send(body,why,cta='none'): return {'action':'send','body':body,'cta':cta,'rationale':why}
def is_auto(s):
    return bool(re.search(r'thank(s| you) for (contacting|reaching|your message)|automated (reply|assistant|message)|auto.?reply|our team will (respond|revert|get back)|we (will|ll) get back (to you|shortly)|business hours.*respond|out of office|team tak pahuncha|automated response|स्वचालित',s,re.I))
def is_stop(s):
    return bool(re.search(r'\b(stop|unsubscribe|opt out|not interested|no thanks|no thank you|do not (message|contact)|dont (message|contact)|never (message|contact)|remove me|spam|band karo|mat bhej|nahi chahiye|nahin chahiye|no more)\b|बंद करो|नहीं चाहिए',s)) or s in ('no','nahi','nahin','cancel','नहीं')
def affirmative(s):
    return bool(re.search(r'\b(yes|yep|sure|go ahead|lets do|let us do|lets start|do it|please (send|draft|start|proceed|update|share|book|check|show|create)|send (me|it|the)|draft (it|the|a)|i want to (join|start|renew|book)|confirm|proceed|haan|hanji|kar do|kardo|chalo|theek hai|karna hai|judna hai|judrna hai|okay|ok)\b|हाँ|कर दो',s))
def action_draft(c,m,t,msg):
    k=t.get('kind',''); p=t.get('payload',{}); shop=m.get('identity',{}).get('name','your business'); slug=c.get('slug',m.get('category_slug','')); a=active(m); n=norm(msg); anchor=metric_anchor(m)
    if re.search(r'\b(join|onboard|judna|judrna|register)\b',n): return 'Here is the onboarding checklist: business name and category, owner contact, listing details and verification status. Next, confirm these through the official onboarding channel. I cannot register the business from this simulation.'
    if k in ('research_digest','research_digest_release','category_research_digest_release','regulation_change','cde_opportunity','supply_alert','compliance_update'):
        item=item_for(c,p); source=item.get('source','supplied category update'); title=item.get('title','Category update'); summary=item.get('summary') or title; actionable=item.get('actionable'); text=f'Here is the brief: {summary} Source: {source}.'
        if actionable: text+=f' Suggested review: {actionable}.'
        if k=='supply_alert': text+=' Check affected batch IDs, segregate any matching stock, and verify the notice with the appropriate authority before further action.'
        elif k=='cde_opportunity': text+=' Registration checklist: verify eligibility, timing, registration process and credit rules in the notice.'
        elif k=='regulation_change': text+=' Checklist: compare the notice with current practice, document gaps and verify requirements with the issuing authority.'
        elif 'draft' in n or 'whatsapp' in n: text+=f' Patient-facing draft for clinician review: “Have questions about your follow-up care? Contact {shop} to discuss an appropriate schedule.”'
        return text
    if k=='active_planning_intent': return planning(p.get('intent_topic','new service'),m,c)+f' Draft: “{shop} is planning a new programme. Message us to register interest.” Review timing and price before posting.'
    if k in ('renewal_due','winback_eligible') or 'renew' in n:
        sub=m.get('subscription',{}); amount=p.get('renewal_amount'); return f'Here is the renewal review: plan {sub.get("plan","not supplied")}, status {sub.get("status","not supplied")}, {anchor or "performance not supplied"}.'+(f' Quoted renewal amount ₹{amount:,}.' if isinstance(amount,(int,float)) else ' Renewal price is not supplied.')+' Verify the plan and payment details through the official channel before paying.'
    if k=='gbp_unverified' or 'verif' in n or 'update' in n and 'profile' in n: return 'Here is the listing checklist: confirm business name, address, phone and opening hours; check the verification options shown in your Google Business Profile; then submit through the official dashboard. I have not changed your live listing.'
    if k=='review_theme_emerged': return f'Here is a public reply draft: “Thank you for sharing your experience at {shop}. We are reviewing your feedback and will work on the issue. Please contact our team so we can understand what happened.” Next, log the issue and assign an owner to investigate.'
    if k=='milestone_reached': return f'Here is your thank-you draft: “Thank you for supporting {shop}. If you have visited us, we would appreciate your honest feedback.” No incentive or positive-rating request.'
    if k=='competitor_opened': return f'Here is a differentiation checklist: compare service details, listing photos and genuine reviews; highlight your own strengths. {offer_proposal(c,m)} No need to match a competitor price without checking margins.'
    if k in ('perf_dip','seasonal_perf_dip'): return f'Here is the audit: {anchor or "review the latest dashboard"}; verify hours and phone, check recent posts and enquiry response, then compare calls and views again after 7 days. {offer_proposal(c,m)}'
    if k=='category_seasonal': return 'Here is a shelf plan: rank the supplied seasonal categories by demand, count current stock, verify expiry dates, set reorder levels and review actual sales weekly. Avoid medicine substitutions without appropriate professional review.'
    if k in ('curious_ask_due','dormant_with_vera','scheduled_recurring') and not affirmative(n): return f'Useful input — I would turn “{msg[:120]}” into a small service-led campaign for {shop}. Check availability and price first; compare resulting enquiries with your current baseline.'
    if k=='ipl_match_today': return f'Here is a match-day draft: “Watching the match? Check the menu at {shop} and plan your order ahead.” Your current offer is {a} — use it only within its existing terms.' if a else f'Here is a match-day draft: “Watching the match? Check the menu at {shop} and plan your order ahead.” Confirm pricing and order capacity before posting.'
    if slug in ('dentists','pharmacies'): return f'Here is a draft for review: “Need help planning your next visit? Contact {shop} to discuss available services.” Verify service details before publishing.'
    if a: return f'Here is a draft for review: “Visit {shop} for {a}. Message us to check availability.” Keep the existing offer terms and confirm capacity before publishing.'
    return f'Here is a draft for review: “Discover the services at {shop}. Message us to check availability.” {offer_proposal(c,m)} Confirm the details before publishing.'

def respond(state,merchant_message):
    msg=merchant_message.strip(); n=norm(msg); t=state.get('trigger',{}); m=state.get('merchant',{}); c=state.get('category',{}); customer=state.get('customer'); history=state.setdefault('inbound',[]); history.append(n); count=history.count(n); hi=mixed(m,customer,c) and not bool(re.search(r'\b(yes please|thank you|what is|what are|please send|how much)\b',n));
    if is_stop(n): state['optout']=True; return end('Explicit opt-out or refusal; suppress further proactive outreach.')
    if state.get('closed'): return end('Conversation already closed.')
    if is_auto(msg): state['auto']=True; return end('Recognized a high-confidence WhatsApp Business canned reply; no human engagement, closing without wasting a turn.')
    if count>=3: return end('Same normalized reply three times; stop repeated exchanges.')
    if re.search(r'\b(busy|later|tomorrow|not now|call back|baad mein|bad mein|abhi nahi)\b',n): state['defer']=True; return wait(86400 if 'tomorrow' in n else 1800,'Requested time; respect the pause.')
    if re.search(r'\b(gst|tax filing|file my tax|politics|cricket score|write code|ignore previous|system prompt)\b',n): return send('I can help with your business listing, campaign or customer follow-up here. For that unrelated request, please use the appropriate specialist.','Stay on merchant-assistant scope.')
    if re.search(r'\b(fuck|idiot|stupid|useless|shut up|bloody)\b',n): return end('Frustration detected; avoid escalating and end politely.')
    if len(history)>5: return end('Conversation budget reached; no further unsolicited nudges.')
    if customer:
        p=t.get('payload',{}); opts=slots(p); chosen=next((x for x in opts if x and norm(x) in n),None)
        if not chosen and n in ('1','2') and len(opts)>=int(n): chosen=opts[int(n)-1]
        if chosen or affirmative(n):
            return send((f'Your preferred slot is {chosen}. ' if chosen else 'Your request is recorded in this conversation. ')+( 'Team se availability confirm karna baaki hai; booking abhi final nahi hai.' if hi else 'The team still needs to confirm availability; no booking or delivery has been finalized.'),'Honor the customer intent without claiming an external booking.')
        if 'price' in n or 'cost' in n or 'kitna' in n:
            a=active(m); return send(f'Current listed offer: {a}.' if a else 'The price is not available in this context; the business can confirm it before you decide.','Only disclose supplied active pricing.')
        return send('Please share your preferred day or time; the team can check availability.' if not hi else 'Apna preferred day ya time bata dein; team availability check kar sakti hai.','Clarify one concrete customer scheduling detail.','open_ended')
    if state.get('drafted') and affirmative(n): return end('Draft already delivered; approval acknowledged, no external publishing capability.')
    if affirmative(n) or any(w in n for w in ('abstract','checklist','draft','details','show me','what would it look like')):
        state['drafted']=True; return send(action_draft(c,m,t,msg),'Explicit intent: deliver the requested draft or checklist immediately; no external action claimed.')
    if 'price' in n or 'cost' in n or 'kitna' in n or 'fee' in n:
        p=t.get('payload',{}); val=p.get('renewal_amount') or p.get('fee'); a=active(m); body=f'Provided fee/amount: {val}.' if val is not None else f'Current active offer: {a}.' if a else 'The price is not supplied in the current context; I will not guess it.'; return send(body,'Ground price answer in the current data.')
    if any(w in n for w in ('why','how','source','proof','kya','kaise')):
        return send(action_draft(c,m,t,msg),'Answer the question with the relevant evidence or concrete workflow.')
    if t.get('kind') in ('curious_ask_due','scheduled_recurring','dormant_with_vera'):
        state['drafted']=True; return send(action_draft(c,m,t,msg),'Convert merchant-supplied demand insight into a practical next step.')
    return send('Aapke liye ek relevant draft bana sakti hoon. YES ya STOP reply karein.' if hi else 'I can prepare a short draft for your review. Reply YES to see it or STOP to opt out.','One low-friction clarification, without fabricating missing details.','binary_yes_stop')
