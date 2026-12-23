#!/usr/bin/env python3
"""24-hour no-Google GPS forecast experiment. Python 3.11+, brotli; MCP optional for Autoto."""
from collections import Counter
import argparse, asyncio, concurrent.futures, datetime as dt, hashlib, json, math, os, pathlib, sqlite3, sys, time
from urllib.parse import urlencode, urlsplit
from urllib.request import urlopen
from zoneinfo import ZoneInfo
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from live_gateway import Raw, Stride, STRIDE, LITE, LINEAGE, MAX_AGE, normalize, stamp, utcnow
TZ=ZoneInfo('Asia/Jerusalem')
VERSION='stop-polyline-v2'
DEFAULT=['19732:52395','15826:52395','36699:52395:15826']
def iso(t): return t.isoformat()
def dumps(v): return json.dumps(v,ensure_ascii=False,separators=(',',':'),default=str)
def epoch(t): return stamp(t).timestamp()
def point(r): return float(r['gtfs_stop__lat']),float(r['gtfs_stop__lon'])
def distance(p,q):
    return math.hypot((p[0]-q[0])*111195,(p[1]-q[1])*111195*math.cos(math.radians((p[0]+q[0])/2)))
def project(p,stops):
    """Polyline of official stop coordinates (not road geometry); reject ambiguous parallel segments."""
    out=[]
    for i,(a,b) in enumerate(zip(stops,stops[1:])):
        a,b=point(a),point(b); scale=111195*math.cos(math.radians(p[0]))
        x,y=(b[1]-a[1])*scale,(b[0]-a[0])*111195
        u,v=(p[1]-a[1])*scale,(p[0]-a[0])*111195
        denom=x*x+y*y
        if denom<1:continue
        f=max(0,min(1,(u*x+v*y)/denom))
        out.append((math.hypot(u-f*x,v-f*y),i+f,i,f))
    if not out:return None,'empty_geometry'
    out.sort(); best=out[0]
    if best[0]>750:return None,'off_stop_polyline'
    if any(b[0]<best[0]+80 and abs(b[1]-best[1])>1.5 for b in out[1:]):return None,'ambiguous_projection'
    return best,None
def eligible(r,min_origin_minutes=30):
    return bool(r.get('gtfs_ride__start_time')) and epoch(r['arrival_time'])-epoch(r['gtfs_ride__start_time'])>=60*min_origin_minutes

def resolve_start(target,route):
    """Recover missing GTFS start only from the origin of the same complete ride."""
    if target.get('gtfs_ride__start_time'):
        return target
    rid=target['gtfs_ride_id']
    if not route or any(r['gtfs_ride_id']!=rid for r in route):
        raise ValueError('different or empty ride')
    ordered=sorted(route,key=lambda r:r['stop_sequence'])
    if ordered[0]['stop_sequence'] not in (0,1) or not any(r['id']==target['id'] for r in ordered):
        raise ValueError('missing origin or target')
    origin=ordered[0]['departure_time']
    if not origin or epoch(origin)>epoch(target['arrival_time']):
        raise ValueError('invalid origin departure')
    return dict(target,gtfs_ride__start_time=origin,start_time_source='same_gtfs_ride_origin_departure')
def match_trip(gps,targets):
    matches=[r for r in targets if str(r['gtfs_route__line_ref'])==gps['line_ref'] and str(r['gtfs_route__operator_ref'])==gps['operator_ref'] and abs(epoch(r['gtfs_ride__start_time'])-epoch(gps['scheduled_start']))<=60]
    exact=[r for r in matches if str(r['gtfs_ride__journey_ref'])==gps['journey_ref']]
    return exact[0] if len(exact)==1 else matches[0] if len(matches)==1 else None
