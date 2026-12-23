# Capital budgeting for a DeFi lending platform in Hungary

Would five years of lending income justify a $500,000 investment? I estimated annual free cash flows for a proposed platform and tested how much borrowing it would need to break even.

At a discount rate of 13.46%, the base case yields an NPV of **−$570,000**. Borrowing would have to reach **2.47 times** the projected volume each year for NPV to reach zero, holding other inputs fixed. I would test demand with a pilot before committing the full investment.

## Reading guide

| File | What to look for |
|---|---|
| [Appendix](Appendix.pdf) | Valuation assumptions, simulation design, findings and references. |
| [Defence slides](Defence_Slides.pdf) | A short overview and the effect of extending the forecast horizon. |
| [Financial model](Financial_Model.xlsx) | Download the workbook. Start with Dashboard, then follow Inputs and WACC into Model. |
| [Python model](Python_Model.py) | Cash flows, break-even calculation, Monte Carlo simulation and seven tests. |
| [Test results](Test_Results.txt) | Numerical output, comparison with Excel and individual test outcomes. |

## Interpreting the results

The five-year valuation excludes terminal value. The final slide shows how a continuation scenario raises NPV to about $130,000 if year-five profitability persists.

Three of 10,000 simulated outcomes produced a positive NPV. This frequency depends on the assumed input distributions and their dependence. The strongest associations with NPV were the number of funded users and utilisation.

## Reproducing the analysis

Download and extract the repository. In a clean Python 3.12 environment, run these commands from the extracted folder.

```bash
python -m pip install numpy==2.3.5 scipy==1.17.0 openpyxl==3.1.5
python Python_Model.py
python Python_Model.py --test
```

The script reads cached Excel values and checks three scenarios and 84 sensitivity cases. The simulation uses PCG64 with seed 42. For the conservative case, Python reports a numerical IRR of −95.2%. The workbook and Appendix mark it as n/m. The investment decision uses NPV.

This repository contains the computational supplement to an undergraduate thesis at Eötvös Loránd University. The full thesis is private.
