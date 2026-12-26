"""Build the eight-page report and stand-alone CFO memo from verified outputs."""
from pathlib import Path
import json, html
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.pdfgen import canvas
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak, KeepTogether
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfbase import pdfmetrics

ROOT=Path(__file__).resolve().parents[1]; O=ROOT/"outputs"; REP=ROOT/"report"; REP.mkdir(exist_ok=True)
A=json.loads((ROOT/"data/audit.json").read_text())
answers=json.loads((O/"answers.json").read_text())
B=pd.read_csv(O/"economics_band.csv").set_index("band")
C=pd.read_csv(O/"economics_city_band.csv")
X=pd.read_csv(O/"experiment.csv")
W=pd.read_csv(O/"weekly_experiment.csv")
BAL=pd.read_csv(O/"balance.csv")
R=json.loads((O/"randomization.json").read_text())
BON=json.loads((O/"bonus.json").read_text())
LIFT=json.loads((O/"lift_ci.json").read_text())
ADJ=pd.read_csv(O/"covariate_adjustment.csv")
DAY=pd.read_csv(O/"experiment_day.csv")
ALL=pd.read_csv(O/"experiment_all.csv")
DARK="#15344B"; TEAL="#098A7B"; PURPLE="#7657AE"; RED="#B44B43"; INK="#233747"; MUTED="#597080"; BG="#F0F5F6"; LINE="#D6E2E6"
fontdir=Path("/usr/share/fonts/truetype/dejavu")
for n,f in [("DV","DejaVuSans.ttf"),("DV-B","DejaVuSans-Bold.ttf"),("DV-M","DejaVuSansMono.ttf")]:pdfmetrics.registerFont(TTFont(n,str(fontdir/f)))
pdfmetrics.registerFontFamily("DV",normal="DV",bold="DV-B",italic="DV",boldItalic="DV-B")
S={
"eyebrow":ParagraphStyle("eyebrow",fontName="DV-B",fontSize=9,leading=13,textColor=colors.HexColor(TEAL),spaceAfter=7),
"title":ParagraphStyle("title",fontName="DV-B",fontSize=24,leading=30,textColor=colors.HexColor(DARK),spaceAfter=11),
"subtitle":ParagraphStyle("subtitle",fontName="DV",fontSize=10,leading=15,textColor=colors.HexColor(MUTED),spaceAfter=13),
"h2":ParagraphStyle("h2",fontName="DV-B",fontSize=13,leading=17,textColor=colors.HexColor(DARK),spaceBefore=13,spaceAfter=6),
"body":ParagraphStyle("body",fontName="DV",fontSize=9.6,leading=14.4,textColor=colors.HexColor(INK),spaceAfter=8),
"small":ParagraphStyle("small",fontName="DV",fontSize=8.2,leading=12,textColor=colors.HexColor(MUTED),spaceAfter=6),
"cell":ParagraphStyle("cell",fontName="DV",fontSize=8,leading=11,textColor=colors.HexColor(INK)),
"cellsmall":ParagraphStyle("cellsmall",fontName="DV",fontSize=7.2,leading=9.6,textColor=colors.HexColor(INK)),
"head":ParagraphStyle("head",fontName="DV-B",fontSize=8,leading=11,textColor=colors.white),
"code":ParagraphStyle("code",fontName="DV-M",fontSize=8.0,leading=11,textColor=colors.HexColor(INK),wordWrap="CJK"),
"kpi":ParagraphStyle("kpi",fontName="DV-B",fontSize=19,leading=24,textColor=colors.HexColor(DARK)),
"kpidesc":ParagraphStyle("kpidesc",fontName="DV",fontSize=8,leading=11,textColor=colors.HexColor(MUTED)),
}
def p(s,style="body"):return Paragraph(s,S[style])
def esc(s):return html.escape(str(s))
def table(headers,rows,widths,small=False):
    data=[[p(esc(x),"head") for x in headers]]
    for row in rows:data.append([x if isinstance(x,Paragraph) else p(esc(x),"cellsmall" if small else "cell") for x in row])
    t=Table(data,colWidths=widths,repeatRows=1,hAlign="LEFT")
    t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor(DARK)),("VALIGN",(0,0),(-1,-1),"TOP"),("LEFTPADDING",(0,0),(-1,-1),7),("RIGHTPADDING",(0,0),(-1,-1),7),("TOPPADDING",(0,0),(-1,-1),5),("BOTTOMPADDING",(0,0),(-1,-1),5),("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,colors.HexColor(BG)]),("LINEBELOW",(0,0),(-1,0),0.5,colors.HexColor(LINE))]))
    return t
def section(label,title,subtitle=None):
    return [p(label.upper(),"eyebrow"),p(title,"title")]+([p(subtitle,"subtitle")] if subtitle else [])
def kpibox(items):
    data=[[p(x[0],"kpi") for x in items],[p(x[1],"kpidesc") for x in items]]
    t=Table(data,colWidths=[(A4[0]-80)/len(items)]*len(items))
    t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,-1),colors.HexColor(BG)),("VALIGN",(0,0),(-1,-1),"TOP"),("TOPPADDING",(0,0),(-1,0),12),("BOTTOMPADDING",(0,1),(-1,1),12),("LEFTPADDING",(0,0),(-1,-1),10),("RIGHTPADDING",(0,0),(-1,-1),10)]))
    return t
