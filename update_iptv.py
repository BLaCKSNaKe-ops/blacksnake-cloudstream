#!/usr/bin/env python3
"""Refresh a separate live-TV playlist from selected publisher CDNs."""
import argparse
import concurrent.futures
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import urllib.request
from urllib.parse import urlsplit, parse_qs
ROOT = Path(__file__).resolve().parent
SOURCE = "https://raw.githubusercontent.com/iptv-org/iptv/master/streams/tr.m3u"
HOSTS = ("trt.com.tr", "powerapp.com.tr", "tgrthaber.com", "daioncdn.net", "duhnet.tv", "turknet.ercdn.net", "mncdn.com")
CHANNELS = {
 "TRT1":"Genel", "TRT2":"Kültür", "TRT3":"Genel", "TRTArabi":"Haber",
 "TRTAvaz":"Genel", "TRTBelgesel":"Belgesel", "TRTCocuk":"Çocuk", "TRTDiyanetCocuk":"Çocuk",
 "TRTEBAIlkokul":"Eğitim", "TRTEBALise":"Eğitim", "TRTEBA":"Eğitim", "TRTGenc":"Genel",
 "TRTHaber":"Haber", "TRTKurdi":"Genel", "TRTMuzik":"Müzik", "TRTSporYildiz":"Spor", "TRTTurk":"Genel", "TRTWorld":"Haber",
 "ATV":"Genel", "A2TV":"Genel", "AHaber":"Haber", "ASpor":"Spor", "APara":"Ekonomi",
 "NOW":"Genel", "NTV":"Haber", "KanalD":"Genel", "StarTV":"Genel", "ShowTV":"Genel", "ShowTurk":"Genel", "TV8":"Genel", "Kanal7":"Genel",
 "HalkTV":"Haber", "BeyazTV":"Genel", "BloombergHT":"Ekonomi", "CNBCe":"Genel", "DreamTurk":"Müzik", "EuroD":"Genel", "KralPopTV":"Müzik",
 "PowerDance":"Müzik", "PowerLove":"Müzik", "PowerTurkTV":"Müzik", "PowerTurkAkustik":"Müzik", "PowerTurkSlow":"Müzik", "PowerTurkTaptaze":"Müzik", "PowerTV":"Müzik",
 "MinikaCocuk":"Çocuk", "MinikaGo":"Çocuk", "TGRTHaber":"Haber", "TVNET":"Haber", "360":"Genel", "24TV":"Haber", "TV4":"Genel"}
def safe_url(url):
 try:
  u = urlsplit(url)
  return (u.scheme == "https" and not u.username and not u.password and not u.port and bool(u.hostname)
   and any(u.hostname == h or u.hostname.endswith("." + h) for h in HOSTS)
   and not set(parse_qs(u.query)).intersection({"sid", "token", "expires"}))
 except ValueError:
  return False
def parse(text):
 if not text.lstrip("﻿").startswith("#EXTM3U"):
  raise ValueError("Not an M3U playlist")
 pending, chosen = None, {}
 for line in text.splitlines():
  line = line.strip()
  if line.startswith("#EXTINF:"):
   m = re.search(r'tvg-id="([^"]*)".*?,(.*)$', line)
   pending = m.groups() if m else None
  elif line and not line.startswith("#"):
   if pending:
    channel_id, name = pending
    key = channel_id.split(".")[0]
    if key in CHANNELS and safe_url(line) and key not in chosen:
     chosen[key] = {"id":channel_id, "name":name.strip(), "url":line, "group":CHANNELS[key]}
   pending = None
 return sorted(chosen.values(), key=lambda r:(r["group"],r["name"]))
def fetch(url, limit=2000000):
 req = urllib.request.Request(url, headers={"User-Agent":"BlackSnake-LiveTV/1.0"})
 with urllib.request.urlopen(req, timeout=18) as response:
  data = response.read(limit+1)
  if len(data)>limit:
   raise ValueError("Response size limit exceeded")
  return data.decode("utf-8-sig"), response.status
def probe(row):
 result = dict(row)
 try:
  body, code = fetch(row["url"],262144)
  if not body.lstrip().startswith("#EXTM3U"):
   raise ValueError("Response is not an HLS manifest")
  result.update(manifestAccessible=True,httpStatus=code)
 except Exception as error:
  result.update(manifestAccessible=False,error=str(error)[:200])
 return result
def playlist(rows):
 lines = ["#EXTM3U", "#PLAYLIST:BLaCKSNaKe Canlı TV"]
 for r in rows:
  lines += [f'#EXTINF:-1 tvg-id="{r["id"]}" group-title="{r["group"]}",{r["name"]}',r["url"]]
 return "\n".join(lines)+"\n"
def main():
 parser=argparse.ArgumentParser()
 parser.add_argument("--input",type=Path,help="Captured playlist; no live checks")
 args=parser.parse_args()
 text=args.input.read_text(encoding="utf-8-sig") if args.input else fetch(SOURCE)[0]
 rows=parse(text)
 if len(rows)<10:
  raise SystemExit("Refusing to replace playlist: too few usable entries")
 if args.input:
  checks=[dict(r,manifestAccessible=None) for r in rows]
 else:
  with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
   checks=list(pool.map(probe,rows))
 report={"checkedAt":datetime.now(timezone.utc).isoformat(),"source":SOURCE,"channels":len(rows),
  "mode":"captured_metadata" if args.input else "live_manifests",
  "accessibleManifests":sum(r.get("manifestAccessible") is True for r in checks),"playbackTested":False,
  "note":"Separate live-TV playlist; not a conversion of movie/series plugins. HTTP/HLS checks do not prove playback; region restrictions may affect checks.","checks":checks}
 for name,body in [("iptv-tr.m3u",playlist(rows)),("iptv-status.json",json.dumps(report,ensure_ascii=False,indent=2)+"\n")]:
  out=ROOT/name
  temp=out.with_suffix(out.suffix+".tmp")
  temp.write_text(body,encoding="utf-8")
  temp.replace(out)
 print(json.dumps({k:report[k] for k in ["channels","mode","accessibleManifests"]}))
if __name__=="__main__":
 main()
