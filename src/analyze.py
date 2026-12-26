"""Answer queries, unit economics, user-level randomized inference and bonus."""
import json, sqlite3, re
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats
from prepare import ROOT,create_db

D=ROOT/"data"; OUT=ROOT/"outputs"
OUT.mkdir(exist_ok=True)
F=pd.read_parquet(D/"orders_clean.parquet")
E=pd.read_parquet(D/"assigned_users.parquet")
L=pd.read_csv(D/"store_nights.csv")
A=json.loads((D/"audit.json").read_text())
P=F[F.since_launch].copy()
N=P[P.band.eq("Night")].copy()

def economics(x,keys):
    s=x.groupby(keys,observed=True).agg(orders=("order_id","size"),gmv=("gmv","sum"),refund=("refund","sum"),net_gmv=("net_gmv","sum"),discount=("discount","sum"),delivery_fee=("delivery_fee","sum"),net_revenue=("net_revenue","sum"),rider=("rider_cost","sum"),packaging=("packaging","sum"),fixed_store=("store_cost","sum"),empty_store=("empty_store_cost","sum"),cm=("cm","sum"),cm_refund_adjusted=("cm_refund_adjusted","sum"),on_time=("on_time","mean"))
    for c in ["gmv","refund","discount","delivery_fee","net_revenue","rider","packaging","fixed_store","empty_store","cm","cm_refund_adjusted"]:
        s[c+"_per_order"]=s[c]/s.orders
    return s.reset_index()

def per_user(f):
    cols={"order_id":"size","gmv":"sum","cm":"sum","variable_cm":"sum","refund":"sum","delivery_fee":"sum"}
    z=f.groupby("customer_id").agg(cols).rename(columns={"order_id":"orders"})
    z=E.merge(z,on="customer_id",how="left",validate="one_to_one")
    z[list(cols.keys())[1:]+["orders"]]=z[list(cols.keys())[1:]+["orders"]].fillna(0)
    z["conversion"]=(z.orders>0).astype(float)
    return z

def diff_stats(a,b):
    """Welch difference in means; user is independent randomization unit."""
    a=np.asarray(a,float); b=np.asarray(b,float)
    ma=a.mean();mb=b.mean(); diff=ma-mb
    va=a.var(ddof=1)/len(a);vb=b.var(ddof=1)/len(b)
    se=np.sqrt(va+vb)
    if se==0: return ma,mb,diff,diff,diff,1.0
    df=(va+vb)**2/(va**2/(len(a)-1)+vb**2/(len(b)-1))
    crit=stats.t.ppf(.975,df)
    return ma,mb,diff,diff-crit*se,diff+crit*se,2*stats.t.sf(abs(diff/se),df)

def ratio_stats(a,b,num,den="orders"):
    """Ratio-of-sums difference via per-user influence function, delta method."""
    def moments(g):
        x=g[num].to_numpy(); y=g[den].to_numpy()
        r=x.sum()/y.sum()
        v=np.var((x-r*y)/y.mean(),ddof=1)/len(x)
        return r,v
    ra,va=moments(a); rb,vb=moments(b); diff=ra-rb
    se=np.sqrt(va+vb)
    return ra,rb,diff,diff-1.96*se,diff+1.96*se,2*stats.norm.sf(abs(diff/se)) if se else 1.

def treatment(f):
    z=per_user(f); a=z[z.experiment_group=="free_delivery"];b=z[z.experiment_group=="control"]
    results=[]
    for metric,c,scale in [("Conversion (%)","conversion",100),("Orders per assigned user","orders",1),("GMV per assigned user (INR)","gmv",1),("Variable CM per assigned user (INR)","variable_cm",1),("Allocated CM per assigned user (INR)","cm",1)]:
        res=diff_stats(a[c]*scale,b[c]*scale)
        results.append([metric,*res])
    for metric,c in [("AOV (INR)","gmv"),("Variable CM/order (INR)","variable_cm"),("Allocated CM/order (INR)","cm")]:
        results.append([metric,*ratio_stats(a,b,c)])
    return pd.DataFrame(results,columns=["metric","free_delivery","control","difference","ci_low","ci_high","p_value"])

def balance():
    pre=F[~F.since_launch]
    base=per_user(pre)
    signup=pd.to_datetime(base.signup_date)
    base["tenure_days"]=(pd.Timestamp("2026-09-28")-signup).dt.days
    a=base[base.experiment_group=="free_delivery"]; b=base[base.experiment_group=="control"]
    rows=[]
    for c in ["orders","gmv","tenure_days","conversion"]:
        x,y=a[c],b[c]
        pooled=np.sqrt((x.var()+y.var())/2)
        rows.append([c,*diff_stats(x,y), (x.mean()-y.mean())/pooled])
    city=pd.crosstab(base.city,base.experiment_group)
    srm=stats.chisquare([len(a),len(b)],[len(base)/2]*2)
    city_test=stats.chi2_contingency(city)
    return pd.DataFrame(rows,columns=["metric","free_delivery","control","difference","ci_low","ci_high","p_value","smd"]),city,{"srm_chi2":float(srm.statistic),"srm_p":float(srm.pvalue),"city_chi2":float(city_test.statistic),"city_p":float(city_test.pvalue)}

