from pathlib import Path
import pandas as pd
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
from src.metrics import summarize,grouped

ROOT=Path(__file__).parent
st.set_page_config(page_title="Zippto | Night Owl",page_icon="🌙",layout="wide")
st.markdown("""<style>
.block-container{max-width:1450px;padding-top:2rem}
[data-testid=stMetric]{border:1px solid #d8e2e8;border-radius:12px;padding:14px;background:#f8fbfc}
[data-testid=stMetricValue]{font-size:1.65rem;color:#12314a}
small{color:#64748b}
</style>""",unsafe_allow_html=True)
@st.cache_data
def load():
    return pd.read_parquet(ROOT/"data/orders_clean.parquet"),pd.read_parquet(ROOT/"data/assigned_users.parquet")
f,e=load()
st.title("Zippto Night Owl")
st.caption("Decision dashboard · INR · IST · 3 Aug–22 Nov 2026 · Cleaned delivered orders")
with st.sidebar:
    st.header("Filters")
    cities=st.multiselect("City",sorted(f.city.unique()),default=sorted(f.city.unique()))
    bands=st.multiselect("Hour band",["Night","Day"],default=["Night","Day"])
    weeks=st.multiselect("Week (W9 = launch)",list(range(1,17)),default=list(range(9,17)))
    groups=st.multiselect("Experiment assignment",["free_delivery","control"],default=["free_delivery","control"])
    metric=st.selectbox("Chart measure",["Orders","GMV","Net_GMV","AOV","CM_per_order","On_time_pct","Repeat_pct"])
    st.caption("Repeat rate is the share of customers in the selected slice with at least 2 delivered orders; selecting Night since launch reproduces Q8.")
x=f[f.city.isin(cities)&f.band.isin(bands)&f.week.isin(weeks)&f.experiment_group.isin(groups)]
if x.empty:
    st.warning("No orders match this filter selection. Change a filter to continue.")
    st.stop()
m=summarize(x)
money=lambda y:f"₹{y:,.2f}"
cols=st.columns(6)
for col,(label,val) in zip(cols,[("Orders",f"{m['Orders']:,}"),("GMV",f"₹{m['GMV']/1e6:,.2f}M"),("AOV",money(m['AOV'])),("CM / order",money(m['CM/order'])),("Repeat rate",f"{m['Repeat rate']:.1f}%"),("On-time",f"{m['On-time']:.1f}%")]):
    col.metric(label,val)
st.caption(f"Net GMV {money(m['Net GMV'])} · Total contribution {money(m['Total CM'])} · Refund value rate {m['Refund rate']:.2f}%")
t1,t2,t3,t4=st.tabs(["Overview","Unit economics","Experiment","Order drill-down"])
with t1:
    a,b=st.columns(2)
    with a:
        weekly=grouped(x,["week","band"])
        fig=px.line(weekly,x="week",y=metric,color="band",markers=True,color_discrete_map={"Night":"#7357B8","Day":"#0B8F82"},title="By week")
        fig.update_layout(xaxis_title="Week",legend_title="",height=380)
        st.plotly_chart(fig,use_container_width=True)
    with b:
        city=grouped(x,["city","band"])
        fig=px.bar(city,x="city",y=metric,color="band",barmode="group",color_discrete_map={"Night":"#7357B8","Day":"#0B8F82"},title="By city")
        fig.update_layout(xaxis_title="",legend_title="",height=380)
        st.plotly_chart(fig,use_container_width=True)
    st.subheader("Hourly demand and margin")
    hourly=grouped(x,["hour","band"])
    fig=px.bar(hourly,x="hour",y=metric,color="band",color_discrete_map={"Night":"#7357B8","Day":"#0B8F82"})
    fig.update_layout(xaxis_title="Hour (IST)",legend_title="",height=360,xaxis=dict(dtick=1))
    st.plotly_chart(fig,use_container_width=True)
with t2:
    st.subheader("Contribution bridge per order")
    n=len(x)
    values=[x.gmv.sum()/n,(-x.discount.sum()/n), -(0.78*(x.gmv-x.discount).sum()/n),x.delivery_fee.sum()/n,-x.rider_cost.sum()/n,-x.packaging.sum()/n,-x.store_cost.sum()/n,m["CM/order"]]
    fig=go.Figure(go.Waterfall(x=["GMV","Discount","Goods cost","Fee","Rider","Packaging","Store","CM"],y=values,measure=["absolute","relative","relative","relative","relative","relative","relative","total"],text=[f"{v:,.1f}" for v in values],textposition="outside",increasing={"marker":{"color":"#0B8F82"}},decreasing={"marker":{"color":"#D06350"}},totals={"marker":{"color":"#193B59"}}))
    fig.update_layout(height=430,yaxis_title="INR per order",showlegend=False)
    st.plotly_chart(fig,use_container_width=True)
    st.caption("Cost sheet: 22% × (GMV − discount) + delivery fee − rider − packaging − night store overhead. Refund-adjusted sensitivity is available in the report.")
    table=grouped(x,["city","band"])
    st.dataframe(table,hide_index=True,use_container_width=True)
    st.caption("Store overhead is allocated to the orders in its store-night. Zero-order cost is preserved in the calendar ledger and pooled within city-date if necessary; no empty store-night occurs in this dataset.")
