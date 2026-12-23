#!/usr/bin/env python3
"""Capital Budgeting Analysis of Establishing a DeFi Lending Platform.

Python model for the bachelor's thesis (ELTE, 2026).


This single file contains the full calculation:
  Part 1. FCFF valuation model (reads the assumptions from the Excel workbook).
  Part 2. Monte Carlo simulation with a Gaussian copula and its statistics.
  Part 3. Reconciliation of every Python result with the Excel workbook.
  Part 4. A runner that prints the main results.
  Part 5. Model validation and tests.

How to run:
  pip install numpy scipy openpyxl
  python Python_Model.py Financial_Model.xlsx

Units: USD millions, users in thousands, funded balances in USD thousands.
Excel is the assumption source. This file never edits the workbook.
Run the seven workbook and simulation checks with python Python_Model.py --test.
"""
from __future__ import annotations

# ==========================================================================
# Part 1. FCFF valuation model
# ==========================================================================
from dataclasses import dataclass
from pathlib import Path
import hashlib
import unittest
import sys
import numpy as np
import openpyxl
from scipy.optimize import brentq

DRIVERS = ("Users", "Balance per user", "Utilisation", "Interest spread",
           "Cash cost / revenue", "CAPEX", "WACC")

@dataclass(frozen=True)
class Assumptions:
    paths: np.ndarray
    scenarios: np.ndarray
    tax: float
    development: float
    audit: float
    capital: float
    life: float
    draws: int
    seed: int
    rho: float
    rho_low: float
    rho_high: float
    input_sha256: str

    @property
    def base(self) -> np.ndarray:
        return self.scenarios[:, 1].copy()

    @property
    def initial(self) -> float:
        return -(self.development + self.audit + self.capital)

    def as_dict(self) -> dict:
        return {k: v.tolist() if isinstance(v, np.ndarray) else v
                for k, v in self.__dict__.items()}

def load_assumptions(path: str | Path) -> Assumptions:
    """Read authoritative input cells, calculating base CAPM from raw inputs.

    Cached formula values are deliberately not needed to obtain assumptions.
    This permits Python runs after an input edit even before Excel refreshes.
    """
    book = openpyxl.load_workbook(path, data_only=False)
    s = book["Inputs"]
    def number(row: int, col: int = 3) -> float:
        v = s.cell(row, col).value
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not np.isfinite(v):
            raise ValueError(f"Inputs!{s.cell(row,col).coordinate} must be a finite numeric assumption")
        return float(v)
    paths = np.array([[number(r, c) for c in range(3, 8)] for r in range(27, 35)])
    wacc = number(19) + number(20) * number(21) + number(22)
    base_drivers = [paths[0,-1],paths[1,0],paths[2,-1],paths[3,-1],paths[5,-1],paths[6,0],wacc]
    scenarios = np.array([[base_drivers[r-38] if c == 4 else number(r,c)
                           for c in range(3,6)] for r in range(38,45)])
    if number(23) != 1:
        raise ValueError("This thesis model assumes all-equity financing")
    if np.any(paths < 0) or np.any(scenarios <= 0):
        raise ValueError("Paths must be nonnegative and scenario driver values positive")
    if not 0 <= number(9) < 1 or number(13) <= 0:
        raise ValueError("Invalid tax rate or depreciation life")
    if np.any(paths[2] > 1) or np.any(scenarios[2] > 1):
        raise ValueError("Utilisation must lie between zero and one")
    if not all(-1 < number(r) < 1 for r in [61,62,63]):
        raise ValueError("Copula correlations must lie strictly between -1 and 1")
    for r in [59,60]:
        if number(r) != int(number(r)) or number(r) < (100 if r == 59 else 0):
            raise ValueError("Draw count and seed must be valid integers")
    raw = {"paths": paths.tolist(), "scenarios": scenarios.tolist(),
           "scalars": [number(r) for r in [9,10,11,12,13,59,60,61,62,63]]}
    import json
    digest = hashlib.sha256(json.dumps(raw, sort_keys=True).encode()).hexdigest()
    return Assumptions(paths, scenarios, number(9),number(10),number(11),number(12),
                       number(13),int(number(59)),int(number(60)),number(61),number(62),number(63),digest)