def main():
    create_db(F,E,L,A,D/"zippto.sqlite")
    sql=(ROOT/"sql"/"answers.sql").read_text()
    answers=[]
    with sqlite3.connect(D/"zippto.sqlite") as db:
        for part in re.split(r"(?=-- Q\d\d)",sql):
            if not part.strip():continue
            title,query=part.strip().split("\n",1)
            frame=pd.read_sql_query(query,db)
            answers.append({"question":title[3:],"query":query,"answer":json.loads(frame.to_json(orient="records"))})
    (OUT/"answers.json").write_text(json.dumps(answers,indent=2))
    lines=["# Answer table\n","All queries run against the canonical SQLite fact and raw audit metrics. INR; percentage values are 0–100.\n","| Question | Answer | Query |","|---|---|---|"]
    for row in answers:
        ans="<br>".join("; ".join(f"{k}: {v:,}" if isinstance(v,(float,int)) else f"{k}: {v}" for k,v in a.items() if v is not None) for a in row["answer"])
        lines.append(f"| {row['question'].replace(chr(124), '—')} | {ans} | `{row['query'].replace(chr(10),' ')}` |")
    (OUT/"answer_table.md").write_text("\n".join(lines)+"\n")
    for keys,name in [(["band"],"economics_band"),(["city","band"],"economics_city_band"),(["city","hour"],"economics_city_hour"),(["week","band"],"economics_week"),(["experiment_group","band"],"economics_group")]:
        economics(P,keys).to_csv(OUT/(name+".csv"),index=False)
    treatment(N).to_csv(OUT/"experiment.csv",index=False)
    treatment(P[P.band=="Day"]).to_csv(OUT/"experiment_day.csv",index=False)
    treatment(P).to_csv(OUT/"experiment_all.csv",index=False)
    balance_table,city,srm=balance()
    balance_table.to_csv(OUT/"balance.csv",index=False);city.to_csv(OUT/"balance_city.csv")
    (OUT/"randomization.json").write_text(json.dumps(srm,indent=2))
    weekly=[]
    for w in range(9,17):
        t=treatment(N[N.week==w]);t["week"]=w;weekly.append(t)
    weekly=pd.concat(weekly,ignore_index=True);weekly.to_csv(OUT/"weekly_experiment.csv",index=False)
    # Novelty: change in per-assigned-user weekly night frequency between equal 4-week blocks.
    early=per_user(N[N.week<=12]).set_index("customer_id")
    late=per_user(N[N.week>=13]).set_index("customer_id")
    change=(late.orders-early.orders)/4
    change=pd.DataFrame({"group":early.experiment_group,"change":change})
    res=diff_stats(change[change.group=="free_delivery"].change,change[change.group=="control"].change)
    # Day usage comparison: noncausal selection; include users with no day orders. Pre-post change.
    pre=per_user(F[~F.since_launch]).set_index("customer_id")
    day=per_user(P[P.band=="Day"]).set_index("customer_id")
    night=per_user(N).set_index("customer_id")
    cohort=pd.DataFrame({"night_user":night.orders.gt(0),"pre_day_orders":pre.orders,"post_day_orders":day.orders})
    cohort["change"]=cohort.post_day_orders-cohort.pre_day_orders
    cohort_summary=cohort.groupby("night_user").agg(users=("change","size"),pre_day_orders=("pre_day_orders","mean"),post_day_orders=("post_day_orders","mean"),change=("change","mean"))
    cohort_summary.to_csv(OUT/"day_habit.csv")
    # Forecast: naive last-four-week average versus drift; validate on last 2 observed weeks.
    ts=N.groupby("week").size().reindex(range(9,17),fill_value=0)
    train=ts.iloc[:-2];hold=ts.iloc[-2:]
    baseline=float(train.iloc[-4:].mean())
    lin=stats.linregress(train.index,train.to_numpy())
    drift=lin.intercept+lin.slope*hold.index.to_numpy()
    mae_naive=float(np.mean(abs(hold-baseline)));mae_drift=float(np.mean(abs(hold-drift)))
    fit=stats.linregress(ts.index,ts.to_numpy())
    forecast=[]
    for w in range(17,21):
        forecast.append({"week":w,"point_forecast":round(max(0,float(ts.iloc[-4:].mean()) if mae_naive<=mae_drift else fit.intercept+fit.slope*w))})
    pd.DataFrame(forecast).to_csv(OUT/"forecast.csv",index=False)
    extra={"novelty_change":dict(zip(["free_delivery","control","difference","ci_low","ci_high","p_value"],res)),"forecast_method":"last-four-week mean" if mae_naive<=mae_drift else "linear trend","holdout_mae_mean":mae_naive,"holdout_mae_trend":mae_drift,"night_orders_week":ts.to_dict(),"forecast_caution":"8 launch weeks only; two-week holdout is small; forecast is scenarios rather than a reliable prediction interval."}
    (OUT/"bonus.json").write_text(json.dumps(extra,indent=2))
    for a in answers: print(a["question"],a["answer"])
    print("\nEXPERIMENT\n",treatment(N).to_string(index=False));print("\nBALANCE\n",balance_table.to_string(index=False),srm)
    print("\nECONOMICS\n",economics(P,["city","band"])[["city","band","orders","net_revenue_per_order","rider_per_order","packaging_per_order","fixed_store_per_order","cm_per_order","cm_refund_adjusted_per_order"]].to_string(index=False))
    print("\nBONUS\n",cohort_summary,extra,forecast)
if __name__=="__main__": main()
