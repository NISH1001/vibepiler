"""JS/TS gaps 5-10 from the evaluation (docs/eval/javascript/RESULTS.md §5): declaration merging, uses in type positions,
`export { X }` lists, catch blocks in inline callbacks, what a package.json declares without importing, complexity of
closures, and TypeScript module augmentation."""

import json

from vibepiler import compile as vcompile

FINDINGS = ("dead-symbol", "unreachable-symbol", "unreachable-module", "unused-export", "test-only")


def compile_files(tmp_path, files: dict[str, str | dict]):
    for rel, content in files.items():
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(content) if isinstance(content, dict) else content)
    return vcompile(str(tmp_path))


def dead_of(res) -> set[str]:
    return {d.node_id.split(":", 1)[1] for d in res.diagnostics if d.code in FINDINGS and d.node_id}


def messages(res, code: str) -> list[str]:
    return [d.message for d in res.diagnostics if d.code == code]


APP = {"package.json": {"name": "app", "private": True}}


# --- 5. declaration merging ------------------------------------------------------------------------------------------
def test_a_merged_interface_and_class_are_one_name(tmp_path):
    res = compile_files(tmp_path, {
        **APP,
        "src/Player.ts": (
            "export default interface Player { hp: number }\n"
            "export default class Player { hp = 1; act() { return this.hp; } }\n"
        ),
        "src/main.ts": "import Player from './Player';\nconst p = new Player();\nconsole.log(p.act());\n",
    })
    assert not {n for n in dead_of(res) if n.startswith("src/Player.ts")}


# --- 6. unused-import: type positions, default values, re-exports ----------------------------------------------------
def test_imports_used_only_in_type_positions_or_default_values_are_used(tmp_path):
    res = compile_files(tmp_path, {
        **APP,
        "src/types.ts": "export type A = 1;\nexport type B = 2;\nexport interface Base { x: number }\nexport type Shape = { y: number };\nexport const PRECISION = 1e-6;\nexport type Item = string;\n",
        "src/main.ts": (
            "import { A, B, Base, Shape, PRECISION, Item } from './types';\n"
            "export function pick<P extends A | B>(p: P): P { return p; }\n"
            "export interface Point extends Base { z: number }\n"
            "export const s = { y: 1 } satisfies Shape;\n"
            "export function near(a: number, threshold = PRECISION) { return a < threshold; }\n"
            "export class Box<T extends Item> { v?: T }\n"
        ),
    })
    assert messages(res, "unused-import") == []


def test_export_as_from_is_not_an_unused_import(tmp_path):
    res = compile_files(tmp_path, {
        "package.json": {"name": "lib", "main": "./index.js"},
        "src/index.ts": "export { a as b } from './a';\n",
        "src/a.ts": "export const a = 1;\n",
    })
    assert messages(res, "unused-import") == []


# --- 7. `export { X }` is not a use of X -----------------------------------------------------------------------------
def test_a_name_only_listed_in_export_braces_is_an_unused_export(tmp_path):
    res = compile_files(tmp_path, {
        **APP,
        "src/dialog.tsx": "const Dialog = () => 1;\nconst DialogFooter = () => 2;\nexport { Dialog, DialogFooter };\n",
        "src/main.ts": "import { Dialog } from './dialog';\nconsole.log(Dialog());\n",
    })
    dead = dead_of(res)
    assert "src/dialog.tsx::DialogFooter" in dead
    assert "src/dialog.tsx::Dialog" not in dead


# --- 8. a swallowed exception inside an inline callback --------------------------------------------------------------
def test_catch_inside_a_jsx_callback_is_checked(tmp_path):
    res = compile_files(tmp_path, {
        **APP,
        "src/main.tsx": (
            "export function Stats() {\n"
            "  return <button onClick={async () => { try { await copy(); } catch {} }}>x</button>;\n"
            "}\n"
            "async function copy() { return 1; }\n"
        ),
    })
    assert any("Stats" in m for m in messages(res, "swallowed-exception"))


