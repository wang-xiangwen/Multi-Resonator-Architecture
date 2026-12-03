"""Regenerate Figure 4 from a saved M24 energy-bound run."""

import argparse
from dataclasses import dataclass
from fractions import Fraction
import gzip
import hashlib
import json
from pathlib import Path


@dataclass(frozen=True)
class FigureBounds:
    cap: Fraction
    idle_upper: Fraction
    idle_end_tick: int
    over_cap_lower: Fraction
    over_cap_start_tick: int
    over_cap_end_tick: int
    final_upper: Fraction
    over_cap_intervals: int


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_bounds(source: Path) -> FigureBounds:
    """Check the archived run and read the bounds shown in the figure."""
    for line in (source / "MANIFEST.sha256").read_text(encoding="utf-8").splitlines():
        expected, name = line.split("  ", 1)
        actual = hashlib.sha256((source / name).read_bytes()).hexdigest()
        require(actual == expected, f"Checksum mismatch: {name}")

    receipt = json.loads((source / "receipt.json").read_text(encoding="utf-8"))
    with gzip.open(source / "trace.json.gz", "rt", encoding="utf-8") as stream:
        trace = json.load(stream)

    rate = Fraction("1e-16")
    summary, = (profile for profile in receipt["profiles"] if Fraction(profile["gamma_data"]) == rate)
    series, = (profile for profile in trace["profiles"] if Fraction(profile["gamma_data"]) == rate)
    require(
        all(Fraction(profile["gamma_aux"]) == 2 * rate for profile in (summary, series)),
        "Figure 4 uses an auxiliary noise rate twice the DATA noise rate.",
    )
    rows = list(zip(trace["timeline"], series["intervals"], strict=True))
    cap = Fraction(receipt["energy_cap"])
    certified = []
    for interval, bounds in rows:
        lower = Fraction(bounds["throughout"][0])
        if interval["end_tick"] > interval["start_tick"] and lower > cap:
            certified.append((interval, lower))
    require(
        len(certified) == summary["intervals_entirely_over_cap"] == 6272,
        "Expected 6,272 positive-duration intervals certified above the cap.",
    )
    interval, lower = certified[0]
    start_tick, end_tick = interval["start_tick"], interval["end_tick"]
    first = summary["first_certified_over_cap_interval"]
    require(
        (start_tick, end_tick, lower)
        == (first["start_tick"], first["end_tick"], Fraction(first["energy_lower_bound"])),
        "The first over-cap interval disagrees with the receipt.",
    )

    idle_interval, idle_bounds = rows[0]
    idle_upper = Fraction(idle_bounds["throughout"][1])
    final_interval, final_bounds = rows[-1]
    final_upper = Fraction(final_bounds["end"][1])
    require(final_interval["phase"] == "correction_completion", "Missing final correction.")
    require(
        final_upper == Fraction(summary["end_after_correction"][1]) < cap < lower,
        "The final upper bound must agree with the receipt and fall below the cap.",
    )
    require(
        idle_upper <= Fraction("4.38e-6") and final_upper <= Fraction("0.015403") and lower >= Fraction("39.49"),
        "The rounded figure labels must preserve the direction of the certified bounds.",
    )
    return FigureBounds(cap, idle_upper, idle_interval["end_tick"], lower, start_tick, end_tick,
                        final_upper, len(certified))