def value(a: Assumptions, drivers=None, *, volume=1.0, balance=1.0,
          spread=1.0, cost=1.0, wacc=1.0, fixed=0.0) -> dict[str,np.ndarray]:
    """Evaluate one or many driver vectors using identical annual equations.

    Driver order is DRIVERS. Ratios scale entire base paths; fee rates stay fixed.
    Taxes apply only to positive EBIT. CAPEX also changes depreciation.
    The principal valuation has neither terminal value nor capital release.
    """
    x = np.atleast_2d(a.base if drivers is None else drivers).astype(float)
    if x.shape[1] != 7 or not np.all(np.isfinite(x)):
        raise ValueError("Expected a finite N by 7 driver matrix")
    controls=np.array([volume,balance,spread,cost,wacc,fixed],dtype=float)
    if not np.all(np.isfinite(controls)) or np.any(controls[:5]<=0) or fixed<0:
        raise ValueError("Multipliers must be positive; fixed cash costs nonnegative")
    ratios=x[:,:6]/a.base[:6]
    p=a.paths
    borrowed = p[0]*ratios[:,0,None]*p[1]*ratios[:,1,None]*balance*p[2]*ratios[:,2,None]*volume
    revenue = borrowed * (p[3]*ratios[:,3,None]*spread + p[4])
    cash_cost = revenue*p[5]*ratios[:,4,None]*cost + fixed
    capex=p[6]*ratios[:,5,None]
    depreciation=(a.development + np.cumsum(capex,axis=1))/a.life
    ebit=revenue-cash_cost-depreciation
    tax=np.maximum(ebit,0)*a.tax
    nwc=revenue*p[7]
    delta_nwc=np.diff(nwc,axis=1,prepend=0)
    fcff=np.column_stack([np.full(len(x),a.initial),ebit-tax+depreciation-capex-delta_nwc])
    discount=(1+x[:,6,None]*wacc)**-np.arange(6)
    return dict(npv=np.sum(fcff*discount,axis=1),fcff=fcff,revenue=revenue,
                ebit=ebit,tax=tax,nopat=ebit-tax,depreciation=depreciation,
                capex=capex,nwc=nwc,delta_nwc=delta_nwc,borrowed=borrowed,
                cash_cost=cash_cost,discount=discount)

def irr(cashflows: np.ndarray) -> np.ndarray:
    """Polynomial IRR; return NaN when there is no unique admissible real root.

    Discount factor q=1/(1+r), so sum(CF_t*q**t)=0. This avoids a solver guess
    selecting a different root. The thesis paths have a unique admissible root.
    """
    result=[]
    for cf in np.atleast_2d(cashflows):
        roots=np.polynomial.polynomial.polyroots(cf)
        q=[r.real for r in roots if abs(r.imag)<1e-8 and r.real>0]
        result.append(1/q[0]-1 if len(q)==1 else np.nan)
    return np.array(result)

def break_even(a: Assumptions) -> float:
    f=lambda m: float(value(a,volume=m)["npv"][0])
    hi=2.0
    while f(hi)<0 and hi<1024: hi*=2
    if f(hi)<0: raise ValueError("No positive volume break-even found within the search bracket")
    return brentq(f,1e-8,hi,xtol=1e-13)

def formula_fingerprint(path: str | Path) -> str:
    """Fingerprint valuation formulas only; presentation sheets are excluded."""
    book=openpyxl.load_workbook(path,data_only=False)
    lines=[f"{s.title}!{c.coordinate}:{c.value}" for s in book
           if s.title not in {"Cover","Dashboard","Statistics"}
           for row in s for c in row if c.data_type=="f"]
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()

# ==========================================================================
# Part 2. Monte Carlo simulation (Gaussian copula) and statistics
# ==========================================================================
import numpy as np
from scipy.special import ndtr
from scipy.stats import triang, spearmanr, binomtest, skew, kurtosis, norm