# --- 9. dependencies a package.json uses without importing them ------------------------------------------------------
def test_dependencies_used_by_manifest_fields_scripts_and_config_strings(tmp_path):
    res = compile_files(tmp_path, {
        "package.json": {
            "name": "app", "private": True,
            "prettier": "@acme/prettier-config",
            "scripts": {"check": "installed-check -v && json -I -f x.json", "hash": "phaser-asset-pack-hashing out"},
            "dependencies": {"left-pad": "1"},
            "devDependencies": {"@acme/prettier-config": "1", "installed-check": "1", "json": "1", "phaser-asset-pack-hashing": "1", "terser": "1", "unused-thing": "1"},
        },
        "vite.config.ts": "export default { build: { minify: 'terser' } };\n",
        "src/main.ts": "import pad from 'left-pad';\nconsole.log(pad);\n",
    })
    assert messages(res, "unused-dependency") == ["`unused-thing` is declared in package.json but never imported"]


def test_known_peers_and_installed_peer_dependencies_count_as_used(tmp_path):
    res = compile_files(tmp_path, {
        "package.json": {"name": "app", "private": True, "dependencies": {"next": "14", "react": "18", "next-auth": "4", "nodemailer": "6", "@acme/devtools": "1", "redux": "5"}},
        "node_modules/@acme/devtools/package.json": {"name": "@acme/devtools", "peerDependencies": {"redux": "^5"}},
        "src/app/page.tsx": "import { auth } from 'next-auth';\nimport { tools } from '@acme/devtools';\nexport default function Page() { return auth(tools); }\n",
    })
    assert messages(res, "unused-dependency") == []


def test_root_hoisted_dev_deps_virtual_modules_and_docusaurus_aliases_are_declared(tmp_path):
    res = compile_files(tmp_path, {
        "package.json": {"name": "root", "private": True, "workspaces": ["packages/*"], "devDependencies": {"vitest": "1"}},
        "packages/ui/package.json": {"name": "@acme/ui", "private": True, "dependencies": {"left-pad": "1"}},
        "packages/ui/src/main.test.ts": "import { test } from 'vitest';\nimport pad from 'left-pad';\ntest('x', () => pad);\n",
        "packages/ui/src/pwa.ts": "import { registerSW } from 'virtual:pwa-register';\nimport Layout from '@theme/Layout';\nimport x from '@site/src/x';\nexport const go = () => [registerSW, Layout, x];\n",
    })
    assert messages(res, "undeclared-dependency") == []


# --- 10. a closure's complexity is its own --------------------------------------------------------------------------
def test_cyclomatic_complexity_does_not_add_up_closures(tmp_path):
    branches = "\n".join(f"    if (s === {i}) return {i};" for i in range(12))
    res = compile_files(tmp_path, {
        **APP,
        "src/main.ts": f"export const middleware = (fn: unknown) => fn && ((s: number) => {{\n{branches}\n    return fn;\n}});\n",
    })
    node = next(n for n in res.program.graph.nodes() if n.qualname == "middleware")
    assert node.attrs["complexity"] == 13  # the worst function it owns (13), not its own 2 plus the closure's 12 branches


# --- type-level helpers: `*Impl` annotations, module augmentation ------------------------------------------------------
def test_type_annotation_of_a_function_const_and_module_augmentation_are_uses(tmp_path):
    res = compile_files(tmp_path, {
        **APP,
        "src/vanilla.ts": "export interface StoreMutators<S> {}\nexport type Ids = keyof StoreMutators<unknown>;\n",
        "src/devtools.ts": (
            "import type { Ids } from './vanilla';\n"
            "type WithDevtools<S> = S & { devtools: true };\n"
            "declare module './vanilla' {\n  interface StoreMutators<S> { 'devtools': WithDevtools<S> }\n}\n"
            "type DevtoolsImpl = (x: Ids) => number;\n"
            "const devtoolsImpl: DevtoolsImpl = (x) => 1;\n"
            "export const devtools = devtoolsImpl;\n"
        ),
        "src/main.ts": "import { devtools } from './devtools';\nconsole.log(devtools);\n",
    })
    dead = dead_of(res)
    assert {"src/devtools.ts::DevtoolsImpl", "src/devtools.ts::WithDevtools", "src/devtools.ts::StoreMutators", "src/vanilla.ts::StoreMutators"}.isdisjoint(dead), dead


