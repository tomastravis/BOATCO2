#!/usr/bin/env python3
"""BOATCO2 out-of-sample validation: frozen 2024 kgCO2/nm vs 2025 actual.
Usage: validate_2025.py <emsa2025.xlsx> <boat_co2_data_list_2024.csv> <out.json>
Official source: EMSA THETIS-MRV public emission reports 2025.
Same filters as tools/build_ship_data.py: full ERs, positive fuel & 0<CO2/nm<=5000, dedupe IMO (last wins).
Size proxy: 2025 workbook technical efficiency / GT if present; else CO2/nm bands.
"""
import csv, json, math, sys
from collections import defaultdict
import openpyxl

def pct(vals,q):
    if not vals: return None
    s=sorted(vals); i=(len(s)-1)*q; lo,hi=math.floor(i),math.ceil(i)
    return s[lo] if lo==hi else s[lo]+(s[hi]-s[lo])*(i-lo)
def stats(rows):
    # rows: (pred, actual)
    n=len(rows)
    if not n: return {"n":0}
    ape=[abs(p-a)/a for p,a in rows]; pe=[(p-a)/a for p,a in rows]
    ratio=[a/p for p,a in rows]
    mp=sum(p for p,a in rows)/n; ma=sum(a for p,a in rows)/n
    cov=sum((p-mp)*(a-ma) for p,a in rows)
    vp=sum((p-mp)**2 for p,a in rows); va=sum((a-ma)**2 for p,a in rows)
    r=cov/math.sqrt(vp*va) if vp and va else None
    ss_res=sum((a-p)**2 for p,a in rows)
    # log metrics (scale-free, robust to huge ships)
    lpe=[math.log(p/a) for p,a in rows]
    return {"n":n,"mape_pct":100*sum(ape)/n,"median_ape_pct":100*pct(ape,.5),
      "p90_ape_pct":100*pct(ape,.9),"bias_pct_mean_pe":100*sum(pe)/n,
      "median_pe_pct":100*pct(pe,.5),"median_actual_over_pred":pct(ratio,.5),
      "mean_actual_over_pred":sum(ratio)/n,
      "calibration_factor_median":pct(ratio,.5),
      "within_10pct":100*sum(1 for x in ape if x<=.10)/n,
      "within_25pct":100*sum(1 for x in ape if x<=.25)/n,
      "within_50pct":100*sum(1 for x in ape if x<=.50)/n,
      "pearson_r":r,"r2_vs_mean":1-ss_res/va if va else None,
      "log_rmse":math.sqrt(sum(x*x for x in lpe)/n),
      "median_pred":pct([p for p,a in rows],.5),"median_actual":pct([a for p,a in rows],.5)}

xlsx, csv24, out = sys.argv[1], sys.argv[2], sys.argv[3]
ships24={}
with open(csv24) as f:
    for r in csv.DictReader(f):
        ships24[str(r["imo"]).strip()]={"name":r["name"],"type":r["ship_type"],
          "fuel":float(r["fuel_kg_per_nm_consumption"]),"co2":float(r["c02_kg_per_nm_emissions"])}
wb=openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
ws=wb["2025 Full ERs"]
rows=list(ws.iter_rows(values_only=True))
header=[str(c).strip() if c is not None else "" for c in rows[2]] if len(rows)>2 else []
# find columns by name, fall back to build_ship_data indices
def find(*subs, default=None):
    for i,h in enumerate(header):
        if all(s.lower() in h.lower() for s in subs): return i
    return default