def simulate(a: Assumptions, *, n=None, seed=None, rho=None, with_irr=True) -> dict:
    n=a.draws if n is None else int(n);seed=a.seed if seed is None else int(seed)
    rho=a.rho if rho is None else float(rho)
    if not 100 <= n <= 1_000_000 or seed < 0 or not -1 < rho < 1:
        raise ValueError("Use 100–1,000,000 draws, nonnegative seed and -1 < rho < 1")
    # Explicit PCG64, row-major N x 7 normals, then correlated column 2.
    # Keeping this ordering is necessary to reproduce the original 10,000 draws.
    z=np.random.Generator(np.random.PCG64(seed)).standard_normal((n,7))
    z[:,2]=rho*z[:,0]+np.sqrt(1-rho*rho)*z[:,2]
    lo=a.scenarios.min(axis=1);hi=a.scenarios.max(axis=1);mode=a.base
    if np.any(hi<=lo): raise ValueError("Simulation bounds must have positive width")
    u=np.clip(ndtr(z),np.finfo(float).eps,1-np.finfo(float).eps)
    x=triang.ppf(u,(mode-lo)/(hi-lo),loc=lo,scale=hi-lo)
    v=value(a,x)
    return {"drivers":x,**v,"irr":irr(v["fcff"]) if with_irr else None,
            "n":n,"seed":seed,"rho":rho}

def describe(x: np.ndarray) -> dict:
    x=x[np.isfinite(x)]
    if len(x)<2: raise ValueError("At least two finite observations required")
    q=np.quantile(x,[.05,.25,.5,.75,.95])
    return dict(mean=float(x.mean()),median=float(q[2]),sd=float(x.std(ddof=1)),
                p5=float(q[0]),p25=float(q[1]),p75=float(q[3]),p95=float(q[4]),
                minimum=float(x.min()),maximum=float(x.max()),n=int(len(x)))

def diagnostics(a: Assumptions, run: dict, *, bootstrap=1000) -> dict:
    y=run["npv"];n=len(y);stats=describe(y);k=int(np.count_nonzero(y>0))
    ci=binomtest(k,n).proportion_ci(.95,method="exact")
    se=float(np.std(y,ddof=1)/np.sqrt(n));critical=norm.ppf(.975)
    ranks=spearmanr(np.column_stack([run["drivers"],y])).statistic[-1,:7]
    realised=float(spearmanr(run["drivers"][:,0],run["drivers"][:,2]).statistic)
    tail_count=max(1,int(np.ceil(.05*n)));tail_mean=float(np.sort(y)[:tail_count].mean())
    # Bootstrap Monte Carlo sampling variability, not parameter/model uncertainty.
    rng=np.random.Generator(np.random.PCG64(run["seed"]+1009))
    boot=[]
    for _ in range(bootstrap):
        sample=y[rng.integers(0,n,n)]
        boot.append([np.quantile(sample,.05),np.sort(sample)[:tail_count].mean()])
    boot_ci=np.quantile(np.array(boot),[.025,.975],axis=0).T.tolist() if bootstrap else []
    checkpoints=[max(2,int(round(n*f))) for f in [.025,.05,.10,.25,.50,1.0]]
    convergence=[]
    for size in checkpoints:
        xx=y[:size];ss=float(xx.std(ddof=1)/np.sqrt(size))
        convergence.append([size,float(xx.mean()),ss,float(xx.mean()-critical*ss),float(xx.mean()+critical*ss)])
    counts,edges=np.histogram(y,bins=np.linspace(-.9,.05,31))
    # Published chart uses these fixed bins. Also provide adaptive bins for changed assumptions.
    adaptive_counts,adaptive_edges=np.histogram(y,bins=40)
    qs=np.linspace(.01,.99,99)
    return {"npv":stats,"irr":describe(run["irr"]) if run["irr"] is not None else None,
        "positive_count":k,"positive_share":k/n,"positive_ci95":[float(ci.low),float(ci.high)],
        "mean_se":se,"mean_ci95":[stats["mean"]-critical*se,stats["mean"]+critical*se],
        "expected_shortfall":tail_mean,"tail_count":tail_count,
        "bootstrap_replicates":bootstrap,"tail_ci95":boot_ci,
        "skewness":float(skew(y,bias=False)),"excess_kurtosis":float(kurtosis(y,bias=False)),
        "spearman":dict(zip(DRIVERS,map(float,ranks))),"realised_spearman":realised,
        "theoretical_spearman":float(6/np.pi*np.arcsin(run["rho"]/2)),
        "volume_max":float(np.prod(run["drivers"][:,:3]/a.base[:3],axis=1).max()),
        "convergence":convergence,"histogram":[((edges[:-1]+edges[1:])/2).tolist(),counts.tolist()],
        "adaptive_histogram":[((adaptive_edges[:-1]+adaptive_edges[1:])/2).tolist(),adaptive_counts.tolist()],
        "cdf":[np.quantile(y,qs).tolist(),qs.tolist()],
        "n":n,"seed":run["seed"],"rho":run["rho"]}

