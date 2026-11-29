"""complexity: cyclomatic and cognitive complexity, length, nesting and parameter count per function."""

from __future__ import annotations

from vibepiler.ir.model import CALLABLE_KINDS
from vibepiler.ir.program import Program
from tree_sitter import Node as TSNode

from vibepiler.frontend.languages.base import LanguageSpec
from vibepiler.frontend.loader import SourceFile
from vibepiler.passes.astutil import max_nesting
from vibepiler.passes.base import Pass
from vibepiler.passes.cognitive import cognitive
from vibepiler.passes.halstead import halstead, maintainability
from vibepiler.passes.metric import SCOPES
from vibepiler.passes.diagnostic import Diagnostic, Severity


def cyclomatic(body: TSNode, spec: LanguageSpec, sf: SourceFile, units: frozenset[tuple[int, int]]) -> int:
    """McCabe's number, 1 + decision points, counted as radon and ESLint count them: per function, a closure's branches
    are not its parent's (radon #68). A nested function that is a unit of its own is scored on its own; an inline
    callback or returned closure has no name to carry a score, so the function that holds it reports the worse of its
    own number and the closure's (`(fn) => (set, get) => {...}` is as complex as the middleware it returns)."""
    cc, worst, stack = 1, 0, list(body.children)
    while stack:
        n = stack.pop()
        if n.type in spec.function_types:
            if (n.start_byte, n.end_byte) not in units:
                worst = max(worst, cyclomatic(n, spec, sf, units))
            continue
        if spec.is_branch(n, sf) or n.type in spec.opaque_branch_types:
            cc += 1
        if n.type not in spec.opaque_branch_types:
            stack.extend(n.children)
    return max(cc, worst)


class ComplexityPass(Pass):
    name = "complexity"
    description = "Cyclomatic and cognitive complexity, function length, nesting depth and parameter counts over thresholds."
    analogue = "control-flow analysis"
    cost = 1

    def run(self, program: Program) -> list[Diagnostic]:
        th = program.config.thresholds
        diags: list[Diagnostic] = []
        rows = []
        g = program.graph
        bodies = {n.id: d.node for n in g.nodes(CALLABLE_KINDS) if (d := program.symbol_def(n)) is not None and d.node is not None}
        spans: dict[str | None, set[tuple[int, int]]] = {}  # per module: the spans of functions that are units of their own
        for nid, body in bodies.items():
            spans.setdefault(g.node(nid).module, set()).add((body.start_byte, body.end_byte))
        units = {m: frozenset(s) for m, s in spans.items()}  # the walkers start below a function's own node
        for n in g.nodes(CALLABLE_KINDS):
            if (body := bodies.get(n.id)) is None:
                continue
            spec = program.spec_for(n)
            sf = program.facts[n.module].file  # type: ignore[index]
            mine = units[n.module]
            cc = cyclomatic(body, spec, sf, mine)
            nesting = max_nesting(body, spec.nesting_types, spec.function_types)
            cog = cognitive(n.name, body, spec, sf, mine)
            own_loc = max(1, n.loc - sum(c.loc for c in g.children(n.id) if c.kind in SCOPES))
            n.attrs["complexity"] = cc
            n.attrs["cognitive_complexity"] = cog
            n.attrs["halstead"] = h = halstead(body, spec, sf, mine)
            n.attrs["mi"] = maintainability(h["volume"], cc, own_loc)
            n.attrs["nesting"] = nesting
            n.attrs["loc"] = n.loc
            n.attrs["param_count"] = len(n.attrs.get("params", []))
            rows.append({"id": n.id, "qualname": n.qualname, "file": n.file, "line": n.start_line, "complexity": cc, "cognitive": cog, "loc": n.loc, "nesting": nesting})
            if cc > th.complexity:
                diags.append(
                    self.diag(
                        "high-complexity",
                        Severity.WARNING,
                        f"`{n.qualname}` has cyclomatic complexity {cc} (threshold {th.complexity})",
                        node=n,
                        suggestion="Split into smaller functions, replace branch ladders with lookup tables or early returns.",
                        complexity=cc,
                    )
                )
            if cog > th.cognitive:
                diags.append(
                    self.diag(
                        "high-cognitive-complexity",
                        Severity.WARNING,
                        f"`{n.qualname}` has cognitive complexity {cog} (threshold {th.cognitive})",
                        node=n,
                        suggestion="Flatten it: return early, pull nested blocks into named functions, split long boolean chains.",
                        cognitive=cog,
                    )
                )
            if n.loc > th.function_loc:
                diags.append(self.diag("long-function", Severity.INFO, f"`{n.qualname}` is {n.loc} lines long (threshold {th.function_loc})", node=n, loc=n.loc))
            if nesting > th.nesting:
                diags.append(self.diag("deep-nesting", Severity.INFO, f"`{n.qualname}` nests {nesting} levels deep (threshold {th.nesting})", node=n, nesting=nesting))
            params = [p for p in n.attrs.get("params", []) if p not in ("self", "cls")]
            if len(params) > th.params:
                diags.append(self.diag("too-many-params", Severity.INFO, f"`{n.qualname}` takes {len(params)} parameters (threshold {th.params})", node=n, params=params))
        rows.sort(key=lambda r: (-r["cognitive"], -r["complexity"]))
        program.metrics["complexity"] = {
            "functions": len(rows),
            "avg": round(sum(r["complexity"] for r in rows) / len(rows), 2) if rows else 0,
            "max": max((r["complexity"] for r in rows), default=0),
            "top": rows[: th.hotspot_top_n],
        }
        return diags
