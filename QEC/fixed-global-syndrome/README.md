# Movement–Time Laws for Fixed Global Syndrome Extraction with Capacity-One Resonators

Xiangwen Wang · Technical University of Munich (TUM)

[Paper (PDF)](paper.pdf) · [LaTeX source](tex/) · [Build instructions](tex/BUILD.md) · [Table II (CSV)](finite-width-summary.csv)

The paper studies the cost of measuring the two global Pauli checks $X^{\otimes n}$ and $Z^{\otimes n}$ with capacity-one resonators. Table II compares movement and completion-time costs at four widths under the reference timing profile.

## Reproduce Table II

Run the following command from this directory. The benchmark uses Python 3.12 and its standard library.

```sh
python -I -B code/finite_width.py --output reproduced-table.csv
```

The script recomputes the four rows and checks the native schedule for every feasible ordered-tree size in Appendix L, giving 507 calendars. It compares all table entries with the CSV above. The last column is an upper bound on the extra weighted cost of the single-fault diagnostic. It subtracts the rounded ideal lower bound from the best of the three listed diagnostic costs.

The paper gives the analytical guarantees for the construction. Its research archive records the separate instrument, fault-classification, readout-duration and finite-exclusion checks.