def page(c,doc):
    w,h=A4
    c.setFillColor(colors.HexColor(TEAL));c.rect(0,h-6,w,6,fill=1,stroke=0)
    c.setStrokeColor(colors.HexColor(LINE));c.line(40,41,w-40,41)
    c.setFont("DV",8);c.setFillColor(colors.HexColor(MUTED));c.drawString(40,26,"ZIP PTO  /  NIGHT OWL  •  Decision analytics".replace("ZIP PTO","ZIPPTO"));c.drawRightString(w-40,26,f"{doc.page}")
def money(x):return f"₹{x:,.2f}"
def pval(x):return "< 0.001" if x<.001 else f"{x:.3f}"
def ci(lo,hi):return f"[{lo:+.3f}, {hi:+.3f}]"
def make_doc(path,story):
    SimpleDocTemplate(str(path),pagesize=A4,leftMargin=40,rightMargin=40,topMargin=38,bottomMargin=52,title="Zippto Night Owl | Decision report",author="Zippto analysis").build(story,onFirstPage=page,onLaterPages=page)

# Charts generated directly from auditable CSV tables.
plt.rcParams.update({"font.family":"DejaVu Sans","font.size":9,"axes.spines.top":False,"axes.spines.right":False,"axes.labelcolor":INK,"xtick.color":INK,"ytick.color":INK})
night=C[C.band=="Night"].sort_values("cm_per_order",ascending=True)
fig,ax=plt.subplots(figsize=(7,2.3));ax.barh(night.city,night.cm_per_order,color=[RED,RED,PURPLE,TEAL]);ax.axvline(0,color=INK,lw=.8)
for i,v in enumerate(night.cm_per_order):ax.text(v-1 if v<-7 else v-2,i,f"{v:.2f}",va="center",ha="right",fontweight="bold",color=INK)
ax.set_xlim(-65,5);ax.set_xlabel("Contribution per night order (INR)");fig.tight_layout();fig.savefig(REP/"city_margin.png",dpi=180);plt.close(fig)
w=W[W.metric=="Orders per assigned user"]
fig,ax=plt.subplots(figsize=(7,2.5));ax.plot(w.week,w.free_delivery,marker="o",lw=2,color=PURPLE,label="Free delivery");ax.plot(w.week,w.control,marker="o",lw=2,color=TEAL,label="Control");ax.set_xticks(w.week);ax.set_ylabel("Night orders / assigned user");ax.set_xlabel("Launch week");ax.legend(loc="upper right",frameon=False);ax.grid(axis="y",alpha=.18);fig.tight_layout();fig.savefig(REP/"weekly_trial.png",dpi=180);plt.close(fig)

