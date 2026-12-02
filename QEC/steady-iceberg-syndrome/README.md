# Resonator and Helper Budgets for Steady Iceberg Syndrome Extraction

Xiangwen Wang · Technical University of Munich (TUM)

[Paper (PDF)](paper.pdf) · [LaTeX source](tex/) · [Build instructions](tex/BUILD.md) · [Table XI (CSV)](six-data-readout-summary.csv)

The paper studies repeated Iceberg syndrome extraction with four MOVEs per round. Table XI compares the mean period for six data qubits, two resonators and two helpers. Each benchmark schedule repeats a pair of slots with the helper roles exchanged. Its readout deadline is the end of the next slot's assigned readout pair.

## Reproduce Table XI

From this directory, run the following with Python 3.12. Choose a new output filename on each run.

```sh
python -m pip install -r code/requirements.txt
python -I -B code/readout_benchmark.py --output six-data-readout.json
```

The benchmark checks the four tabulated readout durations and the two points 0.01 ns away from the long-readout threshold. At each duration it verifies 16 weighted, labelled instrument branches per slot and compares both fault-classification implementations across the 251 single faults per slot. The JSON also records six startup alternatives and the 62 dated operations used in Figure 6 at 800 ns readout.

At 673.35 and 800 ns the safe lower and upper bounds agree. For 500 and 600 ns the CSV gives the certified interval. The paper describes the analytic lower bounds. The research archive records the separate contact-order certificates, finite-window checks and noise simulations.