with t3:
    st.subheader("Randomized trial · night intent-to-treat")
    st.caption("Experiment inference uses all assigned users, not only converters. Selected cities, launch weeks and treatment groups apply; the band filter does not change this dedicated night trial.")
    ex=f[f.city.isin(cities)&f.band.eq("Night")&f.week.isin([w for w in weeks if w>=9])&f.experiment_group.isin(groups)]
    ue=e[e.city.isin(cities)&e.experiment_group.isin(groups)]
    user=ue.merge(ex.groupby("customer_id").agg(orders=("order_id","size"),gmv=("gmv","sum"),cm=("cm","sum"),variable_cm=("variable_cm","sum")),on="customer_id",how="left").fillna({"orders":0,"gmv":0,"cm":0,"variable_cm":0})
    if not user.empty and any(w>=9 for w in weeks):
        user["converted"]=user.orders.gt(0)
        stats=user.groupby("experiment_group").agg(assigned_users=("customer_id","size"),conversion_pct=("converted","mean"),orders_per_user=("orders","mean"),gmv=("gmv","sum"),orders=("orders","sum"),variable_cm_per_user=("variable_cm","mean"),allocated_cm_per_user=("cm","mean")).reset_index()
        stats.conversion_pct*=100
        stats["aov"]=stats.gmv/stats.orders.replace(0,float("nan"))
        st.dataframe(stats,hide_index=True,use_container_width=True)
        if set(stats.experiment_group)=={"free_delivery","control"} and stats.set_index("experiment_group").loc["control","orders_per_user"]>0:
            rates=stats.set_index("experiment_group").orders_per_user
            st.metric("Frequency lift",f"{100*(rates['free_delivery']/rates['control']-1):.2f}%")
        st.subheader("Weekly trial frequency")
        counts=ex.groupby(["week","experiment_group"]).size().rename("orders").reset_index()
        grid=pd.MultiIndex.from_product([sorted(w for w in weeks if w>=9),sorted(ue.experiment_group.unique())],names=["week","experiment_group"]).to_frame(index=False)
        counts=grid.merge(counts,how="left").fillna({"orders":0}).merge(ue.groupby("experiment_group").size().rename("users"),on="experiment_group")
        counts["orders_per_user"]=counts.orders/counts.users
        st.plotly_chart(px.line(counts,x="week",y="orders_per_user",color="experiment_group",markers=True),use_container_width=True)
    else: st.info("Select at least one launch week and an assigned cohort.")
    st.subheader("Full experiment inference")
    st.caption("Unfiltered, W9–W16. User-level Welch intervals for means; user-level delta method for ratio metrics.")
    st.dataframe(pd.read_csv(ROOT/"outputs/experiment.csv"),hide_index=True,use_container_width=True)
with t4:
    st.subheader("Drill down: city → store → hour")
    city=st.selectbox("Drill-down city",sorted(x.city.unique()))
    city_x=x[x.city==city]
    store=st.selectbox("Store",["All stores"]+sorted(city_x.store_id.unique()))
    d=city_x if store=="All stores" else city_x[city_x.store_id==store]
    hour=st.selectbox("Hour",["All hours"]+sorted(d.hour.unique().tolist()))
    if hour!="All hours":d=d[d.hour==hour]
    st.dataframe(grouped(d,["store_id","hour","band"]),hide_index=True,use_container_width=True)
    safe_cols=["order_id","store_id","ist","band","week","experiment_group","gmv","refund","discount","delivery_fee","on_time","cm"]
    st.caption(f"{len(d):,} matching orders; sample preview (first 200).")
    st.dataframe(d[safe_cols].head(200),hide_index=True,use_container_width=True)
    st.download_button("Download drill-down CSV",d[safe_cols].to_csv(index=False),"zippto_drilldown.csv","text/csv")
st.divider()
st.caption("Source: Zippto Night Owl v1.1. Fixed costs: 16 stores × 56 nights × ₹2,300. See report and SQL for methodology.")