def memo():
    st=section("CFO decision memo  |  26 Dec 2026","Keep nights, cut the subsidy.", "Decision: stop blanket free delivery. Do not expand night operations; run a cost-and-price retest in Bengaluru before renewing the other cities.")
    st+=[kpibox([("−₹21.52","Night CM / order"),("+₹97.17","Day CM / order"),("−₹6.32 lakh","Night total CM, 8 weeks")]),Spacer(1,12),p("Three pieces of evidence","h2"),
         p("<b>1. Night is cash-negative after operating costs.</b> 29,343 night orders generated ₹33.37 lakh of net revenue before ₹17.02 lakh rider, ₹2.05 lakh packaging and ₹20.61 lakh store overhead. The fixed overhead consumes ₹70.23 per night order; before overhead, each night order contributes ₹48.71."),
         p("<b>2. Demand exists, but location matters.</b> Night is 16.89% of launch-period volume; 85.72% of night customers placed at least two night orders. Bengaluru is closest to breakeven (−₹1.77/order), whereas Hyderabad (−₹52.14) and Gurugram (−₹50.65) are structurally worse. No city is positive after full overhead."),
         p("<b>3. Free delivery buys frequency at a high price.</b> Random assignment drove +14.85% night orders per assigned user (95% CI +10.09% to +19.83%), but night variable contribution fell ₹12.48 per assigned user (95% CI −₹14.16 to −₹10.80). The frequency effect was near zero in week 16."),
         p("Action and guardrails","h2"),
         p("Restore paid night delivery. Pilot narrower coverage or pooled shifts in Bengaluru; renegotiate rider/store costs and hold out a randomized control. Require positive full-cost night contribution for four consecutive weeks before expansion. At current economics, fleet-wide breakeven needs ~42,300 night orders in eight weeks (44% above actual), or a comparable overhead reduction."),
         p("Risks / open questions","h2"),
         p("Do not confuse repeat rate with causally created habit. No randomized night availability control; daytime spillover is not demonstrated. Eight weeks may be seasonal. The fee waiver coincided with the launch and treatment could affect operational congestion. The cost sheet excludes other corporate overhead; refund-adjusted sensitivity worsens night loss to ₹24.36/order."),
         p("Source: Zippto Night Owl v1.1; 316,981 cleaned deliveries; 28 Sep–22 Nov 2026 post-launch; IST. Monetary figures rounded.","small")]
    return st
story=memo()+[PageBreak()]
story+=section("01 / Data integrity","From raw events to delivered orders","Canonical grain: one real delivered order ID. Refund events link to their parent delivery and never count as separate orders.")
story += [kpibox([("340,249","Raw event rows"),("3,702","Duplicate rows removed"),("316,981","Delivered orders")]),Spacer(1,10)]
quality=[
("Mixed timestamp zones","102,224 UTC raw rows","Parsed Z timestamps +330 minutes; app already IST; 17,710 UTC rows switch day/night band, 10,423 switch calendar date. All retained timestamps IST."),
("City spelling / whitespace","102,359 raw aliases","Trim/lowercase then map Bangalore/BLR, Bombay, Gurgaon, Hyd and case variants. 0 invalid cities; 0 store/rider/customer city mismatches."),
("Duplicate order IDs","3,702 excess rows","1,133 exact and 2,569 formatting replicas. Normalize first, confirm no conflicting facts, retain one event per ID. 336,547 remain."),
("Test events","917 raw; 900 after dedup","Remove flagged test IDs. 335,647 real events remain."),
("Cancelled orders","8,661 after test removal","Exclude from delivered metrics and denominator."),
("Refund events","10,005 after dedup","Strip -R suffix, link negative GMV to parent delivery; 0 orphans; ₹33,74,553.45 refunded overall. Remove separate refund event rows from order grain."),
("Missing values","280,899 blank promo; 18,921 missing minutes raw","Blank promo = no code; missing minutes belong to cancellation/refund events. No missing delivery minutes on clean fact."),
]
story += [table(["Issue","Rows affected","Fix and after-state"],quality,[111,110,294],small=True),p("Reconciliation: 340,249 − 3,702 − 900 − 8,661 − 10,005 = 316,981 delivered orders. All post-clean IDs unique, all test rows excluded. Raw counts overlap and must not be summed.","small"),
          p("Boundaries","h2"),p("Night = hour 00–03 inclusive in IST; 04:00 belongs to day. Launch = 28 Sep 2026 at 00:00 IST. Last delivered order is 22 Nov 23:59:33; 36 refunds after midnight on 23 Nov remain attached to their earlier deliveries. No pre-launch night deliveries. Weeks are Monday–Sunday, W1 begins 3 Aug."),PageBreak()]
