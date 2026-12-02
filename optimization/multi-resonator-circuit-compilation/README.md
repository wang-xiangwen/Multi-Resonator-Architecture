# Multi-Resonator Circuit Compilation

Code and benchmarks for the bachelor’s thesis *Compilation for Multi-Resonator Superconducting Bus Architectures*. The code maps and routes a logical circuit, then schedules its gates and MOVE operations. The benchmarks use eight logical circuits and four topology families to study scheduling on 36-qubit architectures and compare the results with matched 18-qubit architectures.

## Run one circuit

Use Python 3.11.9. From this directory, create and activate a virtual environment, then install the pinned dependencies.

```sh
python -m venv .venv
```

In PowerShell, run `.\.venv\Scripts\Activate.ps1`. On macOS or Linux, run `source .venv/bin/activate`.

```sh
python -m pip install -r requirements.lock
python run.py solve Graph3 RI
```

The command starts from the Graph3 logical circuit and uses the ring topology (`RI`). It prepares the placement and route, solves the three scheduling models, then replays each returned schedule. The table gives the expected MOVE counts and depths.

| Model | MOVEs | Depth |
| --- | ---: | ---: |
| A1 | 4 | 8 |
| A2 | 4 | 8 |
| A3 | 4 | 6 |

The JSON output gives the exact cost and certificate status for each model. `python run.py list` shows the available circuit and topology names. Use `--level A3` to solve one model or `--output graph3-run` to keep its execution records in a new directory.

## Replay the thesis benchmarks

```sh
python run.py replay
```

The benchmark directories contain the scripts, CSV tables, and JSON summaries. Their `replay-data.zip` files hold the schedules and inputs used to verify those tables. The command unpacks the evidence into temporary directories, replays the schedules, and checks the regenerated tables and summaries against the archived results. Run `python run.py replay --output replay/thesis` to keep the new tables.

| Study | Inputs and evidence | Results |
| --- | --- | --- |
| 36 qubits | [32 routed inputs, four scheduling configurations](benchmarks/36-qubit/README.md) | [Paired CSV](benchmarks/36-qubit/results/paired-results.csv), [summary](benchmarks/36-qubit/results/summary.json) |
| 18 vs 36 qubits | [32 matched inputs and native schedule records](benchmarks/18-vs-36/README.md) | [Paired CSV](benchmarks/18-vs-36/results/paired-18-vs-36.csv), [summary](benchmarks/18-vs-36/results/summary.json) |
| Reference archive | [13 circuits and four topologies](data/inputs.json), [receipt index](data/archive-index.json) | `python run.py verify` replays the 156 archived upper-bound schedules and checks the reported cost intervals |

Replay checks the schedules and recorded bounds. `solve` starts a new solver run. The benchmark READMEs give the commands for generating fresh runs.

## Read the code

1. [run.py](run.py) dispatches a solve or benchmark replay.
2. [study.py](src/mrdc/study.py) assembles a named logical input, topology, placement, route, and scheduling request. [compile.py](src/mrdc/compile.py) builds the routed gate dependency graph.
3. [plan.py](src/mrdc/plan.py) constructs a preliminary schedule. [restriction_spec.py](src/mrdc/restriction_spec.py) defines the A1–A3 rules, and [cp.py](src/mrdc/cp.py) encodes the scheduling constraints.
4. [replay.py](src/mrdc/replay.py) checks schedule feasibility and reconstructs the MOVE count and depth used to compute the cost.

`python run.py smoke` compares CP-SAT with an independent MILP on one CZ. The [technical details](technical-details.md) describe the fixed resonator assignments and the six-CZ validation case.

## Data provenance

The shared solver, inputs, and execution records are drawn from the thesis reproduction archive. [The input manifest](data/inputs.json) records the source circuit identifiers and synthetic generator parameters. The thesis attributes GHZ3, GHZ4, and Graph3 to MQT Bench. The archive leaves the MQT Bench release unspecified.
