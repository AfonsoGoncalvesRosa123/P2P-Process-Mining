# Purchase-to-Pay Process Mining (BPI Challenge 2019)

Where do purchase orders get stuck between ordering and payment? I mined **1.6M events** from a real procure-to-pay process (a multinational paints and coatings company, 2018) to measure cycle times, find bottlenecks, check compliance and size the impact of rework and payment blocks.

**Tools:** Python (pandas, pm4py, matplotlib), process mining (event logs, variants, directly-follows analysis).

![Process map](images/process_map.png)

## Key findings

Main flow: *3-way match, invoice before goods receipt*, which covers **220,886 of 251,270 cases (88%)**.

| Metric | Value |
|---|---|
| Median cycle time (order → invoice cleared) | **77 days** (p90: 127) |
| Cases fully paid by the end of the log | 78.6% |
| Share of waiting time between *invoice recorded* and *invoice cleared* | **40%** (median 43 days) |
| Cases with a payment block | **27.9%**, +14 days median, €204M in value |
| Cases with rework (price/quantity changes, cancellations) | **13.3%**, +21 days median |
| Paid before goods were received (3-way flows) | 0.3% (655 cases, €1.8M) |

1. **Payment is the slowest stage, not delivery.** Goods arrive about 8 days after the order (median), but invoices wait 43 days between being recorded and being paid. Some of this is probably agreed payment terms, so it needs to be checked against contracts before calling it a problem.
2. **Packaging drives most of the delay.** It is the largest spend area (42% of the flow) and the slowest: 99 days vs 62 days for everything else. The gap is almost entirely in *invoice recorded → cleared* (**70 vs 29 days**).
3. **Payment blocks add two weeks.** 28% of cases are blocked before payment. Latex & Monomers has the highest block rate (44%).
4. **Three vendors cause a disproportionate share of rework.** They have 2.0% of the cases but **11.2% of all rework**, mostly quantity changes (60% of their cases) and price changes (34%).
5. **Compliance is good.** Only 0.3% of 3-way cases were paid before the goods receipt, and no *invoice after GR* case had its invoice recorded too early.
6. **There is a backlog of open items.** 47,250 cases (€201M) have no payment recorded, and 30% of them have no goods receipt either.

![Where the time goes](images/bottlenecks.png)

## Recommendations

| # | Action | Why |
|---|---|---|
| 1 | Compare Packaging payment times with the contracted payment terms | 70 days from invoice to payment vs 29 elsewhere. If it is not the terms, invoices are sitting idle |
| 2 | Run a root-cause analysis on payment blocks, starting with Latex & Monomers | 28% of cases are blocked (+14 days each). Halving them would save ~340k case-days of waiting per year |
| 3 | Review order quantities and price agreements with the 3 high-rework vendors | 2% of cases cause 11% of rework, and each rework case takes 21 extra days |
| 4 | Clean up the open-item backlog | €201M in open cases, and almost a third were never received |

![Cycle time distribution](images/cycle_time.png)

## Data

- **Source:** [BPI Challenge 2019](https://doi.org/10.4121/uuid:d06aff4b-79f0-45e6-8ec8-e19730c248f1) (van Dongen, 4TU.ResearchData). It is a real, anonymised event log of purchase orders created in 2018. The approval workflow is not included.
- **Size:** 1,595,923 events, 251,734 cases (one case = one purchase order item), 42 activities, 1,975 vendors, 76,349 purchase orders.
- **Cleaning:**
  - Removed 82 cases with impossible dates (events from 1948 to 2016, and 2020).
  - Removed 382 cases whose order was not created in 2018, as the dataset description specifies.
  - Kept the 180,913 "duplicate" events (same case, activity and timestamp). They are almost all multiple goods receipts or service entries on the same day (partial deliveries), not errors.

## Method

| Script | What it does |
|---|---|
| `01_load.py` | Reads the XES log with pm4py, saves it to Parquet and runs data-quality checks |
| `02_clean_overview.py` | Cleans the log and computes KPIs by flow type: cycle time, closure rate, variants, rework |
| `03_bottlenecks.py` | Stage durations, waiting time per transition, impact of blocks and rework, spend areas, vendors |
| `04_map_compliance.py` | 3-way match compliance, the numbers behind the recommendations, case table export |
| `05_process_map.py` | Draws the directly-follows process map (matplotlib, no Graphviz needed) |

The analysis is split by item category, because each flow (3-way match with invoice before or after goods receipt, 2-way match, consignment) has a different expected process. Consignment has no invoices in this log.

## Limitations

- Time between invoice and payment cannot be judged without the payment terms, which are not in the data.
- Data is from 2018, and the company and vendors are anonymised.
- Cases still open at the end of the log are excluded from cycle-time statistics, so slow cases may be under-represented.

## How to run

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install pm4py pandas pyarrow matplotlib
# put BPI_Challenge_2019.xes in data/
python 01_load.py
python 02_clean_overview.py
python 03_bottlenecks.py
python 04_map_compliance.py
python 05_process_map.py
```