c_imo=find("imo",default=0); c_name=find("name",default=1); c_type=find("ship type",default=2)
c_fuel=find("fuel consumption per distance",default=72)
c_co2=find("co2 emissions per distance",default=85)
if c_co2 is None: c_co2=find("co₂ emissions per distance",default=85)
c_gt=find("gross tonnage"); c_dwt=find("deadweight")
ships25={}; raw=0
for row in rows[3:]:
    if row[c_imo] is None: continue
    raw+=1
    imo=str(row[c_imo]).strip().removesuffix(".0")
    try: fuel,co2=float(row[c_fuel]),float(row[c_co2])
    except (TypeError,ValueError): continue
    if imo.isdigit() and row[c_name] and 0<fuel and 0<co2<=5000:
        gt=None
        for c in (c_gt,c_dwt):
            if c is not None:
                try: gt=float(row[c]); break
                except (TypeError,ValueError): pass
        ships25[imo]={"name":row[c_name],"type":row[c_type],"fuel":fuel,"co2":co2,"gt":gt}
matched=sorted(set(ships24)&set(ships25))
pairs=[(ships24[i]["co2"],ships25[i]["co2"]) for i in matched]
fuel_pairs=[(ships24[i]["fuel"],ships25[i]["fuel"]) for i in matched]
by_type=defaultdict(list); by_size=defaultdict(list); by_band=defaultdict(list)
for i in matched:
    by_type[ships25[i]["type"] or ships24[i]["type"]].append((ships24[i]["co2"],ships25[i]["co2"]))
    gt=ships25[i]["gt"]
    if gt:
        band="<10k GT" if gt<10000 else "10-30k" if gt<30000 else "30-60k" if gt<60000 else "60-100k" if gt<100000 else ">100k GT"
        by_size[band].append((ships24[i]["co2"],ships25[i]["co2"]))
    p=ships24[i]["co2"]
    band="<100" if p<100 else "100-250" if p<250 else "250-500" if p<500 else "500-1000" if p<1000 else ">1000"
    by_band[band].append((p,ships25[i]["co2"]))
# calibrated (median ratio) in-sample-on-2025 illustrative
cal=pct([a/p for p,a in pairs],.5)
cal_pairs=[(p*cal,a) for p,a in pairs]
# uncertainty band check: current app factors
unc=None
outliers=sorted(matched,key=lambda i:abs(math.log(ships24[i]["co2"]/ships25[i]["co2"])),reverse=True)[:15]
res={"header_row3":header,"cols":{"imo":c_imo,"name":c_name,"type":c_type,"fuel_per_nm":c_fuel,"co2_per_nm":c_co2,"gt":c_gt,"dwt":c_dwt},
 "n2024":len(ships24),"n2025_raw_full_rows":raw,"n2025_kept":len(ships25),
 "n_matched":len(matched),"new_in_2025":len(set(ships25)-set(ships24)),
 "lost_from_2024":len(set(ships24)-set(ships25)),
 "co2":stats(pairs),"fuel":stats(fuel_pairs),"co2_calibrated_median":stats(cal_pairs),
 "by_type":{k:stats(v) for k,v in sorted(by_type.items(),key=lambda kv:-len(kv[1]))},
 "by_gt_band":{k:stats(v) for k,v in by_size.items()},
 "by_pred_band_kg_per_nm":{k:stats(v) for k,v in by_band.items()},
 "outliers":[{"imo":i,"name":ships25[i]["name"],"type":ships25[i]["type"],
   "pred2024":ships24[i]["co2"],"actual2025":ships25[i]["co2"],
   "ratio_actual_pred":ships25[i]["co2"]/ships24[i]["co2"]} for i in outliers]}
sane=[(p,a) for p,a in pairs if 0.5<=a/p<=2]
res["co2_sane_ratio_0.5_2"]=stats(sane)
res["uncertainty_band_0.7_1.4_coverage_pct"]=100*sum(1 for p,a in pairs if 0.7*p<=a<=1.4*p)/len(pairs)
from collections import Counter
res["new_by_type"]=dict(Counter(ships25[i]["type"] for i in set(ships25)-set(ships24)).most_common())
res["lost_by_type"]=dict(Counter(ships24[i]["type"] for i in set(ships24)-set(ships25)).most_common())
json.dump(res,open(out,"w"),indent=1,default=str)
print(json.dumps({k:res[k] for k in ("n2024","n2025_kept","n_matched","new_in_2025","lost_from_2024","co2","fuel")},indent=1))
# (appended analysis printed only)