story+=section("02 / Unit economics","Why volume is not profit","Primary contribution uses the literal supplied cost sheet. All costs are allocated at the order grain and reconciled to the store-night calendar.")
bridge=[]
for name,c in [("Gross GMV / order","gmv_per_order"),("Discount / order","discount_per_order"),("Delivery fee / order","delivery_fee_per_order"),("Net revenue / order","net_revenue_per_order"),("Rider / order","rider_per_order"),("Packaging / order","packaging_per_order"),("Night store overhead / order","fixed_store_per_order"),("Fully loaded CM / order","cm_per_order"),("Refund-adjusted CM / order","cm_refund_adjusted_per_order")]:
    bridge.append((name,money(B.loc["Night",c]),money(B.loc["Day",c])))
story += [table(["Bridge (INR per order)","Night","Day"],bridge,[265,125,125]),p("<b>Formula:</b> net revenue = 0.22 × (GMV − discount) + delivery fee. CM = net revenue − hour-specific rider cost − ₹7 packaging − allocated night store cost. Net GMV = GMV − refund. Literal cost sheet does not deduct refunds in net-revenue formula; sensitivity applies 22% to net GMV minus discount instead.","small"),
          p("Night economics by city","h2"),Image(str(REP/"city_margin.png"),width=515,height=169),
          table(["City","Night orders","Night CM/order","Day CM/order"],[(city,f"{int(n.orders):,}",money(n.cm_per_order),money(C[(C.city==city)&(C.band=="Day")].iloc[0].cm_per_order)) for city,n in C[C.band=="Night"].set_index("city").iterrows()],[140,120,125,130]),
          p("Store calendar: 16 night-enabled stores × 56 dates × ₹2,300 = ₹20,60,800. 896 store-nights, zero empty in this extract; the complete calendar would include empty nights. Direct store-night allocation uses actual observed orders; empty cost, if present, is pooled across the same city-date's night orders. Day has no night-store allocation.","small"),PageBreak()]
story+=section("03 / Randomized experiment","More orders, less value","Intent-to-treat (ITT): every assigned user enters the denominator, including users with no delivered night order. Free delivery 21,098; control 20,902.")
rows=[]
for _,r in X.iterrows():
    rows.append((r.metric,f"{r.free_delivery:.3f}",f"{r.control:.3f}",f"{r.difference:+.3f}",ci(r.ci_low,r.ci_high),pval(r.p_value)))
story += [table(["Metric","Free","Control","Δ","95% CI (Δ)","p"],rows,[149,62,62,63,122,57],small=True),
          p("Frequency lift = (0.746706 / 0.650129 − 1) × 100 = 14.85%; user-level log-ratio delta 95% CI [10.09%, 19.83%]. Conversion difference 0.353 pp is not significant. AOV is gross GMV/order, a ratio of sums; conditional AOV comparison is not a pure causal effect on a fixed set of buyers.","small"),
          p("Randomization & implementation checks","h2"),
          table(["Check","Free vs control / result","Interpretation"],[
              ("Sample ratio (50/50)","21,098 vs 20,902; p=0.339","No evidence of allocation mismatch"),
              ("City balance","Chi-square p=0.492","No detectable city imbalance"),
              ("Pre-launch orders/user","3.408 vs 3.414; SMD −0.002","Comparable frequency"),
              ("Pre-launch GMV/user","₹1,961.78 vs ₹1,972.91; SMD −0.006","Comparable spend"),
              ("Pre-launch conversion; tenure","86.82% vs 85.77%; SMD +0.031; tenure SMD −0.026","Small but statistically detectable imbalances"),
              ("Fee compliance","100% free-night fees ₹0; control ₹25","No observed exposure violations on delivered night orders"),
          ],[128,183,204],small=True),
          p("Method: Welch intervals/tests on user means and conversion (binary); user-level influence-function delta intervals/tests for ratio measures. p-values nominal, not multiplicity-adjusted; frequency and contribution are decision endpoints. Covariate adjustment (pre-launch orders, GMV, conversion, signup tenure, city; HC1 robust SE) confirms frequency +0.09689 and variable CM −₹12.49/user. Fixed overhead allocation is descriptive; the primary causal profitability measure is variable CM/user. Full-population deployment assumes no capacity spillovers.","small"),PageBreak()]
