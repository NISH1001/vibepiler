# /// script
# requires-python = ">=3.12"
# dependencies = ["matplotlib>=3.8"]
# ///
"""The bootstrap figure for the README and for papers: bloat and tangle over the eleven rounds, and the removable lines.

Run:  uv run scripts/bootstrap_figure.py   (the block above declares matplotlib; uv installs it for this run only)
Writes docs/img/bootstrap.{svg,pdf,png}. Colour-blind safe (validated adjacent pairs), hatched bars, vector output.
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROUNDS = ["start", "r1\ndelete", "r2\nsplit", "r3\nsplit", "r4\nfold", "r5\nlive", "r6\nsplit", "r7\nmetrics", "r8\nfixes", "r9\nsplit", "r10\nfold", "r11\nsplit"]
BLOAT = [0.31, 0.31, 0.28, 0.26, 0.25, 0.23, 0.23, 0.20, 0.24, 0.23, 0.22, 0.22]  # two decimals throughout, as each round was recorded
TANGLE = [0.30, 0.31, 0.27, 0.26, 0.25, 0.23, 0.23, 0.20, 0.23, 0.23, 0.22, 0.22]
WASTE_LINES = [71, 34, 41, 31, 18, 18, 18, 22, 38, 46, 30, 34]
COGNITIVE_FROM = 7  # from round 7 (v0.4.0) tangle reads cognitive complexity, not cyclomatic: a new ruler, not a jump

BLUE, ORANGE, AQUA = "#2a78d6", "#eb6834", "#1baf7a"  # categorical slots 1, 2, 3 of the reference palette
INK, INK2, GRID = "#0b0b0b", "#52514e", "#dcdbd5"

def main() -> None:
    plt.rcParams.update({
        "font.family": "sans-serif", "font.size": 9, "axes.titlesize": 10, "axes.titleweight": "semibold", "axes.labelsize": 9,
        "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2, "text.color": INK,
        "axes.spines.top": False, "axes.spines.right": False, "svg.fonttype": "none", "pdf.fonttype": 42,
    })

    fig, (ax, bx) = plt.subplots(1, 2, figsize=(12.6, 3.1), dpi=300, gridspec_kw={"wspace": 0.26, "width_ratios": [1.15, 1.1]})
    fig.patch.set_facecolor("white")
    x = range(len(ROUNDS))

    # A. two unitless scores on one axis: solid vs dashed and circle vs square, so colour is never the only cue
    # with waste near zero the two coincide: tangle is a hollow square drawn larger, so the bloat dot shows inside it
    ax.plot(x, TANGLE, color=ORANGE, lw=2, ls="--", marker="s", ms=7.5, mfc="white", mew=1.6, label="tangle", zorder=2)
    ax.plot(x, BLOAT, color=BLUE, lw=1.6, marker="o", ms=4, label="bloat", zorder=3)
    end = len(ROUNDS) - 1
    if abs(BLOAT[-1] - TANGLE[-1]) < 0.01:  # one point: one label
        ax.annotate(f"bloat {BLOAT[-1]:.0%}\ntangle {TANGLE[-1]:.2f}", (end, BLOAT[-1]), xytext=(9, 0), textcoords="offset points", color=INK, fontsize=8, va="center")
    else:
        ax.annotate(f"bloat {BLOAT[-1]:.0%}", (end, BLOAT[-1]), xytext=(9, 4), textcoords="offset points", color=INK, fontsize=8)
        ax.annotate(f"tangle {TANGLE[-1]:.2f}", (end, TANGLE[-1]), xytext=(9, -9), textcoords="offset points", color=INK, fontsize=8)
    ax.annotate(f"{BLOAT[0]:.0%}", (0, BLOAT[0]), xytext=(2, 8), textcoords="offset points", color=INK, fontsize=8, ha="left")
    ax.set_xlim(-0.5, len(ROUNDS) + 0.9)  # room for the end label inside the panel
    ax.set_ylim(0.17, 0.34)
    ax.set_yticks([0.20, 0.25, 0.30])
    ax.set_yticklabels(["0.20", "0.25", "0.30"])
    for axis in (ax, bx):
        axis.axvline(COGNITIVE_FROM - 0.5, color=INK2, lw=0.8, ls=":", zorder=1)
    ax.annotate("tangle by\ncognitive", (COGNITIVE_FROM - 0.45, 0.335), color=INK2, fontsize=6.5, va="top")
    ax.set_xticks(list(x))
    ax.set_xticklabels(ROUNDS, fontsize=6.5)
    ax.set_title("Bloat and tangle, vibepiler on itself")
    ax.set_ylabel("share of the code")
    ax.grid(axis="y", color=GRID, lw=0.6, zorder=0)
    handles, labels = ax.get_legend_handles_labels()
    ax.legend(handles[::-1], labels[::-1], frameon=False, loc="lower left", fontsize=8, handlelength=2.6)  # bloat first, as in the text

    # B. the lines that could go, in lines: one series, hatched so it survives print and colour vision deficiency
    bars = bx.bar(x, WASTE_LINES, width=0.62, color=AQUA, edgecolor="white", linewidth=0, hatch="///", zorder=3)
    for b in bars:
        b.set_edgecolor("#0b6b4a")
        b.set_linewidth(0.6)
        bx.annotate(f"{int(b.get_height())}", (b.get_x() + b.get_width() / 2, b.get_height()), xytext=(0, 3), textcoords="offset points", ha="center", fontsize=8, color=INK)
    bx.set_ylim(0, 84)
    bx.set_yticks([0, 20, 40, 60, 80])
    bx.set_xticks(list(x))
    bx.set_xticklabels(ROUNDS, fontsize=6.5)
    bx.set_title("Removable lines shown by analysis")
    bx.set_ylabel("lines (of ~6,400 to ~10,900)", labelpad=4)
    bx.grid(axis="y", color=GRID, lw=0.6, zorder=0)
    bx.set_axisbelow(True)
    ax.set_axisbelow(True)

    fig.text(0.01, -0.06,
             "Each round: apply the top remarks of `vibepiler compile . -R`, re-run with --baseline. Round 1 deleted waste;\n"
             "rounds 2–3 split the most tangled functions; round 4 folded duplicates and accepted the judgment calls.\n"
             "Round 5 added the liveness pass, whose own new code brought 55 removable lines, and worked them off.\n"
             "Round 6 followed v0.2: it split the dependency check (complexity 51 to 18) and folded the decorator code\n"
             "both adapters had copied. Round 7 (v0.4.0) measured tangle by cognitive complexity and split the eight worst\n"
             "functions. Round 8 (v0.4.5) came after four feature releases; it fixed four analyzer bugs its self-report\n"
             "exposed and removed no code. Round 9 (v0.4.9, after the typed linker) split the nine most tangled functions\n"
             "and fixed the semantic tier's caller/callee pairs. Round 10 (after the JS/TS linker) worked waste: 20 of its 26 lines\n"
             "are a rule fix (a helper that keeps its caller under the cognitive limit is a split, not indirection), 6 are code.\n"
             "Round 11 (JS/TS gaps 5–10) worked off the branch's own new code: a near-duplicate, a swallowed error, six functions\n"
             "over the limits; 302 findings to 295 (main 293), bloat 22.3% to 22.2%, removable lines 34 (three named steps).\n"
             "Tangle is the share-weighted noisy OR of per-function terms; bloat = 1 − (1 − waste)(1 − tangle).\n"
             "Measured at -O3 by each round's own vibepiler, 54–64% of call sites linked.", fontsize=7, color=INK2, va="top")

    out = Path(__file__).resolve().parents[1] / "docs" / "img"
    out.mkdir(parents=True, exist_ok=True)
    for ext in ("svg", "pdf", "png"):
        fig.savefig(out / f"bootstrap.{ext}", bbox_inches="tight", facecolor="white")
    print("wrote", out / "bootstrap.{svg,pdf,png}")


if __name__ == "__main__":
    main()