def estimate(gps,route,target,received,template=False):
    p=(gps['lat'],gps['lon']); pr,reason=project(p,route)
    if pr is None:return {'status':reason}
    cross,progress,i,f=pr
    idx=next((j for j,r in enumerate(route) if r['id']==target['id']),None)
    if idx is None:return {'status':'target_not_in_route'}
    actual=epoch(gps['recorded_at']); observed_schedule=epoch(route[i]['departure_time'])+f*(epoch(route[i+1]['arrival_time'])-epoch(route[i]['departure_time']))
    remaining=epoch(target['arrival_time'])-observed_schedule
    now=received.timestamp()
    d={'status':'after_target' if progress>=idx else 'ok','geometry':'gtfs_stop_polyline','progress':progress,'target_progress':idx,'segment':i,'segment_fraction':f,'cross_track_m':cross,'distance_to_stop_m':distance(p,point(target)),'remaining_scheduled_seconds':remaining,'scheduled_at_position':iso(dt.datetime.fromtimestamp(observed_schedule,dt.timezone.utc)),'source_observed_at':gps['recorded_at'],'recorded_epoch':actual,'estimated_at':iso(received),'template':template,'official_arrival':None if template else target['arrival_time'],'schedule_delay_seconds':None if template else actual-observed_schedule}
    if progress<idx:
        # A prediction elapsed since the last observation is not evidence of arrival now.
        # Keep the projection for passage auditing, but abstain from publishing a false ETA.
        if not 0<=now-actual<=MAX_AGE:
            d['status']='stale_or_future_observation'
        elif remaining<=0:
            d['status']='nonpositive_remaining_schedule'
        elif actual+remaining<=now:
            d['status']='expired_prediction'
        else:
            d['eta']=iso(dt.datetime.fromtimestamp(actual+remaining,dt.timezone.utc))
    return d
def bracket_reason(a,b):
    """Explain rejection without changing the existing conservative geometry thresholds."""
    if not a or 'progress' not in a or 'progress' not in b:return 'missing_projection'
    if a.get('trip_id')!=b.get('trip_id') or a.get('template')!=b.get('template'):
        return 'different_geometry'
    if a.get('target',{}).get('id')!=b.get('target',{}).get('id'):
        return 'different_target'
    t1,t2=a['recorded_epoch'],b['recorded_epoch']; k=b['target_progress']
    if not (a['progress']<k<=b['progress'] and a['target_progress']==k):return 'no_crossing'
    if not 0<t2-t1<=180:return 'sample_gap'
    if k-a['progress']>1.0 or b['progress']-k>1.0:return 'segment_gap'
    if max(a['cross_track_m'],b['cross_track_m'])>150:return 'cross_track'
    if max(a['distance_to_stop_m'],b['distance_to_stop_m'])>1800:return 'too_far_from_stop'
    return None
def bracket(a,b):
    if bracket_reason(a,b):return None
    t1,t2=a['recorded_epoch'],b['recorded_epoch']; k=b['target_progress']
    t=t1+(t2-t1)*(k-a['progress'])/(b['progress']-a['progress'])
    return {'kind':'inferred_gps_bracket','earliest':iso(dt.datetime.fromtimestamp(t1,dt.timezone.utc)),'latest':iso(dt.datetime.fromtimestamp(t2,dt.timezone.utc)),'estimated':iso(dt.datetime.fromtimestamp(t,dt.timezone.utc)),'uncertainty_seconds':t2-t1,'template_geometry':bool(b.get('template'))}
class Journal:
    def __init__(self,path):
        self.db=sqlite3.connect(path);self.db.execute('PRAGMA journal_mode=WAL');self.db.execute('PRAGMA synchronous=FULL')
        self.db.execute('CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, ts TEXT NOT NULL, kind TEXT NOT NULL, key TEXT, data TEXT NOT NULL)')
        self.db.execute('CREATE INDEX IF NOT EXISTS event_lookup ON events(kind,key)');self.db.commit()
    def add(self,kind,key,data):
        self.db.execute('INSERT INTO events(ts,kind,key,data) VALUES(?,?,?,?)',(iso(utcnow()),kind,str(key),dumps(data)));self.db.commit()
    def latest(self,kind,key):
        row=self.db.execute('SELECT data FROM events WHERE kind=? AND key=? ORDER BY id DESC LIMIT 1',(kind,str(key))).fetchone()
        return json.loads(row[0]) if row else None
    def count(self,kind):return self.db.execute('SELECT count(*) FROM events WHERE kind=?',(kind,)).fetchone()[0]
    def close(self):self.db.execute('PRAGMA wal_checkpoint(TRUNCATE)');self.db.close()
