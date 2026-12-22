"""Unit tests for model.py. Run: python test_model.py"""
from pathlib import Path
import sys,unittest
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
import numpy as np
from model import load_assumptions,value,irr,break_even,simulate,diagnostics,validate_excel

class ModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path=ROOT/'Financial_Model.xlsx';cls.a=load_assumptions(cls.path)
        cls.simulation=simulate(cls.a);cls.stats=diagnostics(cls.a,cls.simulation,bootstrap=50)
    def test_reference_workbook_and_simulation(self):
        check=validate_excel(self.path,self.a,self.simulation,self.stats)
        self.assertLess(check['deterministic_max_abs_error'],1e-10)
        self.assertLess(check['simulation_max_abs_error'],1e-10)
    def test_cashflow_identity_and_loss_tax(self):
        v=value(self.a)
        np.testing.assert_allclose(v['fcff'][:,1:],v['nopat']+v['depreciation']-v['capex']-v['delta_nwc'])
        self.assertTrue(np.all(v['tax'][v['ebit']<0]==0))
        self.assertAlmostEqual(v['fcff'][0,0],-.5)
    def test_neutral_controls_and_scenario_cashflows(self):
        a=value(self.a);b=value(self.a,volume=1,balance=1,spread=1,cost=1,wacc=1,fixed=0)
        np.testing.assert_array_equal(a['fcff'],b['fcff'])
        self.assertGreater(value(self.a,volume=1.2)['npv'][0],a['npv'][0])
        self.assertLess(value(self.a,fixed=.1)['npv'][0],a['npv'][0])
    def test_break_even_residual(self):
        m=break_even(self.a);v=value(self.a,volume=m)
        self.assertLess(abs(v['npv'][0]),1e-11)
        self.assertAlmostEqual(irr(v['fcff'])[0],self.a.base[6],places=11)
    def test_irr_root_handling(self):
        self.assertTrue(np.isnan(irr(np.array([-1,-1,-1]))[0]))
        self.assertAlmostEqual(irr(np.array([-100,110]))[0],.1)
        self.assertTrue(np.isnan(irr(np.array([-100,230,-132]))[0]))
    def test_sampling_reproducibility_and_support(self):
        x=self.simulation['drivers'];again=simulate(self.a)
        np.testing.assert_array_equal(x,again['drivers'])
        self.assertTrue(np.all(x>=self.a.scenarios.min(1)))
        self.assertTrue(np.all(x<=self.a.scenarios.max(1)))
        self.assertEqual(self.stats['positive_count'],3)
        lo,hi=self.stats['positive_ci95'];self.assertLess(lo,.0003);self.assertGreater(hi,.0003)
    def test_sampling_size_and_invalid_arguments(self):
        self.assertEqual(simulate(self.a,n=1000,with_irr=False)['fcff'].shape,(1000,6))
        with self.assertRaises(ValueError):simulate(self.a,rho=1)
        with self.assertRaises(ValueError):value(self.a,volume=-1)

if __name__=='__main__':unittest.main()
