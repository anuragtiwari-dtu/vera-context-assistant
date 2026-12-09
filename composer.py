"""Grounded, deterministic WhatsApp composition. No external services."""
import re
from datetime import datetime, timezone

def clean(x): return str(x).replace('_',' ').strip()
def pct(x): return f'{abs(x)*100:g}%' if isinstance(x,(int,float)) else None
def date(x): return str(x)[:10] if x else ''
def active(m):
    offers=[o['title'] for o in m.get('offers',[]) if o.get('status')=='active' and o.get('title')]
    return next((o for o in offers if '@' in o), offers[0] if offers else '')
def offer_proposal(c,m):
    a=active(m)
    if a: return f'Use your active offer: {a}.'
    if c.get('slug') in ('dentists','pharmacies'): return 'Keep the draft informational and avoid unapproved clinical or medicine offers.'
    offers=c.get('offer_catalog',[])
    t=next((o.get('title') for o in offers if o.get('type')=='service_at_price' and o.get('title')),None)
    return f'For your approval only: {t}.' if t else 'Agree on service and price before publishing.'
def mixed(m,customer=None,category=None):
    if category is not None and (category.get('voice') or {}).get('code_mix') not in ('hindi_english_natural','english_primary_some_hindi'): return False
    if customer is not None: return str(customer.get('identity',{}).get('language_pref','')).lower() in ('hi','hi-en','hinglish','hindi')
    return any(str(x).lower().startswith('hi') for x in m.get('identity',{}).get('languages',[]))
def item_for(c,p):
    direct=p.get('top_item') or p.get('digest_item') or p.get('item')
    if isinstance(direct,dict): return direct
    key=p.get('top_item_id') or p.get('digest_item_id') or p.get('alert_id') or p.get('item_id')
    items=c.get('digest',[])
    if key: return next((i for i in items if i.get('id')==key),{})
    return items[0] if items else {}
def metric_anchor(m):
    perf=m.get('performance',{}); w=perf.get('window_days',30)
    if isinstance(perf.get('calls'),(int,float)): return f"{perf['calls']:,} calls in the last {w} days"
    if isinstance(perf.get('views'),(int,float)): return f"{perf['views']:,} profile views in {w} days"
    return ''
def consent_ok(t,c):
    if not c or c.get('merchant_id')!=t.get('merchant_id',t.get('payload',{}).get('merchant_id',c.get('merchant_id'))): return False
    consent=c.get('consent',{}); scopes=set(consent.get('scope',[])); k=t.get('kind')
    if not consent.get('opted_in_at') or consent.get('revoked_at') or consent.get('opted_out') or c.get('preferences',{}).get('reminder_opt_in') is False: return False
    allowed={'recall_due':{'recall_reminders'},'appointment_tomorrow':{'appointment_reminders'},'chronic_refill_due':{'refill_reminders'},'trial_followup':{'trial_followup','followup','appointment_reminders','trial_followups','program_updates'},'wedding_package_followup':{'bridal_package_followup','wedding_followup','wedding_package_followup','appointment_reminders','promotional_offers','service_followup'},'customer_lapsed_soft':{'winback_offers','promotional_offers','recall_reminders','renewal_reminders'},'customer_lapsed_hard':{'winback_offers','promotional_offers','renewal_reminders'},'supply_alert':{'recall_alerts'},'customer_recall_due':{'recall_reminders'}}
    return bool(scopes & allowed.get(k,{'promotional_offers'}))
def slots(p):
    v=p.get('available_slots') or p.get('next_session_options') or p.get('slots') or []
    return [s.get('label') or s.get('iso') if isinstance(s,dict) else str(s) for s in v][:2]
