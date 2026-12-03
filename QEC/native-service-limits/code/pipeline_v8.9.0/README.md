# Reproduction guide

Use Python 3.14. From the repository root, enter the code directory and install
the [dependencies](requirements.txt).

~~~sh
cd code/pipeline_v8.9.0
python -m pip install -r requirements.txt
~~~

The [code and data map](../README.md) explains the files these commands use.
Run computational checks from this directory. Give each run a fresh output
directory.

## Check the archived inputs and replay T34

~~~sh
python -B -m i1v890 protected
python -B -m i1v890 run --only toy --out ../../t34-check
~~~

The first command checks the paper and fixture hashes. The T34 run checks the
source binding, replays a 34-DATA-qubit native cycle, and verifies the feedback
from its readout records. Start with `t34-check/receipt.json` for the status and
cycle counts.

## Recompute the M24 bounds and regenerate Figure 4

~~~sh
python -B -m i1v890 member-energy --cycle ../../data/m24-native-cycle --gamma-data 1e-16 --aux-over-data 2 --local-support --out ../../m24-check
~~~

The run uses the archived group fingerprints and final readouts. Its
`receipt.json` summarizes the energy cap, certified intervals and the bound
after correction. Its `trace.json.gz` pairs each time interval with the
corresponding energy bounds. Figure 4 uses the DATA noise rate `1e-16` and
an auxiliary noise rate twice as large. The certified count in this profile is
6,272 intervals entirely above the cap.

From the repository root, draw Figure 4 from the saved trace.

~~~sh
python -m pip install matplotlib==3.11.1
python -B code/plot_m24.py data/m24-energy-bounds generated-figure
~~~

Use `m24-check` in place of `data/m24-energy-bounds` to draw the figure from a
fresh computation. The script writes `m24-energy-cap.pdf` and
`m24-energy-cap.png` in the chosen output directory.

## Run the other finite checks

From the same code directory, use the commands below for M16, the admitted
seed, or the test suite.

~~~sh
python -B -m i1v890 member-energy --cycle ../../data/m16-native-cycle --gamma-data 1e-16 --aux-over-data 2 --local-support --out ../../m16-check
python -B -m i1v890 admission-example --verify ../../data/admitted-seed/seed.json.gz --out ../../seed-check
python -B -m pytest -q -p no:cacheprovider tests
~~~

The seed run checks the sufficient theorem's hypotheses and evaluates its
budget using symbolic cycle counts. A fresh large native-cycle run can take
substantially longer than verifying an archived cycle.

The T34 noise run compares three noise profiles and checks small windows
against a density-matrix reference. It is the longer benchmark.

~~~sh
python -B -m i1v890 run --config configs/gsf_upgrade.json --only exact_noise --out ../../t34-noise
~~~

Use `python -B -m i1v890 --help` to list the other available subcommands.
