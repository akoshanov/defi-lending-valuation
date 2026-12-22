# Capital Budgeting Analysis of Establishing a DeFi Lending Platform

Finance and Accounting · Eötvös Loránd University, Faculty of Economics · November 2026  

[Research note](Research_Note.pdf) · [Defence slides](Defence_Slides.pdf) · [Computational supplement](Appendix.pdf)

## How much lending would justify the investment?

I estimated the cash flows of a proposed lending platform in Hungary. At a 13.46% discount rate, the five-year base case has an NPV of approximately −$570,000. For NPV to reach zero, borrowing volume in each year would have to rise to 2.47 times the base projection, holding other inputs fixed.

The investment decision depends on the horizon. The main valuation assigns no terminal value. A separate continuation calculation assumes that year-five profitability persists and yields a positive NPV of approximately $130,000. The final slide sets out the assumptions behind that reversal.

## Replication files

- [Excel workbook](Financial_Model.xlsx) — download and open in Excel. Start with Dashboard, then inspect Inputs, WACC and Model.
- [Python model](model.py) — valuation, break-even calculation, Monte Carlo simulation and reconciliation.
- [Tests](test_model.py) · [Package versions](requirements.txt) · [Reference output](results.txt)

Download the repository using **Code → Download ZIP** and extract it. Run the following in the extracted folder with Python 3.12 in a clean environment.

```bash
python -m pip install -r requirements.txt
python model.py
python -m unittest -v test_model
```

Keep the original workbook alongside the script. Python reads stored cell values. If you change assumptions, recalculate and save a separate copy in Excel. The tests target the original inputs.

## Reading the results

| Scenario | Five-year NPV (USD thousands) |
|---|---:|
| Conservative | −967 |
| Base | −570 |
| Optimistic | +426 |

The supplement extends the thesis with 10,000 draws (PCG64, seed 42). Three yielded positive NPV under the specified input distributions. This frequency depends on the model assumptions. It is not an empirical estimate of commercial success.

The script checks cash flows and NPV against stored Excel results for three scenarios and 84 sensitivity cases. It also checks the break-even multiple and selected simulation statistics. For the conservative scenario, Python prints the numerical IRR of −95.2%. Table 1 of the supplement follows the workbook's reporting convention of “n/m”. The investment decision uses NPV.

Personal identifiers have been removed from the public copies. The full thesis is held privately. The computational supplement includes the research disclosures and instructions for replication.
