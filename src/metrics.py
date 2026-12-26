"""Shared dashboard metric definitions; all ratios use the filtered fact."""
import pandas as pd

def summarize(f):
    n=len(f); active=f.customer_id.nunique()
    counts=f.groupby("customer_id").size()
    return {"Orders":n,"GMV":f.gmv.sum(),"Net GMV":f.net_gmv.sum(),"AOV":f.gmv.mean() if n else float("nan"),
            "CM/order":f.cm.mean() if n else float("nan"),"Repeat rate":(counts>=2).mean()*100 if active else float("nan"),
            "On-time":f.on_time.mean()*100 if n else float("nan"),
            "Refund rate":f.refund.sum()/f.gmv.sum()*100 if f.gmv.sum() else float("nan"),
            "Total CM":f.cm.sum(),"Customers":active}

def grouped(f,keys):
    z=f.groupby(keys,observed=True).agg(Orders=("order_id","size"),GMV=("gmv","sum"),Net_GMV=("net_gmv","sum"),AOV=("gmv","mean"),CM_per_order=("cm","mean"),Total_CM=("cm","sum"),On_time_pct=("on_time","mean"),Refund=("refund","sum"),Store_cost=("store_cost","sum")).reset_index()
    c=f.groupby(keys+["customer_id"],observed=True).size().rename("n").reset_index()
    repeat=c.assign(repeated=c.n.ge(2)).groupby(keys,observed=True).repeated.mean().mul(100).rename("Repeat_pct").reset_index()
    z["On_time_pct"]*=100
    return z.merge(repeat,on=keys,how="left")
