# Code and data

Start with the [reproduction guide](pipeline_v8.9.0/README.md) to replay T34,
recompute the M24 energy bounds, or regenerate Figure 4. The Python package runs
from `code/pipeline_v8.9.0`. The plotting script runs from the repository root.

## Where to start

| File or directory | Purpose |
| --- | --- |
| [`plot_m24.py`](plot_m24.py) | Reads the M24 receipt and interval trace, verifies the plotted bounds, and writes Figure 4 as PDF and PNG. |
| [`i1v890/__main__.py`](pipeline_v8.9.0/i1v890/__main__.py) | Command-line options and entry points for the reproduction checks. |
| [`i1v890/pipeline.py`](pipeline_v8.9.0/i1v890/pipeline.py) | Runs the finite checks, binds results to the paper and inputs, and writes receipts and manifests. |
| [`configs/`](pipeline_v8.9.0/configs/) | `first_round.json` defines the placement, schedule and default noise checks. `gsf_upgrade.json` sets the T34 exact-noise profiles and sampling seeds. |
| [`inputs/`](pipeline_v8.9.0/inputs/) | The T34 check matrix and the frozen M16 and M24 seed matrices. |
| [`spec/`](pipeline_v8.9.0/spec/) | `SOURCE_BINDINGS.json` maps checks to paper labels and pins the TeX and PDF. `PROTECTED_BASELINE.sha256` pins the files used by `protected`. |
| [`tests/`](pipeline_v8.9.0/tests/) | Regression tests for construction, scheduling, noise propagation and bounds. |
| [`requirements.txt`](pipeline_v8.9.0/requirements.txt) | Python dependencies for the numerical checks and tests. The figure uses Matplotlib separately. |

The independent [placement checks](placement_checks/) are small reference
fixtures. `check_common.py` supplies the reference helpers, `check2_hgp.py`
rebuilds the seed and `check3_geometry.py` checks the installation. The
`check4_placements.out.json` file stores reference placements. The
`check_r3_common.py` and `check_r3_schedule.out.json` files supply a second
installation builder and the reference T34 schedule counts. The
[continuous-replay fixtures](continuous_replay_v1.12/results_full_cycle/)
contain the event table and energy samples for the small density-matrix
cross-check.

## Modules by task

These files live in [`pipeline_v8.9.0/i1v890/`](pipeline_v8.9.0/i1v890/).
The package version is in `__init__.py`.

| Task | Files and responsibilities |
| --- | --- |
| Construct a code member | `member.py` builds hypergraph-product members and verifies seed properties. `gf2.py` supplies exact binary linear algebra. |
| Set up the hardware and cut | `installation.py` builds the layout. `injection.py` assigns DATA to carriers. `partition.py` cuts the layout into parts. `certificate.py` checks the cut certificate for a placement. |
| Compile and replay a native cycle | `routing.py` chooses routes. `compiler.py` emits native operations. `rules.py` defines shared timing and readout rules. `native.py` independently checks the emitted operations. `residency.py` counts charged residency across each window. |
| Run larger cycles | `pilot.py` checks selected M16 groups. `fullcycle.py` verifies full cycles group by group. `checkpoint.py` stores validated chunks for resuming a run. |
| Apply ideal gates | `pauli.py` represents signed Pauli operators. `stabilizer.py` implements tableaux. `ideal.py` executes the ideal native schedule and checks labelled instruments and feedback. |
| Cross-check noisy evolution | `noise.py` and `gsf.py` propagate Pauli-jump trajectories. `dense.py` integrates small density matrices independently. `crossval.py` compares the engines on small windows. `experiments.py` runs the T34 profiles. |
| Bound energy and operator support | `member_energy.py` computes cycle-wide noisy energy intervals. `idle_energy.py` covers the initial idle interval. `first_vertical.py` checks the first matching layer. `support.py` propagates observables backward, `member_support.py` bounds their support, and `native_support.py` spot-checks native gate windows. `stock.py` checks the cut entanglement for the fixed pure CSS input. |
| Check the sufficient theorem's budget | `admission.py` verifies the saved seed. `service.py` evaluates energy and horizon inequalities. `constants.py` supplies the paper's constants. |
| Identify saved results | `canon.py` supplies deterministic serialization, hashes and rule-failure reports. |

## Saved evidence

The [benchmark summary](../benchmark-summary.csv) lists the instances and
their scope. The files below let a reader inspect the results without running
the full simulations.

| Directory | What's inside |
| --- | --- |
| [`data/t34/`](../data/t34/) | Saved noise-profile summaries and the small density-matrix cross-check. |
| [`data/m16-native-cycle/`](../data/m16-native-cycle/) and [`data/m24-native-cycle/`](../data/m24-native-cycle/) | `groups.json.gz` contains compiled group fingerprints and timing. `records.json.gz` contains the actual readout identifiers and completion ticks. The energy command uses both files. |
| [`data/m16-energy-bounds/`](../data/m16-energy-bounds/) and [`data/m24-energy-bounds/`](../data/m24-energy-bounds/) | `trace.json.gz` contains the interval timeline and energy bounds. The M24 trace and receipt supply Figure 4. |
| [`data/admitted-seed/`](../data/admitted-seed/) | `seed.json.gz` is the concrete seed. The receipt gives its certificate, symbolic cycle counts and sufficient-theorem budget. |

A `receipt.json` records status, inputs and headline results.
`MANIFEST.sha256` checks the accompanying file bytes. The
[provenance file](../data/provenance.json) links the saved evidence to the
computational archive.