def fetch_gtfs(name,qs):
    rows=[]
    for offset in range(0,10000,500):
        u=STRIDE+'/'+name+'/list?'+urlencode({**qs,'limit':500,'offset':offset})
        with urlopen(u,timeout=20) as r: raw=r.read(10_000_001)
        if len(raw)>10_000_000:raise ValueError('oversize GTFS')
        page=json.loads(raw)
        if not isinstance(page,list):raise ValueError('GTFS response not list')
        rows.extend(page)
        if len(page)<500:return rows
    raise ValueError('GTFS pagination limit reached')
def call_source(source,adapter,ref,now):
    started=utcnow(); t=time.monotonic()
    try:
        raw,truncated=adapter.rows(ref,now)
        valid=[];rejected={}
        for row in raw:
            p,reason=normalize(row,source,utcnow(),ref)
            if p and epoch(p['recorded_at'])<=utcnow().timestamp():valid.append(p)
            else:rejected[reason or 'future']=rejected.get(reason or 'future',0)+1
        return {'status':'ok','source':source,'lineage':LINEAGE,'ref':ref,'request_at':iso(started),'received_at':iso(utcnow()),'elapsed_ms':round((time.monotonic()-t)*1000),'raw':raw,'positions':valid,'rejected':rejected,'truncated':truncated}
    except Exception as e:return {'status':'error','source':source,'ref':ref,'lineage':LINEAGE,'request_at':iso(started),'received_at':iso(utcnow()),'elapsed_ms':round((time.monotonic()-t)*1000),'error_type':type(e).__name__}
async def autoto(stop):
    url=os.environ.get('AUTOTO_MCP_URL') or 'https://gateway.autotoapp.com/mcp'
    if not url:return {'status':'not_configured'}
    try:
        from mcp import ClientSession
        from mcp.client.streamable_http import streamablehttp_client
        if urlsplit(url).scheme!='https':return {'status':'invalid_url'}
        token=os.environ.get('AUTOTO_TOKEN')
        async with asyncio.timeout(20):
            async with streamablehttp_client(url,headers={'Authorization':'Bearer '+token} if token else {}) as streams:
                async with ClientSession(*streams[:2]) as session:
                    await session.initialize()
                    r=await session.call_tool('get_stop_arrivals',{'stopCode':stop})
                    return {'status':'error' if r.isError else 'ok','raw':r.model_dump(mode='json')}
    except Exception as e:return {'status':'error','error_type':type(e).__name__}
def baseline(stop):
    start=utcnow();r=asyncio.run(autoto(stop));return {'stop':stop,'request_at':iso(start),'received_at':iso(utcnow()),**r}