def customer_text(c,m,t,u):
    p=t.get('payload',{}); k=t.get('kind',''); ident=u.get('identity',{}); name=ident.get('name','there'); shop=m.get('identity',{}).get('name','our team'); hi=mixed(m,u,c); rel=u.get('relationship',{}); a=active(m); opts=slots(p); opts=[x for x in opts if x]; slot=' / '.join(opts); pref=clean(u.get('preferences',{}).get('preferred_slots','')); cta='binary_yes_stop'; next_step='booking'
    if k in ('recall_due','customer_recall_due'):
        service=clean(p.get('service_due') or 'follow-up visit'); due=date(p.get('due_date')); body=f'Your {service} recall'+(f' is due {due}' if due else ' reminder is here')+'.';
        if a and 'cleaning' in service.lower() and 'cleaning' in a.lower(): body+=f' {a}.'
        if slot: body+=f' Available: '+ ' / '.join(f'{i+1}) {x}' for i,x in enumerate(opts))+'.'; cta='open_ended'
    elif k=='appointment_tomorrow':
        ap=p.get('appointment',{}) if isinstance(p.get('appointment'),dict) else {}; when=p.get('appointment_time') or p.get('appointment_time_iso') or p.get('time') or p.get('slot') or ap.get('time') or ap.get('iso'); service=clean(p.get('service') or ap.get('service') or 'appointment'); body=f'Reminder: your {service} is scheduled for tomorrow'+(f' ({when})' if when else '')+'.'; next_step='confirmation'
        if not when and p.get('placeholder'): body='We have a reminder to check your next appointment; the exact time is not available here.'
    elif k=='chronic_refill_due':
        due=date(p.get('stock_runs_out_iso')); body='Your prescription refill reminder'+(f' — estimated supply through {due}' if due else '')+'. Please check your current prescription with our pharmacist.'; next_step='refill'
    elif k=='trial_followup':
        body='Thanks for trying a session'+(f" on {date(p.get('trial_date'))}" if p.get('trial_date') else '')+'.'; body+=f' Next available session: {slot}.' if slot else ' We can check the next session for you.'
    elif k=='wedding_package_followup':
        body='Hope your bridal trial went well'+(f" — wedding date {date(p.get('wedding_date'))} is on our record" if p.get('wedding_date') else '')+'. We can plan the next skin-prep consultation at your convenience.'
    elif k in ('customer_lapsed_soft','customer_lapsed_hard'):
        days=p.get('days_since_last_visit'); body=(f'It has been {days} days since your last visit.' if days is not None else f"Your last visit was {date(rel.get('last_visit'))}." if rel.get('last_visit') else 'We would love to welcome you back.'); body+=' If you would like to return, we can help plan a comfortable restart.' if c.get('slug')=='gyms' else ' We can help arrange a follow-up at your convenience.'
        if a and c.get('slug') not in ('dentists','pharmacies') and 'trial' not in a.lower(): body+=f' Current offer: {a}; eligibility to be confirmed.'
    else: body='We have a follow-up update for you and can check the details before arranging your next visit.'
    if pref and not slot and next_step=='booking': body+=f' We can check {pref} availability.'
    if len(opts)>1: tail='Kaunsa slot convenient hai? Reply 1 ya 2.' if hi else 'Reply 1 or 2 for your preferred slot.'; cta='multi_choice_slot'
    elif next_step=='confirmation': tail='Confirm karne ke liye YES, reminders band karne ke liye STOP.' if hi else 'Reply YES to confirm or STOP to opt out.'
    elif next_step=='refill': tail='Refill check ke liye YES, reminders band karne ke liye STOP.' if hi else 'Reply YES for a refill check or STOP to opt out.'
    else: tail='Aage badhne ke liye YES, reminders band karne ke liye STOP.' if hi else 'Reply YES to arrange the next step or STOP to opt out.'
    return f'Hi {name}, {shop} here. {body} {tail}',cta

# Category-specific practical actions; these are proposals, never claims of completed external work.
ACTIONS={'dentists':'a patient-friendly clinic update','salons':'a service-led booking post','restaurants':'a menu-led order or booking post','gyms':'a trial-session post','pharmacies':'a practical store update'}
QUESTIONS={'dentists':'which treatment are patients asking about most this week','salons':'which service is getting the most enquiries this week — hair spa, colour or something else','restaurants':'which dish are customers asking for most this week','gyms':'which class or training goal is drawing most enquiries this week','pharmacies':'which product category are customers asking for most this week'}
def planning(topic,m,c):
    a=active(m)
    if 'thali' in topic or 'corporate' in topic:
        return f'Here is a corporate lunch pilot: fixed thali menu, advance headcount, one pickup/delivery window and a feedback check after the first order.'+(f' Your current {a} is a useful reference, not a bulk quote.' if a else ' Confirm portion cost before setting a bulk price.')
    if 'kids' in topic or 'yoga' in topic:
        return 'Here is a kids yoga pilot: age-grouped beginner sessions, short movement games, breathing exercises, parent consent and a trial class. Set class size, age range and fees with the instructor before announcing.'
    return f'Here is a pilot for {clean(topic)}: define the audience, service, capacity and cost; test a small batch before expanding.'

