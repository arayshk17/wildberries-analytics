import math
import sqlite3
import tempfile
import unittest
from pathlib import Path
from datetime import timedelta
from analytics import get_catalog,get_dates,metrics,summarize,by_sku,recommend,quality_checks
from seed_data import generate

class AnalyticsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.db=Path(cls.tmp.name)/"db.sqlite"
        cls.count=generate(cls.db)
        cls.conn=sqlite3.connect(cls.db)
        cls.skus=get_catalog(cls.conn).sku.tolist()
        cls.start,cls.end=get_dates(cls.conn)
    @classmethod
    def tearDownClass(cls):
        cls.conn.close()
        cls.tmp.cleanup()
    def test_row_count_and_quality(self):
        self.assertEqual(self.count,(36,3276))
        self.assertEqual(quality_checks(self.conn)["Ошибок"].sum(),0)
    def test_profit_and_margin(self):
        f=metrics(self.conn,self.start,self.end,self.skus)
        k=summarize(f)
        self.assertAlmostEqual(k["profit"],(f.revenue-f.cogs-f.commission-f.logistics).sum())
        self.assertAlmostEqual(k["margin"],k["profit"]/k["revenue"])
        self.assertAlmostEqual(by_sku(f).revenue.sum(),k["revenue"])
    def test_stock_turnover(self):
        f=metrics(self.conn,self.start,self.end,self.skus)
        k=summarize(f)
        self.assertAlmostEqual(k["turnover"],f.net_units.sum()/(f.avg_stock_units.sum()/91))
    def test_filter_and_latest_stock(self):
        sku=self.skus[0]
        f=metrics(self.conn,self.end-timedelta(days=2),self.end,[sku])
        self.assertEqual(len(f),3)
        plan=recommend(self.conn,self.end,[sku]).iloc[0]
        self.assertEqual(plan.stock,f.iloc[-1].closing_stock)
        self.assertEqual(plan.order_qty,max(0,math.ceil(plan.daily_demand*(plan.lead_days+14)-plan.stock)))
    def test_safety_monotonic(self):
        low=recommend(self.conn,self.end,self.skus,safety_days=0).set_index("sku").sort_index()
        high=recommend(self.conn,self.end,self.skus,safety_days=20).set_index("sku").sort_index()
        self.assertTrue((high.order_qty>=low.order_qty).all())
    def test_short_history(self):
        p=recommend(self.conn,self.start,self.skus,lookback=28)
        self.assertTrue((p.history_days==1).all())
    def test_quality_detects_gap(self):
        self.conn.execute("SAVEPOINT t")
        try:
            self.conn.execute("DELETE FROM daily_facts WHERE day=? AND sku=?",(str(self.start+timedelta(days=1)),self.skus[0]))
            q=quality_checks(self.conn).set_index("Проверка")
            self.assertEqual(q.loc["Пропуски SKU-дней","Ошибок"],1)
        finally:
            self.conn.execute("ROLLBACK TO t")
            self.conn.execute("RELEASE t")
    def test_invalid_selection(self):
        with self.assertRaises(ValueError):
            metrics(self.conn,self.start,self.end,[])

if __name__=="__main__":
    unittest.main()