def summarize(j):
    events=j.db.execute("SELECT ts,kind,key,data FROM events WHERE kind IN ('tick','forecast','passage','baseline','schedule') ORDER BY id").fetchall()
    ticks=[]; forecasts=[]; passages={}; baselines=[]; suppliers={}; schedules={}
    for source,calls,ok,positions in j.db.execute("SELECT json_extract(data,'$.source'),count(*),sum(json_extract(data,'$.status')='ok'),sum(coalesce(json_array_length(data,'$.positions'),0)) FROM events WHERE kind='gps' GROUP BY 1"):
        suppliers[source]={'calls':calls,'ok':ok,'positions':positions}
    for ts,kind,key,raw in events:
        v=json.loads(raw)
        if kind=='tick':ticks.append(v)
        elif kind=='forecast':forecasts.append(v)
        elif kind=='passage':passages[key]=v
        elif kind=='baseline':baselines.append({'ts':ts,'stop':key,'status':v['status'],'raw':v.get('raw')})
        elif kind=='schedule':schedules[key]={'status':v['status'],'eligible':len(v.get('targets',[])),'rejected':len(v.get('rejected',[]))}
        elif kind=='gps':
            s=suppliers.setdefault(v['source'],{'calls':0,'ok':0,'positions':0});s['calls']+=1;s['ok']+=v['status']=='ok';s['positions']+=len(v.get('positions',[]))
    # Health/coverage, not accuracy: repeated samples from one vehicle cannot
    # count as independent trips. Legacy journals remain readable.
    reasons=Counter(); last={}; per_pair={}
    def coverage():
        return {'forecast_samples':0,'eta_samples':0,'trip_keys':set(),'eta_trip_keys':set(),'template_eta_samples':0}
    config=j.latest('run','config') or {}
    for p in config.get('pairs',[]):per_pair[':'.join(p[:2])]=coverage()
    for f in forecasts:
        k=f['key']; pair=':'.join(k.split(':')[:2])
        p=per_pair.setdefault(pair,coverage())
        p['forecast_samples']+=1;p['trip_keys'].add(k)
        if 'eta' in f:
            p['eta_samples']+=1;p['eta_trip_keys'].add(k);p['template_eta_samples']+=bool(f.get('template'))
        reason=bracket_reason(last.get(k),f)
        reasons[reason or 'accepted']+=1
        last[k]=f
    for p in per_pair.values():
        for field in ('trip_keys','eta_trip_keys'):p[field]=len(p[field])
    comparisons=[]
    for b in baselines:
        if b['status']!='ok':continue
        payload=b.get('raw') or {}
        if 'lines' not in payload:
            payload=payload.get('structuredContent') or payload
            if 'lines' not in payload and payload.get('content'):
                try:payload=json.loads(payload['content'][0]['text'])
                except (KeyError,TypeError,ValueError):continue
        for line in payload.get('lines',[]):
            for v in line.get('vehicles',[]):
                if v.get('status')!='live' or not v.get('expectedArrivalTime'):continue
                matching=[f for f in forecasts if 'eta' in f and f['gps']['line_ref']==str(line.get('lineRef')) and f['gps']['vehicle_ref']==str(v.get('vehicleRef')) and f['key'].split(':')[1]==b['stop'] and abs(epoch(f['estimated_at'])-epoch(b['ts']))<=60]
                if len(matching)==1:
                    f=matching[0];comparisons.append({'key':f['key'],'internal_at':f['estimated_at'],'baseline_at':b['ts'],'eta_internal':f['eta'],'eta_autoto':v['expectedArrivalTime'],'difference_seconds':epoch(f['eta'])-epoch(v['expectedArrivalTime'])})
    bins={}
    for f in forecasts:
        a=passages.get(f['key'])
        if not a or 'eta' not in f or a.get('template_geometry') or f.get('template') or epoch(f['estimated_at'])>=epoch(a['earliest']):continue
        actual=epoch(a['estimated']);h=(actual-epoch(f['estimated_at']))/60
        label='0-10' if h<10 else '10-30' if h<30 else '30+'
        bins.setdefault(label,[]).append((epoch(f['eta'])-actual)/60)
    return {'ticks':len(ticks),'first_tick':ticks[0] if ticks else None,'last_tick':ticks[-1] if ticks else None,'gps':suppliers,'schedules':schedules,'forecast_count':len(forecasts),'forecast_status_counts':dict(Counter(f['status'] for f in forecasts)),'coverage_by_pair':per_pair,'passage_candidate_reasons':dict(reasons),'eta_count':sum('eta' in f for f in forecasts),'passages':passages,'errors_by_horizon_minutes':{k:{'n':len(v),'mae':sum(map(abs,v))/len(v),'bias':sum(v)/len(v)} for k,v in bins.items()},'baseline':[{k:v for k,v in b.items() if k!='raw'} for b in baselines],'matched_autoto_comparisons':comparisons,'missing_trip_samples':j.count('missing'),'forecasts':forecasts,'google_api_calls':0,'note':'GPS bracket is inferred, not independently observed; stop polyline approximates road. Proxy error bins exclude template geometry and are not a verified accuracy benchmark. No baseline input to ETA.'}