def test_what_still_uses_an_exported_name(tmp_path):
    """`module.exports = X` makes the module X; `(await import(...)).default` reads a member; `@site/` is the docs site."""
    dead = dead_of(compile_files(tmp_path, {
        "package.json": {"name": "app", "private": True, "scripts": {"release": "node scripts/release.js"}},
        "scripts/release.js": "const changelog = require('./changelog');\nchangelog();\n",
        "scripts/changelog.js": "const changelog = () => helper();\nconst helper = () => 1;\nmodule.exports = changelog;\n",
        "src/page.tsx": "export const load = async () => (await import('./wrapper')).default;\n",
        "src/wrapper.tsx": "const Wrapper = () => 1;\nexport default Wrapper;\n",
        "docs/package.json": {"name": "docs", "private": True},
        "docs/src/index.js": "import initialData from '@site/src/initialData';\nexport default { initialData };\n",
        "docs/src/initialData.js": "const initialData = {};\nexport default initialData;\n",
    }))
    assert {"scripts/changelog.js::changelog", "scripts/changelog.js::helper", "src/wrapper.tsx::Wrapper", "docs/src/initialData.js::initialData"}.isdisjoint(dead), dead


def test_docusaurus_theme_components_are_loaded_by_path(tmp_path):
    dead = dead_of(compile_files(tmp_path, {
        "docs/package.json": {"name": "docs", "private": True},
        "docs/docusaurus.config.js": "module.exports = { title: 'x' };\n",
        "docs/src/theme/MDXComponents.js": "import Highlight from '@site/src/components/Highlight';\nexport default { highlight: Highlight };\n",
        "docs/src/components/Highlight.js": "export default function Highlight() { return 1; }\n",
    }))
    assert {"docs/src/theme/MDXComponents.js", "docs/src/components/Highlight.js::Highlight"}.isdisjoint(dead), dead


# --- found by the 0.4.14 eval rerun ----------------------------------------------------------------------------------
def test_a_static_method_call_uses_its_class(tmp_path):
    dead = dead_of(compile_files(tmp_path, {
        **APP,
        "src/store.ts": "export class Store {\n  static get(k: string) { return k; }\n}\n",
        "src/main.ts": "import { Store } from './store';\nconsole.log(Store.get('a'));\n",
        "s.py": "class S:\n    @staticmethod\n    def get(k):\n        return k\n",
        "main.py": "from s import S\nprint(S.get(1))\n",
    }))
    assert {"src/store.ts::Store", "s.py::S"}.isdisjoint(dead), dead


def test_a_namespace_handed_on_or_a_kept_dynamic_import_uses_every_export(tmp_path):
    dead = dead_of(compile_files(tmp_path, {
        **APP,
        "src/schema/relations.ts": "export const usersRelations = 1;\n",
        "src/schema/index.ts": "export { usersRelations } from './relations';\nexport const users = 2;\n",
        "src/db.ts": "import * as schema from './schema/index';\nexport const db = connect({ schema });\ndeclare function connect(x: unknown): unknown;\n",
        "src/chunk.ts": "export const toBase64 = () => 1;\n",
        "src/worker.ts": "export const WorkerUrl = 'x';\n",
        "src/main.ts": (
            "import { db } from './db';\n"
            "let shared: unknown;\n"
            "const load = () => { shared = import('./chunk'); return shared; };\n"
            "const w = async () => (await import(/* webpackChunkName: 'w' */ './worker')).WorkerUrl;\n"
            "console.log(db, load(), w());\n"
        ),
    }))
    assert {"src/schema/relations.ts::usersRelations", "src/schema/index.ts::users", "src/chunk.ts::toBase64", "src/worker.ts::WorkerUrl"}.isdisjoint(dead), dead


def test_an_empty_type_import_uses_the_package(tmp_path):
    res = compile_files(tmp_path, {
        "package.json": {"name": "app", "private": True, "devDependencies": {"@redux-devtools/extension": "3"}},
        "src/main.ts": "import type {} from '@redux-devtools/extension';\nexport const x = 1;\n",
    })
    assert messages(res, "unused-dependency") == []


def test_writing_a_field_of_a_component_is_not_a_use(tmp_path):
    res = compile_files(tmp_path, {
        **APP,
        "src/ui.tsx": "const Item = () => 1;\nItem.displayName = 'Item';\nconst Used = () => 2;\nUsed.displayName = 'Used';\nexport { Item, Used };\n",
        "src/config.ts": "export const config = { debug: false };\n",
        "src/main.ts": "import { Used } from './ui';\nimport { config } from './config';\nconfig.debug = true;\nconsole.log(Used());\n",
    })
    dead = dead_of(res)
    assert "src/ui.tsx::Item" in dead
    assert "src/ui.tsx::Used" not in dead
    assert messages(res, "unused-import") == []  # a write to an imported object uses the import