# ==========================================================================
# Part 3. Reconciliation with the Excel calculation layer
# ==========================================================================
def validate_excel(path,a,run,d):
    book=openpyxl.load_workbook(path,data_only=True);errors=[]
    for col,row in [(3,33),(4,56),(5,79)]:
        v=value(a,a.scenarios[:,col-3]);s=book['Scenarios']
        errors.extend(abs(v['fcff'][0]-np.array([s.cell(row,c).value for c in range(3,9)])))
        errors.append(abs(v['npv'][0]-s.cell(11,col).value))
    for row in range(66,150):
        s=book['Sensitivity'];v,b,sp,c,r,f=[s.cell(row,k).value for k in range(3,9)]
        result=value(a,volume=v,balance=b,spread=sp,cost=c,wacc=r/a.base[6],fixed=f)
        errors.extend(abs(result['fcff'][0]-np.array([s.cell(row,k).value for k in range(19,25)])))
        errors.append(abs(result['npv'][0]-s.cell(row,25).value))
    errors.append(abs(break_even(a)-book['Sensitivity']['C16'].value))
    if max(errors)>1e-9:raise AssertionError(f"Excel/Python cash-flow mismatch: {max(errors)} USD m")
    mc=book['MonteCarlo'];sim_errors=[]
    rows={22:'mean',23:'median',24:'sd',25:'p5',26:'p25',27:'p75',28:'p95',29:'minimum',30:'maximum'}
    for row,key in rows.items():
        sim_errors.append(abs(d['npv'][key]-mc.cell(row,2).value))
        sim_errors.append(abs(d['irr'][key]-mc.cell(row,3).value))
    for row,key in [(31,'positive_share'),(32,'expected_shortfall'),(34,'realised_spearman'),(60,'volume_max')]:
        sim_errors.append(abs(d[key]-mc.cell(row,2).value))
    for row,name in zip(range(50,57),['Users','Utilisation','CAPEX','Cash cost / revenue','Balance per user','Interest spread','WACC']):
        sim_errors.append(abs(d['spearman'][name]-mc.cell(row,2).value))
    for row,rho in [(38,a.rho_low),(39,a.rho),(40,a.rho_high)]:
        rr=simulate(a,rho=rho,with_irr=False);yy=rr['npv'];ss=describe(yy)
        vals=[rho,ss['mean'],ss['p5'],ss['p95'],float(np.mean(yy>0)),float(np.sort(yy)[:int(.05*len(yy))].mean())]
        sim_errors.extend(abs(np.array(vals)-np.array([mc.cell(row,k).value for k in range(1,7)])))
    if max(sim_errors)>1e-8:raise AssertionError(f"Simulation mismatch: {max(sim_errors)}")
    assert sum(d['histogram'][1])==run['n']
    assert d['positive_count']==int(round(mc['B31'].value*run['n']))
    return {'deterministic_max_abs_error':float(max(errors)),
            'simulation_max_abs_error':float(max(sim_errors)),
            'scenario_count':3,'sensitivity_cases':84,'simulation_draws':run['n']}