def main(a):
    path=pathlib.Path(a.output);path.mkdir(parents=True,exist_ok=True);j=Journal(path/'events.sqlite')
    lock=(path/'recorder.lock').open('w')
    import fcntl;fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    pairs=[tuple(s.split(':')) for s in a.pair]
    if any(len(p) not in (2,3) or any(not v.isdigit() for v in p) for p in pairs):raise ValueError('use REF:STOP[:TEMPLATE_REF]')
    previous=j.latest('run','config')
    if previous and (previous['pairs']!=[list(p) for p in pairs] or previous.get('min_origin_minutes',30)!=a.min_origin_minutes):raise ValueError('resume config mismatch')
    start=stamp(previous['start']) if previous else utcnow()
    if not previous:j.add('run','config',{'start':iso(start),'duration_seconds':a.hours*3600,'pairs':pairs,'min_origin_minutes':a.min_origin_minutes,'version':VERSION,'code_sha256':hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),'interval_seconds':60,'baseline_interval_seconds':600,'google_api_calls':0})
    finish=start+dt.timedelta(hours=(previous['duration_seconds']/3600 if previous else a.hours))
    segment_end=min(finish,utcnow()+dt.timedelta(minutes=a.segment_minutes))
    refs=sorted({p[0] for p in pairs})
    adapters={'openbus_raw':Raw(),'stride_lite':Stride(LITE),'stride':Stride(STRIDE)}
    targets={}; routes={}; schedule_at={}; last_tick=j.latest('tick','minute')
    n=max(0,int((utcnow()-start).total_seconds()//60))
    if last_tick:n=max(n,last_tick['index']+1)
    if last_tick and n>last_tick['index']+1:j.add('gap','resume',{'from':last_tick['index']+1,'to':n-1})
    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
        while start+dt.timedelta(seconds=n*60)<segment_end:
            due=start+dt.timedelta(seconds=n*60);time.sleep(max(0,(due-utcnow()).total_seconds()))
            if utcnow()>=segment_end:break
            now=utcnow(); tick={'index':n,'due':iso(due),'started_at':iso(now),'local':iso(now.astimezone(TZ))}
            gps_jobs={(ref,s):pool.submit(call_source,s,ad,ref,now) for ref in refs for s,ad in adapters.items()}
            baseline_jobs={stop:pool.submit(baseline,stop) for stop in {p[1] for p in pairs} if n%10==0} 
            # One schedule lookup per distinct route/stop every 15 minutes; retain previous successful schedule on errors.
            for p in pairs:
                for ref in {p[0],p[-1] if len(p)==3 else p[0]}:
                    k=f'{ref}:{p[1]}'
                    if k in schedule_at and (now-schedule_at[k]).total_seconds()<900:continue
                    schedule_at[k]=now
                    try:
                        filt={'gtfs_stop__code':p[1],'gtfs_route__line_refs':ref,'arrival_time_from':iso(now-dt.timedelta(hours=4)),'arrival_time_to':iso(finish+dt.timedelta(hours=2))}
                        raw=fetch_gtfs('gtfs_ride_stops',filt);selected=[];rejected=[]
                        for r in raw:
                            try:
                                if not r.get('gtfs_ride__start_time'):
                                    rid=str(r['gtfs_ride_id'])
                                    if rid not in routes:
                                        cached=j.latest('route',rid)
                                        if cached:routes[rid]=cached['rows']
                                        else:
                                            rows=fetch_gtfs('gtfs_ride_stops',{'gtfs_ride_ids':rid,'order_by':'stop_sequence asc'})
                                            routes[rid]=sorted(rows,key=lambda row:row['stop_sequence']);j.add('route',rid,{'geometry':'stop_polyline','rows':routes[rid]})
                                    r=resolve_start(r,routes[rid])
                                if eligible(r,a.min_origin_minutes):selected.append(r)
                            except (KeyError,TypeError,ValueError,OSError) as e:
                                rejected.append({'ride_id':r.get('gtfs_ride_id'),'reason':type(e).__name__})
                        targets[k]=selected
                        j.add('schedule',k,{'status':'partial' if rejected else 'ok','query':filt,'raw':raw,'targets':targets[k],'rejected':rejected})
                    except Exception as e:
                        cached=j.latest('schedule',k)
                        if k not in targets and cached and cached['status']=='ok':targets[k]=cached['targets']
                        j.add('schedule',k,{'status':'error','error_type':type(e).__name__})
            gps={ref:[] for ref in refs}
            for (ref,s),future in gps_jobs.items():
                r=future.result();j.add('gps',f'{n}:{ref}:{s}',r);gps[ref].extend(r.get('positions',[]))
            for stop,future in baseline_jobs.items():j.add('baseline',stop,future.result())
            for p in pairs:
                ref,stop=p[:2];candidates=targets.get(f'{ref}:{stop}',[])
                # All known eligible trips are represented by an explicit missing/scheduled-only event when not matched.
                seen=set(); groups={}
                for g in gps[ref]:
                    key=(g['operator_ref'],g['vehicle_ref'],g['scheduled_start'])
                    groups.setdefault(key,[]).append(g)
                for records in groups.values():
                    records.sort(key=lambda g:g['recorded_at'],reverse=True);g=records[0]
                    key=f"{ref}:{stop}:{g['operator_ref']}:{g['vehicle_ref']}:{g['scheduled_start']}"
                    target=match_trip(g,candidates);template=False
                    if not target and len(p)==3:
                        alt=targets.get(f'{p[2]}:{stop}',[])
                        if alt:
                            target=min(alt,key=lambda r:abs(epoch(r['gtfs_ride__start_time'])-epoch(g['scheduled_start'])));template=True
                    f={'key':key,'tick':n,'gps':g,'all_observations':records,'version':VERSION,'estimated_at':iso(utcnow()),'service_day':stamp(g['scheduled_start']).astimezone(TZ).date().isoformat(),'status':'unmatched_gtfs'}
                    try:
                        if target:
                            rid=str(target['gtfs_ride_id'])
                            if not template:seen.add(rid)
                            if rid not in routes:
                                cached=j.latest('route',rid)
                                if cached:routes[rid]=cached['rows']
                                else:
                                    raw=fetch_gtfs('gtfs_ride_stops',{'gtfs_ride_ids':rid,'order_by':'stop_sequence asc'})
                                    routes[rid]=sorted(raw,key=lambda r:r['stop_sequence']);j.add('route',rid,{'geometry':'stop_polyline','rows':routes[rid]})
                            f.update({'trip_id':rid,'target':target,**estimate(g,routes[rid],target,utcnow(),template)})
                        if not template and target:f['service_day']=target['gtfs_route__date']
                        old=j.latest('forecast',key)
                        if not j.latest('passage',key):
                            actual=bracket(old,f)
                            if actual:j.add('passage',key,actual)
                    except Exception as e:f.update(status='error',error_type=type(e).__name__)
                    j.add('forecast',key,f)
                for r in candidates:
                    if str(r['gtfs_ride_id']) not in seen and epoch(r['gtfs_ride__start_time'])<=now.timestamp()<=epoch(r['arrival_time'])+3600:
                        j.add('missing',f"{ref}:{stop}:{r['gtfs_ride_id']}",{'tick':n,'target':r,'reason':'no_matched_fresh_gps'})
            tick.update(finished_at=iso(utcnow()),gps_positions=sum(map(len,gps.values())))
            j.add('tick','minute',tick)
            report=summarize(j);report['db_bytes']=sum(f.stat().st_size for f in path.glob('events.sqlite*'))
            tmp=path/'summary.tmp';tmp.write_text(dumps(report));tmp.replace(path/'summary.json')
            print(dumps({'tick':tick,'gps':report['gps'],'eta_count':report['eta_count'],'passage_count':len(report['passages']),'baseline':report['baseline'][-len(set(p[1] for p in pairs)):]}),flush=True)
            n+=1
            new=int((utcnow()-start).total_seconds()//60)
            if new>n:j.add('gap','overrun',{'from':n,'to':new-1});n=new
    j.close()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--pair',action='append');p.add_argument('--hours',type=float,default=24);p.add_argument('--segment-minutes',type=float,default=1440);p.add_argument('--output',default='eta-recording');p.add_argument('--min-origin-minutes',type=float,default=30)
    a=p.parse_args();a.pair=a.pair or DEFAULT
    if a.hours<=0 or a.segment_minutes<=0 or not math.isfinite(a.min_origin_minutes) or a.min_origin_minutes<0:p.error('positive durations and nonnegative minimum origin minutes required')
    main(a)
