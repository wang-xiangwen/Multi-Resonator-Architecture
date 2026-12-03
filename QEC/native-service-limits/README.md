# Native service limits for continuous stabilizer maintenance

Xiangwen Wang · Technical University of Munich (TUM)

[Paper (PDF)](paper.pdf) · [LaTeX source](tex/) · [Build instructions](tex/BUILD.md) · [Benchmark summary (CSV)](benchmark-summary.csv)

The paper gives necessary and sufficient bounds for continuous
original-check energy maintenance on a planar installation with
capacity-one mediators. The finite examples check the native schedules,
their readout-driven feedback, and bounds on the check energy.

## Code and reproduction

- [Code and data map](code/README.md) explains what the source files, fixtures and saved results do.
- [Reproduction guide](code/pipeline_v8.9.0/README.md) gives commands for T34, M16, M24, Figure 4 and the admitted seed.

For a first check, use Python 3.14 and run the following from the repository root.

~~~sh
cd code/pipeline_v8.9.0
python -m pip install -r requirements.txt
python -B -m i1v890 run --only toy --out ../../t34-check
~~~

The M24 example in Figure 4 certifies that the energy is above the cap
throughout 6,272 intervals and puts the final post-correction upper bound
below the cap. The admitted-seed example evaluates the sufficient theorem
using symbolic cycle counts.
