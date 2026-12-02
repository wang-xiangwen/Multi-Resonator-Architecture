# The 18- versus 36-qubit benchmark

The same eight logical circuits and four topology families are used at each size. Placement and routing run separately on the two sizes. Costs are compared within each route using its own A1 baseline and exact reference weight. The comparison uses the four configurations C00, C10, C01, and C11 described in the [36-qubit benchmark](../36-qubit/README.md).

- [paired-18-vs-36.csv](results/paired-18-vs-36.csv) gives the per-input comparison. [summary.json](results/summary.json) gives the aggregate counts.
- [replay-data.zip](replay-data.zip) contains the four smaller architectures, 32 prepared routes, 32 accepted solver records, and the shortest-path certificate used for the serialized case. The CSV's `records` column identifies the corresponding record inside the archive.

From this directory, run `python compare.py --out fresh-results` to replay the archived schedules and regenerate the comparison. The script unpacks the evidence into a temporary directory.

To run the searches from the archived logical inputs, work in a disposable copy of the full package. The search scripts write their results back into this benchmark’s directories.

```sh
python prepare.py
python run.py --workers 8 --seconds 50
python refine.py B6-MID_RI B6-MID_HC --seconds 65
python serial_search.py B6-MID_HC 00
python refine.py B6-MID_HC --outdir confirmed-interval --seconds 80
python compare.py --evidence-dir . --out fresh-results
```

Each CP-SAT search uses one worker and seed 0. The archive contains the refinements used to close the two harder cost intervals. On a new machine the time limits can change which bounds a single search returns.