def write_figure(bounds: FigureBounds, output: Path) -> None:
    """Draw the certified interval and the upper bound after correction."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import FixedLocator, LogFormatterMathtext, NullLocator

    matplotlib.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 9,
        "mathtext.fontset": "dejavusans",
        "pdf.fonttype": 42,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.edgecolor": "#535E69",
        "axes.labelcolor": "#1D2A36",
        "text.color": "#1D2A36",
        "xtick.color": "#1D2A36",
        "ytick.color": "#1D2A36",
    })
    burgundy = "#9A3D35"
    blue = "#17678B"
    cap_color = "#56616D"
    fig, (cycle_ax, final_ax) = plt.subplots(
        ncols=2, figsize=(5.88, 3.13), sharey=True,
        gridspec_kw={"width_ratios": [2.28, 1], "wspace": 0.13}
    )
    fig.subplots_adjust(left=0.135, right=0.978, bottom=0.19, top=0.825)
    fig.text(.135, .94, r"M24 native cycle   $\gamma_D=10^{-16},\ \gamma_A=2\gamma_D$", fontsize=10)

    for ax in (cycle_ax, final_ax):
        ax.set_yscale("log")
        ax.set_ylim(1.7e-6, 185)
        ax.yaxis.set_major_locator(FixedLocator([1e-5, 1e-3, 1e-1, 1e1]))
        ax.yaxis.set_major_formatter(LogFormatterMathtext(10))
        ax.yaxis.set_minor_locator(NullLocator())
        ax.grid(axis="y", color="#E5E9ED", linewidth=0.65)
        ax.axhline(float(bounds.cap), color=cap_color, linestyle=(0, (4, 3)), linewidth=1.2, zorder=2)
        ax.tick_params(length=3, width=.6)
    cycle_ax.set_title("(a) Start of the cycle", loc="left", fontsize=9.5, fontweight="bold", pad=6)
    final_ax.set_title("(b) After correction", loc="left", fontsize=9.5, fontweight="bold", pad=6)
    cycle_ax.set_ylabel(r"Mean original-check energy $V$", labelpad=5)
    cycle_ax.set_xlabel(r"Time $t$ ($10^3$ native ticks)", labelpad=6)
    cycle_ax.set_xlim(0, bounds.over_cap_end_tick / 1000)
    cycle_ax.set_xticks([0, 50, 100, 150, 200, 250])

    start = bounds.over_cap_start_tick / 1000
    end = bounds.over_cap_end_tick / 1000
    cycle_ax.axvspan(start, end, color=burgundy, alpha=0.075, linewidth=0)
    cycle_ax.hlines(float(bounds.idle_upper), 0, bounds.idle_end_tick / 1000, colors=blue, linewidth=2)
    cycle_ax.hlines(float(bounds.over_cap_lower), start, end, colors=burgundy, linewidth=2)
    cycle_ax.text(8, 8.3e-6, r"Upper bound  $4.38{\times}10^{-6}$", color=blue, fontsize=8)
    cycle_ax.text(start + 6, 73, r"Lower bound  $39.49$", color=burgundy, fontsize=8)
    cycle_ax.text(8, float(bounds.cap) * 1.24, r"Cap  $C_*\simeq 0.043709$", color=cap_color, fontsize=8)
    cycle_ax.text(start + 6, 3.4, "Above cap throughout", color=burgundy, fontsize=8)

    final_ax.set_xlim(0, 1)
    final_ax.spines["left"].set_visible(False)
    final_ax.tick_params(axis="y", left=False, labelleft=False)
    final_ax.set_xticks([.5], [r"$t=T^+$"])
    final_ax.plot([.5], [float(bounds.final_upper)], marker="_", markersize=13, markeredgewidth=2.1, color=blue, zorder=4)
    final_ax.annotate("", xy=(.5, .0031), xytext=(.5, float(bounds.final_upper)),
               arrowprops={"arrowstyle": "-|>", "color": blue, "lw": 1.3, "shrinkA": 0, "shrinkB": 0})
    final_ax.text(.5, .00115, "Upper bound\n0.015403", ha="center", va="top", fontsize=8, color=blue)

    output.mkdir(exist_ok=True, parents=True)
    fig.savefig(output / "m24-energy-cap.pdf", metadata={"Title": "M24 energy cap during a cycle and after correction"})
    fig.savefig(output / "m24-energy-cap.png", dpi=210)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description="Reproduce the M24 energy-cap figure.")
    parser.add_argument("run", type=Path, help="directory containing a member-energy receipt and trace")
    parser.add_argument("output", type=Path, help="directory for the PDF and PNG")
    args = parser.parse_args()
    bounds = read_bounds(args.run)
    write_figure(bounds, args.output)
    print(f"Verified {bounds.over_cap_intervals} over-cap intervals; first: "
          f"{bounds.over_cap_start_tick}–{bounds.over_cap_end_tick} ticks")
    print(f"Cap {float(bounds.cap):.12g}; post-correction upper {float(bounds.final_upper):.12g}")


if __name__ == "__main__":
    main()
