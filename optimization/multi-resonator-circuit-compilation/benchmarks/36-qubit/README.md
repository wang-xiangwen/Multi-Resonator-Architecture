# The 36-qubit scheduling benchmark

The benchmark pairs eight circuits with four topologies, honeycomb (`HC`), ring (`RI`), triangular (`TR`), and control (`CT`). Each input has one frozen route, gate dependency graph, scheduling horizon, and reference weight. The benchmark minimizes MOVE count plus reference weight times schedule depth.

| Configuration | Resonator assignment | Occupancy rule |
| --- | --- | --- |
| C00 | Fixed by the preliminary schedule | Serialized |
| C10 | Any compatible resonator | Serialized |
| C01 | Fixed by the preliminary schedule | Concurrent |
| C11 | Any compatible resonator | Concurrent |

The two paths introduce resonator choice and concurrency in opposite orders. They share C00 and C11. The eight circuits were selected from the larger archive after its results were available. The comparison covers these 32 routed inputs.

- [paired-results.csv](results/paired-results.csv) gives per-input costs, MOVE counts, depths, and gains.
- [replay-data.zip](replay-data.zip) contains the archived path schedules, the five independent C01 runs, and the strict-better check. The other 27 C01 costs follow from unique compatible assignments and the checked C11 schedules.

From the package root, run `python run.py replay` to check the archived results. To run the five fixed-concurrent cases and regenerate both paths in this directory, use the commands below with new output locations.

```sh
python solve_fixed.py --out fresh-native
python check_better.py --native fresh-native --output fresh-strict.json
python verify_results.py --native fresh-native --out fresh-results
python trace_paths.py --out fresh-paths.json
```

`trace_paths.py` uses the archived costs in `results/paired-results.csv` to certify endpoints. Fresh searches can select different schedules with the same optimum cost.