def compose(category,merchant,trigger,customer=None):
    c,m,t,u=category or {},merchant or {},trigger or {},customer
    k=t.get('kind','update'); p=t.get('payload') or {}; identity=m.get('identity',{}); slug=c.get('slug',m.get('category_slug','')); hi=mixed(m,category=c); owner=identity.get('owner_first_name'); shop=identity.get('name','your business'); loc=identity.get('locality') or identity.get('city'); name=(f'Dr. {owner}' if slug=='dentists' else owner) if owner else shop; perf=m.get('performance',{}); peer=c.get('peer_stats',{}); agg=m.get('customer_aggregate',{}); a=active(m); anchor=metric_anchor(m); action=ACTIONS.get(slug,'a business update'); cta='binary_yes_stop'; fact=''; task=''; custom_tail=''; rationale=''; scope=t.get('scope','customer' if u else 'merchant')
    key=t.get('suppression_key') or f"{k}:{m.get('merchant_id','')}:{t.get('id','')}"
    if scope=='customer' or u is not None:
        if not consent_ok(t,u): return {'body':'','cta':'none','send_as':'merchant_on_behalf','suppression_key':key,'rationale':'WITHHELD: no matching customer consent, customer context or merchant relationship.'}
        if k=='chronic_refill_due' and slug!='pharmacies': return {'body':'','cta':'none','send_as':'merchant_on_behalf','suppression_key':key,'rationale':'WITHHELD: refill trigger is not applicable to this category.'}
        if k=='appointment_tomorrow' and p.get('placeholder'): return {'body':'','cta':'none','send_as':'merchant_on_behalf','suppression_key':key,'rationale':'WITHHELD: appointment details missing.'}
        body,cta=customer_text(c,m,t,u); return {'body':body,'cta':cta,'send_as':'merchant_on_behalf','suppression_key':key,'rationale':f'{k}: customer consent, relationship, available timing and preferred language checked; no booking or delivery claimed.'}
    if k in ('research_digest','category_research_digest_release','research_digest_release','regulation_change','cde_opportunity','supply_alert','category_research','compliance_update'):
        item=item_for(c,p); title=item.get('title'); source=item.get('source'); summary=item.get('summary'); n=item.get('trial_n'); deadline=date(p.get('deadline_iso')); fact=(f'{title}' if title else 'A category update is flagged, but its source details are not available')+(f' ({source})' if source else '')+'.';
        if summary: fact+=' '+summary.rstrip('.')+'.'
        if n: fact+=f' Trial size: {n:,}.'
        if deadline: fact+=f' Deadline in the alert: {deadline}.'
        if k=='supply_alert' and p.get('affected_batches'): fact+=f" Batches: {', '.join(p['affected_batches'])}."; task='a batch-check and quarantine checklist for pharmacist review'
        elif k=='regulation_change': task='a compliance checklist against the supplied update'
        elif k=='cde_opportunity':
            if p.get('credits'): fact+=f" {p['credits']} CDE credits."
            if p.get('fee'): fact+=f" Fee: {clean(p['fee'])}."
            task='a short registration checklist'
        else:
            if agg.get('high_risk_adult_count') is not None and 'high_risk' in str(item.get('patient_segment','')): fact+=f" Your records include {agg['high_risk_adult_count']} high-risk adults."
            elif anchor: fact+=f' Your listing logged {anchor}.'
            task='a short evidence summary and practical next steps'
        cta='open_ended' if k=='research_digest' else 'binary_yes_stop'
    elif k in ('perf_dip','perf_spike','seasonal_perf_dip'):
        metric=p.get('metric'); deltas=perf.get('delta_7d',{}); direction=-1 if 'dip' in k else 1
        if not metric:
            valid=[(x.removesuffix('_pct'),v) for x,v in deltas.items() if isinstance(v,(int,float)) and v*direction>0]; metric=max(valid,key=lambda x:abs(x[1]))[0] if valid else 'calls'
        delta=p.get('delta_pct',deltas.get(metric+'_pct')); window=p.get('window','7d'); actual=perf.get(metric); w=perf.get('window_days',30); peer_value=peer.get('avg_'+metric+'_30d') if w==30 else None
        if p.get('placeholder') and isinstance(delta,(int,float)) and delta*direction<=0: fact=f'The {clean(k)} alert needs a check: current {clean(metric)} data does not support that direction.'
        elif isinstance(delta,(int,float)) and delta!=0: fact=f"Your {clean(metric)} {'rose' if delta>0 else 'fell'} {pct(delta)} over {window}."
        else: fact=f'Your {clean(metric)} are flagged for review; the change is not quantified.'
        if isinstance(actual,(int,float)) and metric!='ctr': fact+=f' {actual:,} in {w} days'+(f' vs peer average {peer_value:,}' if isinstance(peer_value,(int,float)) else '')+'.'
        elif anchor: fact+=f' You logged {anchor}.'
        if p.get('likely_driver'): fact+=f" Possible driver: {clean(p['likely_driver'])}."
        if k=='seasonal_perf_dip': fact+=' The trigger flags a seasonal slowdown.'
        task=('a quick audit of listing visibility and enquiry conversion' if direction<0 else f'{action} to test what worked')
    elif k=='active_planning_intent':
        topic=p.get('intent_topic','the proposed service'); fact=planning(topic,m,c); fact=fact[0].lower()+fact[1:]; task='a ready-to-review launch message'; cta='open_ended'
    elif k=='review_theme_emerged':
        r=p if p.get('theme') else next(iter(sorted(m.get('review_themes',[]),key=lambda x: -x.get('occurrences_30d',0))),{}); theme=clean(r.get('theme','review feedback')); count=r.get('occurrences_30d'); fact=f'{count} reviews in the last 30 days mention {theme}.' if count is not None else f'Your reviews are flagged for a theme check.'; task='a short response draft and an operational fix for that feedback'
    elif k=='milestone_reached':
        metric=clean(p.get('metric','review count')); val=p.get('value_now',perf.get('review_count')); goal=p.get('milestone_value'); fact=f'Your {metric} is at {val}'+(f' — {goal-val} away from {goal}' if isinstance(goal,(int,float)) and isinstance(val,(int,float)) and goal>val else f' (milestone {goal})' if goal else '')+'.' if val is not None else f'Your listing has {anchor}; the milestone count is not supplied.' if anchor else 'A milestone is flagged for your listing.'; task='a genuine thank-you message that invites honest customer feedback'
    elif k in ('festival_upcoming','ipl_match_today','local_news_event','weather_heatwave','category_seasonal','category_trend_movement','competitor_opened'):
        if k=='festival_upcoming': fact=f"{p.get('festival','The upcoming seasonal event')}"+(f" is on {date(p.get('date'))}" if p.get('date') else ' is flagged for planning')+'.'; task=f'a calendar and {action}'
        elif k=='ipl_match_today': fact=f"{p.get('match','The match')}"+(f" at {p['venue']}" if p.get('venue') else '')+(f" on {p['match_time_iso'][:10]} at {p['match_time_iso'][11:16]}" if p.get('match_time_iso') else '')+'.'; fact+= ' This is a weekend match, so test takeaway demand rather than assume extra dine-in.' if p.get('is_weeknight') is False else ''; task='a match-day menu draft without inventing a discount'
        elif k=='competitor_opened':
            fact=(f"{p['competitor_name']} opened"+(f" {p['distance_km']} km away" if p.get('distance_km') is not None else '')+(f" with {p['their_offer']}" if p.get('their_offer') else '')+'.') if p.get('competitor_name') else 'A competitor-opening alert is present, but the competitor details are not supplied.';
            if not p.get('competitor_name') and perf.get('window_days')==30 and isinstance(perf.get('calls'),(int,float)) and isinstance(peer.get('avg_calls_30d'),(int,float)): fact+=f" Your last 30 days: {perf['calls']:,} calls vs category average {peer['avg_calls_30d']:,}."
            task='a listing comparison and a way to differentiate without a price war'
        elif k=='category_seasonal': fact=f"The {clean(p.get('season','seasonal'))} category update"+(': '+', '.join(re.sub(r'_([+-]\d+)$',r' \1%',clean(x).replace(' ','_')).replace('_',' ') for x in p['trends']) if p.get('trends') else ' flags a demand shift')+'.'; task='a shelf-priority checklist with stock and expiry checks' if slug=='pharmacies' else f'a seasonal {action}'
        else:
            sig=p.get('trend') or p.get('trend_signal') or p; query=sig.get('query') or sig.get('headline') or sig.get('event') or sig.get('title') or clean(k); delta=sig.get('delta_yoy'); fact=f'Category alert: {query}'+(f" ({pct(delta)} {'up' if delta>0 else 'down'} year-on-year)" if isinstance(delta,(int,float)) else '')+'.'; task=f'a timely {action}'
        if loc: fact+=f' For your {loc} location,'+ (f' use the active {a}.' if a and slug not in ('dentists','pharmacies') and k!='ipl_match_today' else ' focus on your own service strengths.')
    elif k in ('renewal_due','winback_eligible'):
        sub=m.get('subscription',{}); days=p.get('days_remaining',sub.get('days_remaining')); plan=p.get('plan',sub.get('plan')); amount=p.get('renewal_amount'); fact=f'Your {plan or "subscription"} plan '+(f'has {days} days remaining' if isinstance(days,(int,float)) and days>=0 else f"expired {p['days_since_expiry']} days ago" if p.get('days_since_expiry') is not None else 'is flagged for a renewal review')+'.';
        if amount is not None: fact+=f' Renewal amount: ₹{amount:,}.'
        if anchor: fact+=f' Your profile logged {anchor}.'
        task='a renewal value breakdown before you decide'
    elif k=='gbp_unverified': fact=f'Your Google Business Profile'+(f' in {loc}' if loc else '')+' is not verified.'; task='the verification checklist'+(f" for {clean(p['verification_path'])}" if p.get('verification_path') else '')
    elif k in ('curious_ask_due','scheduled_recurring','dormant_with_vera'):
        days=p.get('days_since_last_merchant_message'); fact=(f'We last heard from you {days} days ago. ' if days is not None else '')+(f'Your listing recorded {anchor}. ' if anchor else '')+'A quick check from your own customer enquiries:'; q=QUESTIONS.get(slug,'what service are customers asking about most this week'); custom_tail=q[0].upper()+q[1:]+'?'; cta='open_ended'
        if hi: custom_tail='Is hafte '+({'dentists':'patients sabse zyada kis treatment ke baare mein pooch rahe hain','salons':'kaunsi service ki sabse zyada enquiries aa rahi hain','restaurants':'customers sabse zyada kaunsi dish pooch rahe hain','gyms':'kaunsi class ki sabse zyada enquiries aa rahi hain','pharmacies':'kaunsi product category ki demand sabse zyada hai'}.get(slug,'kis service ki demand sabse zyada hai'))+'?'
    else:
        fact=f'Your listing logged {anchor}.' if anchor else f'An update is flagged for {shop}.'; task=f'a check of {clean(k)} and the relevant account details'
    if not custom_tail:
        if cta=='open_ended': custom_tail=(f'{task.capitalize()} chahiye?' if hi else f'Want {task}?')
        else: custom_tail=(f'Main {task} draft karun? YES reply karein.' if hi else f'Reply YES for {task} or STOP to opt out.')
    # Avoid a second question when the action is binary.
    if cta=='binary_yes_stop' and hi: custom_tail=f'{task.capitalize()} ke liye YES, messages band karne ke liye STOP.'
    body=f'{name}, {fact.strip()} {custom_tail}'.strip()
    rationale=f'{k}: {"trigger details and " if not p.get("placeholder") else "placeholder trigger; no invented event; "}current {slug or "category"} context, merchant facts and {"Hindi-English" if hi else "English"} language; one {cta} CTA.'
    return {'body':body,'cta':cta,'send_as':'vera','suppression_key':key,'rationale':rationale}
