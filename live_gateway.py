"""Bounded real-time GPS routing, comparison and fusion. No ETA inference."""
import json
import math
import re
import statistics
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from urllib.request import urlopen
import brotli
from provider_capture import observe

STRIDE = "https://open-bus-stride-api.hasadna.org.il"
LITE = "https://d2uqtzxw09mygh.cloudfront.net"
RAW = "https://open-bus-siri-requester.hasadna.org.il"
MAX_AGE = 180
SOURCES = ("openbus_raw", "stride_lite", "stride")
LINEAGE = "Israel MOT SIRI / OpenBus"
HTTP_TIMEOUT = 15
LIMIT = 100
def utcnow():
    return datetime.now(timezone.utc)

def stamp(value):
    if not isinstance(value, str):
        raise ValueError("missing timestamp")
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if t.utcoffset() is None:
        raise ValueError("timezone required")
    return t.astimezone(timezone.utc)

def fetch(url, limit=2_000_000):
    def request():
        with urlopen(url, timeout=HTTP_TIMEOUT) as response:
            data = response.read(limit + 1)
            if len(data) > limit:
                raise ValueError("oversize response")
            return data,response.status
    return observe(url,request)[0]

def normalize(row, source, now, line):
    try:
        if source == "openbus_raw":
            j = row["MonitoredVehicleJourney"]
            frame = j["FramedVehicleJourneyRef"]
            journey = str(frame["DataFrameRef"]) + "-" + str(frame["DatedVehicleJourneyRef"])
            loc = j["VehicleLocation"]
            values = (j["LineRef"], j["OperatorRef"], j["VehicleRef"], journey,
                      j["OriginAimedDepartureTime"], row["RecordedAtTime"], loc["Latitude"], loc["Longitude"])
        else:
            values = [row[k] for k in ("siri_route__line_ref","siri_route__operator_ref","siri_ride__vehicle_ref",
                      "siri_ride__journey_ref","siri_ride__scheduled_start_time","recorded_at_time","lat","lon")]
        ref, operator, vehicle, journey, start, recorded, lat, lon = values
        if str(ref) != line or any(v is None or not str(v).strip() for v in (operator, vehicle, journey)):
            return None, "identity"
        observed = stamp(recorded)
        age = (now - observed).total_seconds()
        if age < -5 or age > MAX_AGE:
            return None, "future" if age < -5 else "stale"
        lat, lon = float(lat), float(lon)
        if not (math.isfinite(lat) and math.isfinite(lon) and 29 <= lat <= 34 and 34 <= lon <= 36):
            return None, "position"
        return {"line_ref":line, "operator_ref":str(operator), "vehicle_ref":str(vehicle),
                "journey_ref":str(journey), "scheduled_start":stamp(start).isoformat(),
                "recorded_at":observed.isoformat(), "age_seconds":round(max(age,0),1),
                "lat":lat, "lon":lon, "source":source, "kind":"reported_gps"}, None
    except (KeyError, ValueError, TypeError, OverflowError):
        return None, "malformed"

def identity(r):
    return tuple(r[k] for k in ("operator_ref","line_ref","journey_ref","vehicle_ref","scheduled_start"))

def newest(rows):
    found = {}
    for r in rows:
        k = identity(r)
        if k not in found or r["recorded_at"] > found[k]["recorded_at"]:
            found[k] = r
    return list(found.values())

