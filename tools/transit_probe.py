#!/usr/bin/env python3
"""Multi-provider diagnostic. Install mcp; configure GOTHERE_MCP_URL and AUTOTO_MCP_URL."""
import argparse, asyncio, os, json, time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from contextlib import AsyncExitStack

async def main(a):
    now=datetime.now(timezone.utc)
    report={'stop':a.stop,'line':a.line,'started_at':now.isoformat(),'calls':[]}
    try:
        from mcp import ClientSession
        from mcp.client.streamable_http import streamablehttp_client
    except ImportError:
        raise SystemExit('Install dependencies: python -m pip install -r requirements.txt')
    async with AsyncExitStack() as stack:
        sessions={}
        discovered={}
        report['tools_list']={}
        for name in ('GOTHERE','AUTOTO'):
            url=getattr(a,name.lower()+'_url') or os.getenv(name+'_MCP_URL')
            if not url:
                report['calls'].append({'provider':name,'status':'not_configured'})
                continue
            try:
                token=os.getenv(name+'_TOKEN')
                headers={'Authorization':'Bearer '+token} if token else {}
                streams=await stack.enter_async_context(streamablehttp_client(url,headers=headers))
                s=await stack.enter_async_context(ClientSession(*streams[:2]))
                await asyncio.wait_for(s.initialize(),90)
                names=set()
                cursor=None
                while True:
                    listing=await asyncio.wait_for(s.list_tools(cursor=cursor),90)
                    names.update(t.name for t in listing.tools)
                    cursor=listing.nextCursor
                    if not cursor: break
                discovered[name]=names
                report['tools_list'][name]=sorted(names)
                sessions[name]=s
            except Exception as e:
                report['calls'].append({'provider':name,'status':'error','error':str(e)})
        async def call(provider,tool,args):
            t=time.monotonic()
            row={'provider':provider,'tool':tool,'args':args,'requested_at':datetime.now(timezone.utc).isoformat()}
            try:
                if provider not in sessions: raise RuntimeError('server unavailable')
                if tool not in discovered[provider]:
                    row['status']='not_exposed'
                    return None
                r=await asyncio.wait_for(sessions[provider].call_tool(tool,args),90)
                row['raw']=r.model_dump(mode='json')
                row['status']='error' if r.isError else 'ok'
                data=r.structuredContent
                if data is None:
                    data=[json.loads(x.text) for x in r.content if x.type=='text']
                    data=data[0] if len(data)==1 else data
                if isinstance(data,dict) and isinstance(data.get('text'),str): data=json.loads(data['text'])
                row['data']=data
                return data
            except Exception as e: row.update(status='error',error=str(e))
            finally:
                row['elapsed_ms']=round((time.monotonic()-t)*1000)
                report['calls'].append(row)
        sched,autoto,*_=await asyncio.gather(
            call('GOTHERE','scheduled_arrivals',{'stopCode':a.stop,'line':a.line,'from_time':now.isoformat()}),
            call('AUTOTO','get_stop_arrivals',{'stopCode':a.stop}),
            call('GOTHERE','capabilities',{}),
            call('GOTHERE','route_provider_status',{}))
        refs=set()
        if isinstance(sched,dict):
            payload=sched.get('result',{}).get('structuredContent',{}) or {}
            for d in payload.get('departures',[])+payload.get('directions',[]):
                if d.get('routeId'): refs.add(str(d['routeId']))
        if isinstance(autoto,dict):
            refs.update(str(d['lineRef']) for d in autoto.get('lines',[]) if str(d.get('lineName'))==a.line and d.get('lineRef'))
        if a.line_ref: refs=set(a.line_ref)
        tasks=[]
        directions={str(d['routeId']):d['directionId'] for d in (payload.get('directions',[])+payload.get('departures',[]) if isinstance(sched,dict) else []) if d.get('routeId') and d.get('directionId')}
        coords={}
        if a.origin and a.destination:
            coords=dict(zip(('origin_lat','origin_lon','destination_lat','destination_lon'),map(float,(a.origin+','+a.destination).split(','))))
        for direction in sorted(set(directions.values())) or [None]:
            args={'stopCode':a.stop,'line':a.line,**coords}
            if direction: args['directionId']=direction
            tasks.append(call('GOTHERE','live_arrivals',args))
            if direction: tasks.append(call('GOTHERE','scheduled_arrivals',{'stopCode':a.stop,'line':a.line,'directionId':direction,'from_time':now.isoformat()}))
        for ref in sorted(refs):
            tasks.extend([
                call('AUTOTO','get_stop_arrivals',{'stopCode':a.stop,'lineRef':ref}),
                call('GOTHERE','live_vehicle_positions',{'line_ref':ref,'mode':'compare'}),
                call('GOTHERE','stride_query',{'endpoint':'gtfs_ride_stops','filters':{'arrival_time_from':now.isoformat(),'arrival_time_to':(now+timedelta(hours=a.hours)).isoformat(),'gtfs_stop__code':a.stop,'gtfs_route__line_refs':ref},'limit':100})])
        if a.origin and a.destination:
            olat,olon=map(float,a.origin.split(','))
            dlat,dlon=map(float,a.destination.split(','))
            tasks.append(call('GOTHERE','google_plan_journey',{'origin_lat':olat,'origin_lon':olon,'destination_lat':dlat,'destination_lon':dlon,'departure_time':now.isoformat()}))
        else: report['calls'].append({'provider':'Google','status':'skipped','reason':'requires origin and destination'})
        await asyncio.gather(*tasks)
        report['line_refs']=sorted(refs)
    report['finished_at']=datetime.now(timezone.utc).isoformat()
    report['limitations']=['GPS is not stop ETA','Google estimate basis unknown','Rav-Pass manual only','Direct MOT not connected','Most providers accessed through GoThere']
    if a.ravpass: report['ravpass_manual']=json.loads(Path(a.ravpass).read_text())
    out=Path(a.output); out.mkdir(parents=True,exist_ok=True)
    p=out/f'{a.stop}_{a.line}_{now.strftime("%Y%m%dT%H%M%S%fZ")}.json'
    p.write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str))
    print(p)
    for r in report['calls']: print(r['provider'],r.get('tool',''),r['status'],r.get('elapsed_ms',''))
    return 0 if any(r['status']=='ok' for r in report['calls']) else 1

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('stop'); p.add_argument('line'); p.add_argument('--line-ref',action='append')
    p.add_argument('--gothere-url'); p.add_argument('--autoto-url')
    p.add_argument('--origin'); p.add_argument('--destination')
    p.add_argument('--hours',type=float,default=4); p.add_argument('--output',default='reports')
    p.add_argument('--ravpass')
    raise SystemExit(asyncio.run(main(p.parse_args())))