# ==========================================================================
# Part 4. Runner
# ==========================================================================
def main(workbook: str) -> None:
    a = load_assumptions(workbook)
    print("DeFi lending platform: capital budgeting results")
    print("-" * 52)
    for j, name in enumerate(["Conservative", "Base", "Optimistic"]):
        v = value(a, a.scenarios[:, j])
        print(f"{name:<13} NPV {v['npv'][0]:+.3f} USD m   IRR {irr(v['fcff'])[0]:+.1%}")
    print(f"WACC (base)            {a.base[6]:.2%}")
    print(f"Break-even volume      {break_even(a):.2f} x expected volume")
    run = simulate(a)
    d = diagnostics(a, run)
    print("-" * 52)
    print(f"Monte Carlo            {run['n']:,} draws, seed {run['seed']}, rho {run['rho']}")
    print(f"Mean NPV               {d['npv']['mean']:+.3f} USD m")
    print(f"5% / 95% NPV           {d['npv']['p5']:+.3f} / {d['npv']['p95']:+.3f} USD m")
    print(f"Positive NPV outcomes  {d['positive_count']} of {run['n']:,}")
    lo, hi = d["positive_ci95"]
    print(f"Exact 95% interval     {lo:.4%} to {hi:.4%}")
    print("Rank sensitivity of NPV (Spearman):")
    for k, s in sorted(d["spearman"].items(), key=lambda kv: -abs(kv[1])):
        print(f"  {k:<22} {s:+.2f}")
    check = validate_excel(workbook, a, run, d)
    print("-" * 52)
    print(f"Excel reconciliation   max error {check['deterministic_max_abs_error']:.1e} USD m "
          f"({check['sensitivity_cases']} sensitivity cases, {check['scenario_count']} scenarios)")


# Part 5. Model validation and tests
ROOT = Path(__file__).resolve().parent

class ModelTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.path = ROOT / 'Financial_Model.xlsx'
        cls.a = load_assumptions(cls.path)
        cls.simulation = simulate(cls.a)
        cls.stats = diagnostics(cls.a, cls.simulation, bootstrap=50)

    def test_reference_workbook_and_simulation(self):
        check = validate_excel(self.path, self.a, self.simulation, self.stats)
        self.assertLess(check['deterministic_max_abs_error'], 1e-10)
        self.assertLess(check['simulation_max_abs_error'], 1e-10)

    def test_cashflow_identity_and_loss_tax(self):
        v = value(self.a)
        np.testing.assert_allclose(v['fcff'][:, 1:], v['nopat'] + v['depreciation'] - v['capex'] - v['delta_nwc'])
        self.assertTrue(np.all(v['tax'][v['ebit'] < 0] == 0))
        self.assertAlmostEqual(v['fcff'][0, 0], -0.5)

    def test_neutral_controls_and_scenario_cashflows(self):
        a = value(self.a)
        b = value(self.a, volume=1, balance=1, spread=1, cost=1, wacc=1, fixed=0)
        np.testing.assert_array_equal(a['fcff'], b['fcff'])
        self.assertGreater(value(self.a, volume=1.2)['npv'][0], a['npv'][0])
        self.assertLess(value(self.a, fixed=0.1)['npv'][0], a['npv'][0])

    def test_break_even_residual(self):
        m = break_even(self.a)
        v = value(self.a, volume=m)
        self.assertLess(abs(v['npv'][0]), 1e-11)
        self.assertAlmostEqual(irr(v['fcff'])[0], self.a.base[6], places=11)

    def test_irr_root_handling(self):
        self.assertTrue(np.isnan(irr(np.array([-1, -1, -1]))[0]))
        self.assertAlmostEqual(irr(np.array([-100, 110]))[0], 0.1)
        self.assertTrue(np.isnan(irr(np.array([-100, 230, -132]))[0]))

    def test_sampling_reproducibility_and_support(self):
        x = self.simulation['drivers']
        again = simulate(self.a)
        np.testing.assert_array_equal(x, again['drivers'])
        self.assertTrue(np.all(x >= self.a.scenarios.min(1)))
        self.assertTrue(np.all(x <= self.a.scenarios.max(1)))
        self.assertEqual(self.stats['positive_count'], 3)
        lo, hi = self.stats['positive_ci95']
        self.assertLess(lo, 0.0003)
        self.assertGreater(hi, 0.0003)

    def test_sampling_size_and_invalid_arguments(self):
        self.assertEqual(simulate(self.a, n=1000, with_irr=False)['fcff'].shape, (1000, 6))
        with self.assertRaises(ValueError):
            simulate(self.a, rho=1)
        with self.assertRaises(ValueError):
            value(self.a, volume=-1)


if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        unittest.main(argv=[sys.argv[0]], verbosity=2)
    else:
        main(sys.argv[1] if len(sys.argv) > 1 else ROOT / "Financial_Model.xlsx")