def meters(a,b):
    lat1,lat2 = map(math.radians,(a["lat"],b["lat"]))
    dl = math.radians(b["lon"]-a["lon"])
    dp = lat2-lat1
    x = math.sin(dp/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin(dl/2)**2
    return round(6371000*2*math.asin(min(1,math.sqrt(x))),1)

class Raw:
    def __init__(self, get=fetch):
        self.get=get
        self.lock=threading.Lock()
        self.cache=None
    def rows(self,line,now):
        with self.lock:
            t=time.monotonic()
            if self.cache is None or t-self.cache[0]>45:
                status=json.loads(self.get(RAW+"/daemon_status.json"))
                sid=status["last_snapshot_id"]
                if not isinstance(sid,str) or not re.fullmatch(r"\d{4}/\d{2}/\d{2}/\d{2}/\d{2}",sid):
                    raise ValueError("invalid snapshot path")
                snapshot_time=datetime.strptime(sid,"%Y/%m/%d/%H/%M").replace(tzinfo=timezone.utc)
                if not -5 <= (utcnow()-snapshot_time).total_seconds() <= MAX_AGE+60:
                    raise ValueError("snapshot not fresh")
                if self.cache is None or self.cache[1]!=sid:
                    raw=self.get(RAW+"/"+sid+".br")
                    decoder=brotli.Decompressor(); chunks=[]; size=0
                    for i in range(0,len(raw),4096):
                        chunk=decoder.process(raw[i:i+4096]); size+=len(chunk)
                        if size>16_000_000:
                            raise ValueError("decompressed snapshot too large")
                        chunks.append(chunk)
                    if not decoder.is_finished():
                        raise ValueError("incomplete snapshot")
                    d=json.loads(b"".join(chunks))["Siri"]["ServiceDelivery"]
                    if d.get("Status") is False:
                        raise ValueError("SIRI error status")
                    response=stamp(d["ResponseTimestamp"])
                    if not -5 <= (utcnow()-response).total_seconds() <= MAX_AGE:
                        raise ValueError("SIRI response not fresh")
                    visits=[]
                    for delivery in d["StopMonitoringDelivery"]:
                        visits.extend(delivery["MonitoredStopVisit"])
                    self.cache=(t,sid,visits,response)
                else:
                    self.cache=(t,*self.cache[1:])
            return [r for r in self.cache[2] if str(r.get("MonitoredVehicleJourney",{}).get("LineRef"))==line],False

class Stride:
    def __init__(self,base,get=fetch):
        self.base,self.get=base,get
    def rows(self,line,now):
        params={"recorded_at_time_from":(now-timedelta(seconds=MAX_AGE)).isoformat(timespec="seconds"),
                "recorded_at_time_to":(now+timedelta(seconds=5)).isoformat(timespec="seconds"),
                "siri_routes__line_ref":line,"order_by":"recorded_at_time desc","limit":LIMIT}
        rows=json.loads(self.get(self.base+"/siri_vehicle_locations/list?"+urlencode(params)))
        if not isinstance(rows,list):
            raise ValueError("expected array")
        return rows,len(rows)>=LIMIT

class LiveGateway:
    def __init__(self,adapters=None,clock=utcnow):
        self.adapters=adapters if adapters is not None else {
            "openbus_raw":Raw(), "stride_lite":Stride(LITE), "stride":Stride(STRIDE)}
        self.clock=clock
        # Bound parallel queries across all users, including raw-cache waits.
        self.slots=threading.BoundedSemaphore(2)
        self.cache_lock=threading.Lock()
        self.cache={}
        self.last_error={}
        self.last_request={}
        self.source_locks={s:threading.Lock() for s in self.adapters}
    def one(self,source,line):
        begin=time.monotonic()
        lock=self.source_locks[source]
        if not lock.acquire(blocking=False):
            return {"source":source,"status":"busy","response_ms":0,"positions":[]}
        try:
            key=(source,line)
            now=self.clock()
            with self.cache_lock:
                cached=self.cache.get(key)
                cooling=max(self.last_error.get(source,0),self.last_request.get(source,0)+1)>time.monotonic()
            if cached and time.monotonic()-cached[0]<30:
                rows,truncated=cached[1:]
                cache_hit=True
            elif cooling:
                return {"source":source,"status":"cooldown","response_ms":round((time.monotonic()-begin)*1000),"positions":[]}
            else:
                try:
                    with self.cache_lock:
                        self.last_request[source]=time.monotonic()
                    rows,truncated=self.adapters[source].rows(line,now)
                    with self.cache_lock:
                        # Bounded cache: never save raw personal requests; keys are public numeric line IDs.
                        if len(self.cache)>=128:
                            self.cache.pop(next(iter(self.cache)))
                        self.cache[key]=(time.monotonic(),rows,truncated)
                    cache_hit=False
                except Exception as e:
                    with self.cache_lock:
                        self.last_error[source]=time.monotonic()+20
                    return {"source":source,"status":"error","error_type":type(e).__name__,
                            "response_ms":round((time.monotonic()-begin)*1000),"positions":[]}
            valid=[]; rejected={}
            now=self.clock()
            for row in rows:
                value,reason=normalize(row,source,now,line)
                if value:
                    valid.append(value)
                else:
                    rejected[reason]=rejected.get(reason,0)+1
            positions=newest(valid)
            ages=[r["age_seconds"] for r in positions]
            return {"source":source,"status":"fresh" if positions else "no_fresh_data",
                    "response_ms":round((time.monotonic()-begin)*1000),"cache_hit":cache_hit,
                    "source_lineage":LINEAGE,"input_rows":len(rows),"rejected":rejected,
                    "vehicles":len(positions),"median_age_seconds":round(statistics.median(ages),1) if ages else None,
                    "max_age_seconds":max(ages) if ages else None,"truncated":truncated,
                    "accuracy":"unmeasured_no_independent_ground_truth","positions":positions}
        finally:
            lock.release()
    def query(self,line_ref,mode="compare"):
        if not isinstance(line_ref,str) or not re.fullmatch(r"[0-9]{1,8}",line_ref):
            raise ValueError("numeric MOT line_ref required, not public line number")
        if mode not in ("fallback","compare","merge"):
            raise ValueError("mode must be fallback, compare or merge")
        if not self.slots.acquire(blocking=False):
            return {"status":"busy","positions":[],"providers":[]}
        try:
            sources=list(self.adapters)
            if mode=="fallback":
                reports=[]
                for s in sources:
                    report=self.one(s,line_ref);reports.append(report)
                    if report["status"]=="fresh":
                        break
            else:
                with ThreadPoolExecutor(max_workers=len(sources)) as pool:
                    reports=[f.result() for f in [pool.submit(copy_context().run,self.one,s,line_ref) for s in sources]]
            # Recheck age after waiting for slow peers: no stale GPS can leak into live results.
            for report in reports:
                good=[]
                for p in report["positions"]:
                    age=(self.clock()-stamp(p["recorded_at"])).total_seconds()
                    if -5<=age<=MAX_AGE:
                        p["age_seconds"]=round(max(age,0),1);good.append(p)
                report["positions"]=good
                if report["status"]=="fresh" and not good:
                    report["status"]="no_fresh_data"
                if "vehicles" in report:
                    report["vehicles"]=len(good)
                    report["median_age_seconds"]=round(statistics.median(p["age_seconds"] for p in good),1) if good else None
                    report["max_age_seconds"]=max((p["age_seconds"] for p in good),default=None)
            fresh=[r for r in reports if r["status"]=="fresh"]
            selected=min(fresh,key=lambda r:(r["truncated"],-r["vehicles"],r["median_age_seconds"],r["response_ms"])) if fresh else None
            grouped={}
            for r in fresh:
                for p in r["positions"]:
                    grouped.setdefault(identity(p),[]).append(p)
            comparisons=[]; fused=[]
            for observations in grouped.values():
                best=max(observations,key=lambda p:p["recorded_at"])
                compared=[]
                for i,a in enumerate(observations):
                    for b in observations[i+1:]:
                        delta=abs((stamp(a["recorded_at"])-stamp(b["recorded_at"])).total_seconds())
                        compared.append({"sources":[a["source"],b["source"]],"time_delta_seconds":delta,
                                         "distance_meters":meters(a,b),"same_timestamp":delta==0})
                comparisons.extend(compared)
                fused.append({**best,"sources":[p["source"] for p in observations],"observations":observations,
                              "same_time_conflict":any(c["same_timestamp"] and c["distance_meters"]>100 for c in compared)})
            return {"status":"fresh" if selected else "no_fresh_data","mode":mode,"line_ref":line_ref,
                    "selected_source":selected["source"] if selected else None,
                    "positions":fused if mode=="merge" else (selected["positions"] if selected else []),
                    "providers":reports,"comparisons":comparisons,"independent_upstream_count":1 if fresh else 0,
                    "max_age_seconds":MAX_AGE,"eta_available":False,
                    "note":"Reported GPS only; no stop ETA or independently verified accuracy. Shared MOT/OpenBus lineage."}
        finally:
            self.slots.release()

