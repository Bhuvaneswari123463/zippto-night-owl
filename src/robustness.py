"""Covariate adjustment for small random pre-period imbalances and lift CI."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
from scipy import stats
from analyze import F,E,N,P,per_user,OUT

base=per_user(F[~F.since_launch]).set_index("customer_id")
night=per_user(N).set_index("customer_id")
post=per_user(P).set_index("customer_id")
z=base[["city","experiment_group","signup_date","orders","gmv","conversion"]].copy()
z["treatment"]=z.experiment_group.eq("free_delivery").astype(float)
z["tenure"]=(pd.Timestamp("2026-09-28")-pd.to_datetime(z.signup_date)).dt.days
X=pd.concat([pd.Series(1.0,index=z.index,name="intercept"),z[["treatment"]],z[["orders","gmv","conversion","tenure"]].apply(lambda c:(c-c.mean())/c.std()),pd.get_dummies(z.city,drop_first=True,dtype=float)],axis=1).to_numpy(float)
def hc1(y):
    y=y.reindex(z.index).to_numpy(float)
    inv=np.linalg.inv(X.T@X); b=inv@X.T@y
    u=y-X@b
    v=inv@((X*u[:,None]).T@(X*u[:,None]))@inv*len(y)/(len(y)-X.shape[1])
    se=np.sqrt(v[1,1]); d=b[1]; return [d,d-1.96*se,d+1.96*se,2*stats.norm.sf(abs(d/se))]
rows=[]
for name,y in [("Night orders per user",night.orders),("Night conversion (pp)",night.conversion*100),("Night variable CM/user (INR)",night.variable_cm),("All-day variable CM/user (INR)",post.variable_cm)]:
    rows.append([name,*hc1(y)])
pd.DataFrame(rows,columns=["metric","adjusted_difference","ci_low","ci_high","p_value"]).to_csv(OUT/"covariate_adjustment.csv",index=False)
a=night[night.experiment_group=="free_delivery"].orders;b=night[night.experiment_group=="control"].orders
log=np.log(a.mean()/b.mean()); se=np.sqrt(a.var(ddof=1)/(len(a)*a.mean()**2)+b.var(ddof=1)/(len(b)*b.mean()**2))
lift=[100*np.expm1(log),100*np.expm1(log-1.96*se),100*np.expm1(log+1.96*se)]
fee=N.groupby("experiment_group").delivery_fee.agg(["min","max","mean","size"]).reset_index()
fee.to_csv(OUT/"fee_compliance.csv",index=False)
(OUT/"lift_ci.json").write_text(json.dumps(dict(zip(["lift_pct","ci_low_pct","ci_high_pct"],lift)),indent=2))
print(pd.read_csv(OUT/"covariate_adjustment.csv"));print(lift)
