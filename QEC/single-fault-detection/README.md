# Exact costs of single-fault detection in resonator-mediated syndrome and logical parity measurements

Xiangwen Wang · Technical University of Munich (TUM)

[Paper (PDF)](paper.pdf) · [LaTeX source](tex/) · [Build instructions](tex/BUILD.md) · [Table XIV (CSV)](visit-order-summary.csv)

The paper studies the cost of detecting a single fault during syndrome extraction and logical parity measurement on a capacity-one resonator. Table XIV compares 16 contact orders for a logical parity measurement between two blocks of six data qubits. Each schedule uses 28 CZ gates, 10 MOVEs and 53 reference time units.

## Reproduce Table XIV

From this directory, run the following with Python 3.12. Choose a new name for the output directory on each run.

```sh
python -m pip install -r code/repro/requirements.txt
python -I -B code/repro/extensions/block_parity/order_benchmark.py visit-order-results
```

The benchmark checks the 32 ideal branches of each schedule and compares the Pauli-frame and Choi-state classifications of all 554 single-fault alternatives per schedule. It writes the schedules, branch records and fault classifications to the output directory. The five rows in `summary.json` and `table_rows.tex` match the CSV above.

The public code reproduces Table XIV. Appendix G of the paper describes the full set of checks recorded in the research archive.
