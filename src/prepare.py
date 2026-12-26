"""Canonical order fact and fixed-cost ledger for Zippto v1.1."""
from pathlib import Path
import argparse, json, sqlite3, urllib.request, zipfile, tempfile
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
LAUNCH = pd.Timestamp("2026-09-28")
END = pd.Timestamp("2026-11-23")
START = pd.Timestamp("2026-08-03")
URL = "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797833337810-zippto_night_owl_v1.1.zip"
ALIASES = {"bengaluru":"Bengaluru","bangalore":"Bengaluru","blr":"Bengaluru","mumbai":"Mumbai","bombay":"Mumbai","gurugram":"Gurugram","gurgaon":"Gurugram","hyderabad":"Hyderabad","hyd":"Hyderabad"}

def download(destination):
    destination.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        z = Path(td)/"dataset.zip"
        urllib.request.urlretrieve(URL, z)
        with zipfile.ZipFile(z) as f:
            for member in f.namelist():
                name = Path(member).name
                if name in {"orders.csv","customers.csv","stores.csv","riders.csv","experiment_assignment.csv","cost_rider_by_hour.csv","cost_sheet.json","README.md","questions.md"}:
                    (destination/name).write_bytes(f.read(member))

def prepare(raw_dir, out=ROOT/"data"):
    out.mkdir(parents=True, exist_ok=True)
    O = pd.read_csv(raw_dir/"orders.csv")
    C = pd.read_csv(raw_dir/"customers.csv")
    S = pd.read_csv(raw_dir/"stores.csv")
    R = pd.read_csv(raw_dir/"riders.csv")
    E = pd.read_csv(raw_dir/"experiment_assignment.csv")
    H = pd.read_csv(raw_dir/"cost_rider_by_hour.csv")
    cost = json.loads((raw_dir/"cost_sheet.json").read_text())
    assert C.customer_id.is_unique and S.store_id.is_unique and R.rider_id.is_unique and E.customer_id.is_unique
    assert set(C.customer_id)==set(E.customer_id)
    raw = O.copy()
    audit = {"raw_rows":len(O),"raw_status":O.status.value_counts().to_dict(),
             "raw_exact_duplicates":int(O.duplicated().sum()),"raw_duplicate_ids":int(O.duplicated("order_id").sum()),
             "raw_noncanonical_city":int((~O.city.isin(S.city)).sum()),
             "raw_city_variants":O.city.value_counts().to_dict(),
             "raw_utc":int(O.created_at.str.endswith("Z").sum()),"raw_test":int(O.is_test.sum()),
             "raw_blank_promo":int(O.promo_code.isna().sum()),"raw_missing_delivery_minutes":int(O.delivered_minutes.isna().sum())}
    utc=O.created_at.str.endswith("Z")
    assert utc.equals(O.source_system.eq("legacy_pos")), "Source flag disagrees with UTC suffix"
    O["ist"]=pd.to_datetime(O.created_at.str.replace("T"," ",regex=False).str.removesuffix("Z"),format="%Y-%m-%d %H:%M:%S")+pd.to_timedelta(utc.astype(int)*330,unit="min")
    O["raw_hour"]=pd.to_datetime(raw.created_at.str.replace("T"," ",regex=False).str.removesuffix("Z"),format="%Y-%m-%d %H:%M:%S").dt.hour
    audit["raw_utc_band_changed"]=int((utc & ((O.raw_hour<4)!=(O.ist.dt.hour<4))).sum())
    audit["raw_utc_date_changed"]=int((utc & (O.created_at.str[:10]!=O.ist.dt.strftime("%Y-%m-%d"))).sum())
    O["city"]=O.city.str.strip().str.lower().map(ALIASES)
    assert O.city.notna().all()
    business_cols=[x for x in O.columns if x not in ["created_at","source_system","raw_hour"]]
    # Fail rather than arbitrarily choosing if duplicate business facts disagree.
    canon=O[business_cols].drop_duplicates()
    assert canon.order_id.is_unique, "Conflicting normalized event IDs"
    audit["normalized_conflicting_ids"]=int(canon.order_id.duplicated().sum())
    audit["duplicate_rows_removed"]=len(O)-len(canon)
    audit["nonexact_duplicates_removed"]=audit["duplicate_rows_removed"]-audit["raw_exact_duplicates"]
    audit["post_dedup_rows"]=len(canon)
    audit["post_dedup_status"]=canon.status.value_counts().to_dict()
    audit["test_removed"]=int(canon.is_test.sum())
    canon=canon[~canon.is_test].copy()
    audit["after_test_rows"]=len(canon)
    audit["cancelled_excluded"]=int(canon.status.eq("CANCELLED").sum())
    delivered=canon[canon.status.eq("DELIVERED")].copy()
    refunds=canon[canon.status.eq("REFUNDED")].copy()
    assert refunds.order_id.str.endswith("-R").all() and (refunds.gmv<0).all()
    refunds["base_id"]=refunds.order_id.str.removesuffix("-R")
    refund_sums=refunds.groupby("base_id").gmv.sum().mul(-1)
    audit["refund_events"]=len(refunds)
    audit["refund_orphans"]=int((~refunds.base_id.isin(delivered.order_id)).sum())
    assert audit["refund_orphans"]==0
    delivered["refund"]=delivered.order_id.map(refund_sums).fillna(0)
    assert (delivered.refund<=delivered.gmv+0.01).all()
    audit["delivered_orders"]=len(delivered)
    audit["refunded_orders"]=int(delivered.refund.gt(0).sum())
    audit["refund_total"]=float(delivered.refund.sum())
    audit["delivered_missing_minutes"]=int(delivered.delivered_minutes.isna().sum())
    audit["delivered_city_mismatch_store"]=int((delivered.city!=delivered.store_id.map(S.set_index("store_id").city)).sum())
    audit["delivered_city_mismatch_rider"]=int((delivered.city!=delivered.rider_id.map(R.set_index("rider_id").city)).sum())
    audit["delivered_city_mismatch_customer"]=int((delivered.city!=delivered.customer_id.map(C.set_index("customer_id").city)).sum())
    assert audit["delivered_city_mismatch_store"]==audit["delivered_city_mismatch_rider"]==audit["delivered_city_mismatch_customer"]==0
    assert delivered.delivered_minutes.notna().all()
    delivered["date"]=delivered.ist.dt.normalize()
    delivered["hour"]=delivered.ist.dt.hour
    delivered["band"]=np.where(delivered.hour.lt(4),"Night","Day")
    delivered["week"]=((delivered.date-START).dt.days//7+1).astype(int)
    delivered["since_launch"]=delivered.ist.ge(LAUNCH)
    delivered["on_time"]=delivered.delivered_minutes.le(delivered.promised_minutes).astype(int)
    delivered["net_gmv"]=delivered.gmv-delivered.refund
    delivered["rider_cost"]=delivered.hour.map(H.set_index("hour").rider_cost_per_order)
    delivered["packaging"]=cost["packaging_cost_per_order"]
    delivered["net_revenue"]=cost["gross_margin_on_goods"]*(delivered.gmv-delivered.discount)+delivered.delivery_fee
    delivered["net_revenue_refund_adjusted"]=cost["gross_margin_on_goods"]*(delivered.net_gmv-delivered.discount)+delivered.delivery_fee
    delivered["variable_cm"]=delivered.net_revenue-delivered.rider_cost-delivered.packaging
    delivered=delivered.merge(E[["customer_id","experiment_group"]],on="customer_id",how="left",validate="many_to_one")
    assert delivered.experiment_group.notna().all()
    delivered=delivered.merge(S[["store_id","night_enabled"]],on="store_id",how="left",validate="many_to_one")
    assert delivered.night_enabled.notna().all() and delivered.rider_cost.notna().all()
    post_night=delivered.since_launch & delivered.band.eq("Night")
    assert delivered.loc[post_night,"night_enabled"].all()
    assert not (delivered.band.eq("Night") & ~delivered.since_launch).any()
    assert delivered.date.between(START,END-pd.Timedelta(days=1)).all()
    nights=pd.DataFrame({"date":pd.date_range(LAUNCH,END-pd.Timedelta(days=1))})
    ledger=S[S.night_enabled][["store_id","city"]].merge(nights,how="cross")
    observed=delivered[post_night].groupby(["store_id","date"]).size().rename("orders")
    ledger=ledger.merge(observed,on=["store_id","date"],how="left",validate="one_to_one")
    ledger.orders=ledger.orders.fillna(0).astype(int)
    ledger["fixed_cost"]=cost["night_store_cost_per_store_per_night_inr"]
    ledger["week"]=((ledger.date-START).dt.days//7+1).astype(int)
    ledger["empty_cost"]=np.where(ledger.orders.eq(0),ledger.fixed_cost,0)
    night=delivered.loc[post_night,["store_id","city","date"]].merge(ledger[["store_id","date","orders","fixed_cost"]],on=["store_id","date"],how="left",validate="many_to_one")
    # Active store-night cost directly allocated to its orders. Empty store-night costs
    # pooled across that city-date's night orders for sliceable financial reporting.
    city_day=ledger.groupby(["city","date"]).empty_cost.sum()
    city_n=delivered[post_night].groupby(["city","date"]).size()
    assert (city_day[city_day.gt(0)].index.isin(city_n.index)).all()
    night=night.merge(city_day.rename("empty_cost"),on=["city","date"],how="left").merge(city_n.rename("city_n"),on=["city","date"],how="left")
    delivered["direct_store_cost"]=0.0
    delivered["empty_store_cost"]=0.0
    delivered.loc[post_night,"direct_store_cost"]=(night.fixed_cost/night.orders).to_numpy()
    delivered.loc[post_night,"empty_store_cost"]=(night.empty_cost/night.city_n).to_numpy()
    delivered["store_cost"]=delivered.direct_store_cost+delivered.empty_store_cost
    delivered["cm"]=delivered.variable_cm-delivered.store_cost
    delivered["cm_refund_adjusted"]=delivered.net_revenue_refund_adjusted-delivered.rider_cost-delivered.packaging-delivered.store_cost
    assert np.isclose(delivered.store_cost.sum(),ledger.fixed_cost.sum())
    audit.update({"night_enabled_stores":int(S.night_enabled.sum()),"store_nights":len(ledger),
                  "empty_store_nights":int(ledger.orders.eq(0).sum()),"fixed_cost_total":float(ledger.fixed_cost.sum()),
                  "empty_store_cost_total":float(ledger.empty_cost.sum()),"post_launch_orders":int(delivered.since_launch.sum()),
                  "post_launch_night_orders":int(post_night.sum()),"post_clean_noncanonical_cities":int((~delivered.city.isin(S.city)).sum()),
                  "post_clean_duplicate_ids":int(delivered.order_id.duplicated().sum()),"post_clean_test_rows":int(delivered.is_test.sum())})
    # Clean fact excludes raw timestamps and redundant raw IDs; notebook/SQL reproduces all metrics.
    keep=["order_id","customer_id","store_id","city","ist","date","hour","band","week","since_launch","gmv","discount","delivery_fee","refund","net_gmv","promised_minutes","delivered_minutes","on_time","rider_cost","packaging","net_revenue","net_revenue_refund_adjusted","variable_cm","direct_store_cost","empty_store_cost","store_cost","cm","cm_refund_adjusted","experiment_group"]
    fact=delivered[keep].sort_values("order_id").reset_index(drop=True)
    assigned=E.merge(C,on="customer_id",validate="one_to_one")
    fact.to_parquet(out/"orders_clean.parquet",index=False,compression="zstd")
    assigned.to_parquet(out/"assigned_users.parquet",index=False,compression="zstd")
    ledger.to_csv(out/"store_nights.csv",index=False)
    (out/"audit.json").write_text(json.dumps(audit,indent=2))
    # SQLite database is generated locally; parquet is the compact deployment artifact.
    return fact,assigned,ledger,audit

def create_db(fact,assigned,ledger,audit,path):
    with sqlite3.connect(path) as db:
        fact.to_sql("orders",db,if_exists="replace",index=False)
        assigned.to_sql("assigned_users",db,if_exists="replace",index=False)
        ledger.to_sql("store_nights",db,if_exists="replace",index=False)
        pd.DataFrame([{"metric":k,"value":v} for k,v in audit.items() if not isinstance(v,dict)]).to_sql("audit",db,if_exists="replace",index=False)
        db.execute("CREATE INDEX IF NOT EXISTS ix_order_slice ON orders(since_launch, band, city, week)")
    return path

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--raw",type=Path,default=ROOT/"data"/"raw")
    ap.add_argument("--download",action="store_true")
    args=ap.parse_args()
    if args.download: download(args.raw)
    f,e,l,a=prepare(args.raw)
    create_db(f,e,l,a,ROOT/"data"/"zippto.sqlite")
    print(json.dumps(a,indent=2))