story+=section("04 / Habit & novelty","The early uplift fades.","Weekly trial frequency is shown per assigned user; same denominator every week.")
story += [Image(str(REP/"weekly_trial.png"),width=515,height=184),
          p("Novelty test: compare late (W13–16) minus early (W9–12) night orders/user/week across assignment groups. Difference-in-differences = −0.01192 (95% CI −0.01593 to −0.00792; p &lt; 0.001). W9 effect +0.02903, W16 −0.00002. This supports decay, not proof of a particular psychological mechanism."),
          p("Bonus | Daytime habit","h2"),
          table(["Cohort","Users","Pre day orders/user","Post day orders/user","Change"],[("Night users",8968,"3.454","3.439","−0.015"),("No night orders",33032,"3.399","3.437","+0.038")],[128,68,110,113,96]),
          p("Cohort comparison is observational (selection after launch): night customers did not meaningfully increase daytime ordering. Randomized daytime frequency effect +0.0326 orders/user (95% CI −0.0260 to +0.0912; p=0.275). Whole-day variable contribution effect −₹7.47/user (95% CI −₹13.77 to −₹1.16); no clear compensating daytime lift.","small"),
          p("Bonus | Four-week night forecast","h2"),
          p("Last-four-week mean predicts about 3,570 night orders/week for weeks 17–20 (14,280 total). On W15–16 holdout, naive mean MAE=79 vs linear trend MAE=127; choose the simpler model. Eight weeks and a two-week holdout offer weak evidence; this is a baseline projection, not a calibrated forecast interval."),
          p("AI judgment & validation","h2"),
          p("AI helped write ETL, SQL, inference and report code. The initial exact-duplicate shortcut returned only 1,133 rows; it would miss 2,569 differently formatted duplicate IDs. The correction normalized timestamps/cities and checked all business fields for conflicts before removal. Additional checks: SQLite totals vs pandas, fixed ledger reconciliation, parent refund joins, and dashboard filter assertions. The analyst should independently rerun these checks and review the cost-sheet sensitivity before submission."),PageBreak()]
# Answer table with exact executable SQL and unrounded output where meaningful.
q_answers={
1:"316,981 delivered orders",
2:"1. Bengaluru: ₹32,123,771.74<br/>2. Mumbai: ₹29,164,027.49<br/>3. Gurugram: ₹17,017,372.66<br/>4. Hyderabad: ₹16,815,852.52",
3:"16.8904% (29,343 / 173,726)",
4:"Night ₹475.08<br/>Day ₹575.30",
5:"Night 80.3122%<br/>Day 66.5840%",
6:"Night −₹21.52<br/>Day +₹97.17",
7:"Hyderabad −₹52.14/order",
8:"85.7159% (7,687 / 8,968)",
9:"Night 2.7188%<br/>Day 1.8104%",
10:"3,702 duplicate rows",
11:"102,224 raw UTC rows",
12:"Free: 15,754 / 21,098 = 0.746706<br/>Control: 13,589 / 20,902 = 0.650129<br/>Lift: 14.8550%",
}
for i,start in enumerate([1,5,9]):
    story+=section(f"05 / Answer table  •  {i+1} of 3","12 business questions", "Queries are executable SQLite against the canonical orders fact, assignment population and raw audit. All answers use delivered orders, except raw audit Q10–11.")
    rows=[]
    for j in range(start,start+4):
        item=answers[j-1]
        q=item["question"].split("|",1)[1].strip()
        # Keep SQL line breaks and escape comparisons.
        query=esc(item["query"].strip()).replace("\n","<br/>")
        rows.append((p(f"<b>Q{j:02d}</b><br/>{esc(q)}","cell"),p(q_answers[j],"cell"),p(query,"code")))
    story += [table(["Question","Answer","SQL query"],rows,[119,129,267],small=True),
              p("Detailed numeric tables: outputs/economics_city_hour.csv, outputs/economics_city_band.csv, outputs/experiment.csv, outputs/weekly_experiment.csv. Source queries: sql/answers.sql. Reproduce with src/prepare.py, src/analyze.py and src/robustness.py.","small")]
    if i<2:story.append(PageBreak())
make_doc(REP/"zippto_report.pdf",story)
make_doc(REP/"cfo_memo.pdf",memo())
