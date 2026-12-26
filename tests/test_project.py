import sys, unittest, json
from pathlib import Path
import pandas as pd
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from src.metrics import summarize,grouped
class TestProject(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f=pd.read_parquet(ROOT/"data/orders_clean.parquet")
        cls.a=pd.read_parquet(ROOT/"data/assigned_users.parquet")
        cls.l=pd.read_csv(ROOT/"data/store_nights.csv")
        cls.audit=json.loads((ROOT/"data/audit.json").read_text())
    def test_cleaning(self):
        self.assertEqual(len(self.f),316981)
        self.assertTrue(self.f.order_id.is_unique)
        self.assertEqual(self.audit["raw_rows"]-self.audit["duplicate_rows_removed"]-self.audit["test_removed"]-self.audit["cancelled_excluded"]-self.audit["refund_events"],len(self.f))
        self.assertEqual(self.audit["raw_utc"],102224)
        self.assertEqual(self.audit["refund_orphans"],0)
        self.assertEqual(self.f.refund.gt(0).sum(),10005)
        self.assertTrue((self.f.refund<=self.f.gmv).all())
    def test_boundaries(self):
        self.assertTrue((self.f.band.eq("Night")==self.f.hour.lt(4)).all())
        self.assertTrue((self.f.since_launch==self.f.ist.ge("2026-09-28")).all())
        self.assertTrue((self.f.on_time==self.f.delivered_minutes.le(self.f.promised_minutes)).all())
    def test_costs(self):
        self.assertEqual(len(self.l),16*56)
        self.assertAlmostEqual(self.l.fixed_cost.sum(),2060800)
        self.assertAlmostEqual(self.f.store_cost.sum(),self.l.fixed_cost.sum(),places=5)
        np.testing.assert_allclose(self.f.net_revenue,.22*(self.f.gmv-self.f.discount)+self.f.delivery_fee)
        np.testing.assert_allclose(self.f.cm,self.f.net_revenue-self.f.rider_cost-self.f.packaging-self.f.store_cost)
    def test_metrics(self):
        n=self.f[self.f.since_launch & self.f.band.eq("Night")]
        m=summarize(n)
        self.assertEqual(m["Orders"],29343)
        self.assertAlmostEqual(m["CM/order"],-21.521775,places=5)
        self.assertAlmostEqual(m["Repeat rate"],85.7159,places=4)
        self.assertAlmostEqual(grouped(n,["city"]).Total_CM.sum(),m["Total CM"],places=5)
    def test_trial(self):
        self.assertEqual(len(self.a),42000)
        p=self.f[self.f.since_launch & self.f.band.eq("Night")]
        rates=p.groupby("experiment_group").size()/self.a.groupby("experiment_group").size()
        self.assertAlmostEqual(100*(rates.free_delivery/rates.control-1),14.8550,places=3)
        self.assertEqual(p.query("experiment_group=='control'").delivery_fee.unique().tolist(),[25.0])
        self.assertEqual(p.query("experiment_group=='free_delivery'").delivery_fee.unique().tolist(),[0.0])
if __name__=="__main__":unittest.main()
