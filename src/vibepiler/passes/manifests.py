"""Read declared dependencies from project manifests (pyproject.toml, requirements*.txt, package.json)."""

from __future__ import annotations

import json
import posixpath
import re
import sys
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

# python import name -> distribution name, for the common mismatches
PY_IMPORT_TO_DIST: dict[str, str] = {
    "PIL": "pillow", "yaml": "pyyaml", "sklearn": "scikit-learn", "cv2": "opencv-python", "bs4": "beautifulsoup4", "umap": "umap-learn",
    "dotenv": "python-dotenv", "jwt": "pyjwt", "attr": "attrs", "dateutil": "python-dateutil", "google": "google",
    "Crypto": "pycryptodome", "OpenSSL": "pyopenssl", "psycopg2": "psycopg2-binary", "MySQLdb": "mysqlclient",
    "serial": "pyserial", "usb": "pyusb", "gi": "pygobject", "wx": "wxpython", "sqlalchemy": "sqlalchemy",
    "git": "gitpython", "magic": "python-magic", "docx": "python-docx", "pptx": "python-pptx", "fitz": "pymupdf",
    "ldap": "python-ldap", "socks": "pysocks", "zmq": "pyzmq", "kafka": "kafka-python", "telegram": "python-telegram-bot",
    "discord": "discord.py", "markdown": "markdown", "nacl": "pynacl", "lxml": "lxml", "Levenshtein": "python-levenshtein",
    "multipart": "python-multipart", "jose": "python-jose", "slugify": "python-slugify", "snappy": "python-snappy",
    "websocket": "websocket-client", "sentry_sdk": "sentry-sdk", "pkg_resources": "setuptools", "setuptools": "setuptools",
    "streamlit": "streamlit", "anthropic": "anthropic", "openai": "openai", "langchain_core": "langchain-core",
    "langchain_openai": "langchain-openai", "langchain_community": "langchain-community", "langchain_anthropic": "langchain-anthropic",
    "pydantic_settings": "pydantic-settings", "typing_extensions": "typing-extensions", "jinja2": "jinja2", "flask_cors": "flask-cors",
    "flask_sqlalchemy": "flask-sqlalchemy", "flask_login": "flask-login", "flask_migrate": "flask-migrate", "rest_framework": "djangorestframework",
    "corsheaders": "django-cors-headers", "decouple": "python-decouple", "ruamel": "ruamel.yaml", "tree_sitter_language_pack": "tree-sitter-language-pack",
    "tree_sitter": "tree-sitter", "pytest_asyncio": "pytest-asyncio", "pytest_cov": "pytest-cov", "mcp": "mcp", "chromadb": "chromadb",
    "sentence_transformers": "sentence-transformers", "huggingface_hub": "huggingface-hub", "faiss": "faiss-cpu", "tiktoken": "tiktoken",
    "playwright": "playwright", "bson": "pymongo", "pymongo": "pymongo", "redis": "redis", "boto3": "boto3", "botocore": "botocore",
}

# packages that are legitimately declared without ever being imported (tools, plugins, servers)
PY_TOOL_PACKAGES = {
    "pytest", "pytest-cov", "pytest-asyncio", "pytest-mock", "pytest-xdist", "black", "ruff", "flake8", "mypy", "isort", "pylint", "pre-commit",
    "coverage", "tox", "nox", "pip", "setuptools", "wheel", "build", "twine", "hatch", "hatchling", "poetry", "uvicorn", "gunicorn", "hypercorn",
    "daphne", "ipython", "jupyter", "jupyterlab", "notebook", "ipykernel", "sphinx", "mkdocs", "mkdocs-material", "pyright", "bandit",
    "safety", "pip-tools", "pip-audit", "watchdog", "watchfiles", "python-lsp-server", "debugpy", "pdbpp", "celery", "flower",
    "uvloop", "httptools", "psycopg2-binary", "psycopg", "mysqlclient", "pymysql", "asyncpg", "aiosqlite", "python-multipart",
    "email-validator", "cryptography", "bcrypt", "passlib", "certifi", "charset-normalizer", "idna", "urllib3", "pytest-django",
    "django-extensions", "whitenoise", "alembic", "sqlalchemy-utils", "greenlet", "ruff-lsp", "pyinstaller", "nuitka", "cython",
    "numpy" if False else "", "pywin32", "colorama", "tqdm" if False else "", "typing-extensions", "importlib-metadata", "setuptools-scm",
    "pydantic-core", "pywin32-ctypes", "mkdocstrings", "mkdocstrings-python", "pytest-timeout", "pytest-benchmark", "pytest-sugar",
    "pytest-env", "pytest-randomly", "pytest-rerunfailures", "pytest-html", "pytest-watch", "locust", "pyinstrument", "scalene",
    "memray", "py-spy", "line-profiler", "snakeviz", "types-requests", "types-pyyaml", "types-setuptools", "pyupgrade", "autoflake",
    "autopep8", "yapf", "pydocstyle", "interrogate", "vulture", "radon", "xenon", "commitizen", "bump2version", "bumpver",
    "python-semantic-release", "ipywidgets", "nbconvert", "nbformat", "papermill", "docker", "docker-compose", "ansible", "fabric",
    "invoke", "pre-commit-hooks", "detect-secrets", "gitlint", "codespell", "vibepiler",
}
PY_TOOL_PACKAGES.discard("")

JS_TOOL_PACKAGES_PREFIXES = ("@types/", "eslint", "prettier", "typescript", "vite", "vitest", "jest", "@vitejs/", "@testing-library/", "babel", "@babel/",
                             "webpack", "rollup", "esbuild", "tsx", "ts-node", "nodemon", "husky", "lint-staged", "tailwindcss", "postcss", "autoprefixer",
                             "@tailwindcss/", "turbo", "concurrently", "cross-env", "rimraf", "dotenv-cli", "@playwright/", "playwright", "cypress",
                             "storybook", "@storybook/", "@eslint/", "eslint-", "@typescript-eslint/", "tsup", "tsc-alias", "serve", "http-server",
                             "npm-run-all", "wrangler", "vercel", "netlify-cli", "drizzle-kit", "prisma", "@prisma/", "supabase", "@next/",
                             "sharp", "@swc/", "swc", "biome", "@biomejs/", "oxlint", "knip", "madge", "depcheck", "release-it", "semantic-release",
                             "@commitlint/", "commitlint", "pnpm", "yarn", "npm", "bun-types", "@cloudflare/", "miniflare", "electron-builder",
                             "@electron-forge/", "ts-jest", "@jest/", "jsdom", "happy-dom", "msw", "sass", "less", "stylus", "@sveltejs/",
                             "svelte-check", "vue-tsc", "@vue/", "nuxt", "@nuxt/", "astro", "@astrojs/", "expo", "@expo/", "metro", "react-scripts",
                             "@craco/", "craco", "patch-package", "postinstall-postinstall", "shx", "ncp", "copyfiles", "mkdirp", "wait-on", "open-cli")
JS_IMPLICIT_PACKAGES = {"react-dom", "next", "typescript", "@types/node", "@types/react", "@types/react-dom", "tslib", "prop-types"}
# peer dependencies of common packages, for when node_modules is not there to say: declared for the package, never imported
JS_KNOWN_PEERS: dict[str, tuple[str, ...]] = {
    "next": ("react", "react-dom"), "react-dom": ("react",), "next-auth": ("nodemailer",), "@auth/core": ("nodemailer",),
    "@redux-devtools/extension": ("redux",), "react-redux": ("redux", "react"), "@reduxjs/toolkit": ("redux",),
    "redux-thunk": ("redux",), "redux-saga": ("redux",), "@tanstack/react-query": ("react",), "styled-components": ("react", "react-dom"),
    "@emotion/styled": ("@emotion/react",), "@mui/material": ("@emotion/react", "@emotion/styled"), "react-native": ("react",),
    "expo": ("react", "react-native"), "@apollo/client": ("graphql",), "graphql-tag": ("graphql",), "typeorm": ("reflect-metadata",),
    "@nestjs/core": ("reflect-metadata", "rxjs"), "@nestjs/common": ("reflect-metadata", "rxjs"), "@angular/core": ("rxjs", "zone.js"),
    "eslint-plugin-prettier": ("prettier",), "ts-jest": ("jest",), "pg-promise": ("pg",), "knex": ("pg",), "drizzle-orm": ("pg",),
}
# specifiers a bundler or framework resolves itself: Vite virtual modules, Docusaurus aliases, runtime-provided modules
JS_ALIAS_PREFIXES = ("virtual:", "@site/", "@theme/", "@theme-original/", "@theme-init/", "@generated/", "~icons/", "astro:", "bun:", "cloudflare:")

NODE_BUILTINS = {
    "assert", "async_hooks", "buffer", "child_process", "cluster", "console", "constants", "crypto", "dgram", "diagnostics_channel", "dns",
    "domain", "events", "fs", "http", "http2", "https", "inspector", "module", "net", "os", "path", "perf_hooks", "process", "punycode",
    "querystring", "readline", "repl", "stream", "string_decoder", "sys", "timers", "tls", "trace_events", "tty", "url", "util", "v8", "vm",
    "wasi", "worker_threads", "zlib", "test",
}


@dataclass
class Manifest:
    file: str
    language: str  # "python" | "javascript"
    dir: str = ""  # the folder it governs, relative to the project root ("" = the root)
    dependencies: dict[str, str] = field(default_factory=dict)  # normalized name -> raw spec
    dev_dependencies: dict[str, str] = field(default_factory=dict)
    implied: set[str] = field(default_factory=set)  # declared names it uses without an import: tools, configs, peers


def normalize_py(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def same_py_package(dist: str, imported: str) -> bool:
    """Is distribution `dist` the one imported as `imported` (both normalized)? Separators aside, and the usual
    affixes dropped: markdown-it-py -> markdown_it, python-dateutil -> dateutil, py-cpuinfo -> cpuinfo."""
    key = imported.replace("-", "")
    names = {dist, dist.removesuffix("-py"), dist.removesuffix("-python"), dist.removeprefix("python-"), dist.removeprefix("py-")}
    return any(n.replace("-", "") == key for n in names)


def _py_req_name(spec: str) -> str | None:
    spec = spec.strip()
    if not spec or spec.startswith(("#", "-", "git+", "http://", "https://")):
        return None
    m = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)", spec)
    return normalize_py(m.group(1)) if m else None



# PEP 723 inline script metadata: the reference regex from the spec
SCRIPT_BLOCK = re.compile(r"(?m)^# /// (?P<type>[a-zA-Z0-9-]+)$\s(?P<content>(^#(| .*)$\s)+)^# ///$")


def script_dependencies(text: str) -> set[str]:
    """The dependencies a standalone script declares in its own `# /// script` block (PEP 723), normalized."""
    for m in SCRIPT_BLOCK.finditer(text):
        if m.group("type") != "script":
            continue
        body = "".join(line[2:] if line.startswith("# ") else line[1:] for line in m.group("content").splitlines(keepends=True))
        try:
            specs = tomllib.loads(body).get("dependencies", []) or []
        except tomllib.TOMLDecodeError:
            return set()
        return {n for spec in specs if isinstance(spec, str) and (n := _py_req_name(spec))}
    return set()

def _read_pyproject(root: Path) -> Manifest | None:
    pyproject = root / "pyproject.toml"
    if not pyproject.is_file():
        return None
    try:
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, OSError):
        data = {}
    m = Manifest(file="pyproject.toml", language="python")
    proj = data.get("project", {})
    for spec in proj.get("dependencies", []) or []:
        if n := _py_req_name(spec):
            m.dependencies[n] = spec
    optional = [spec for specs in (proj.get("optional-dependencies", {}) or {}).values() for spec in specs]
    groups = [spec for specs in (data.get("dependency-groups", {}) or {}).values() for spec in specs if isinstance(spec, str)]
    for spec in optional + groups:
        if n := _py_req_name(spec):
            m.dev_dependencies[n] = spec
    poetry = data.get("tool", {}).get("poetry", {})
    for name, spec in (poetry.get("dependencies", {}) or {}).items():
        if name.lower() != "python":
            m.dependencies[normalize_py(name)] = str(spec)
    for group in (poetry.get("group", {}) or {}).values():
        for name in group.get("dependencies", {}) or {}:
            m.dev_dependencies[normalize_py(name)] = ""
    for name in poetry.get("dev-dependencies", {}) or {}:
        m.dev_dependencies[normalize_py(name)] = ""
    return m if m.dependencies or m.dev_dependencies else None


# pip-compile and `uv pip compile` output: a lock file pinning the whole transitive closure, not what the project declares
LOCK_MARKERS = re.compile(r"(?m)^#.*\b(autogenerated by pip-compile|uv pip compile)\b|^\s+# via\b")


def _read_requirements(root: Path) -> list[Manifest]:
    files = sorted(root.glob("*requirements*.txt")) + (sorted((root / "requirements").glob("*.txt")) if (root / "requirements").is_dir() else [])
    out = []
    for req in files:
        m = Manifest(file=req.relative_to(root).as_posix(), language="python")
        dev = "dev" in req.name or "test" in req.name
        text = req.read_text(encoding="utf-8", errors="replace")
        if LOCK_MARKERS.search(text):
            continue
        for line in text.splitlines():
            if n := _py_req_name(line.split("#")[0]):
                (m.dev_dependencies if dev else m.dependencies)[n] = line.strip()
        if m.dependencies or m.dev_dependencies:
            out.append(m)
    return out


_DEPENDENCY_FIELDS = ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies", "name", "version", "description")
_CONFIG_STRING = re.compile(r"""["'`](@?[\w.-]+(?:/[\w.-]+)*)["'`]""")
_WORD = re.compile(r"[@\w./:-]+")
_TOOL_CONFIG = re.compile(r"\.config\.|^\..*rc")  # vite.config.ts, .eslintrc.json, .babelrc: a tool's settings


def _text(path: Path) -> str:
    """A file's text, "" when it cannot be read (it is only searched for names)."""
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _peers(folder: Path, root: Path, name: str) -> tuple[str, ...]:
    """What `name` needs installed beside it: its installed package.json says, else a table of common ones."""
    for base in dict.fromkeys((folder, root)):
        if text := _text(base / "node_modules" / name / "package.json"):
            try:
                data = json.loads(text)
            except ValueError:
                return ()  # a broken install says nothing
            return tuple(data.get("peerDependencies", {}) or {}) if isinstance(data, dict) else ()
    return JS_KNOWN_PEERS.get(name, ())


def _mentions(data: dict, folder: Path) -> set[str]:
    """Words in package.json beyond its dependency lists (fields, script commands), and strings in tool configs."""
    words = {w for key, value in data.items() if key not in _DEPENDENCY_FIELDS for w in _WORD.findall(json.dumps(value))}
    return words | {w for f in folder.iterdir() if _TOOL_CONFIG.search(f.name) and f.is_file() for w in _CONFIG_STRING.findall(_text(f))}


def _implied(data: dict, folder: Path, root: Path, declared: set[str]) -> set[str]:
    """Declared packages the project uses without importing them: named by a package.json field (`"prettier":
    "@acme/prettier-config"`), run as a command by a script (`installed-check -v`), named by a string in a tool config
    (`minify: 'terser'`), or a peer dependency of another declared package."""
    mentioned = _mentions(data, folder)
    named = {n for n in declared if n in mentioned or any(w.startswith(n + "/") for w in mentioned)}
    return (named | {p for n in declared for p in _peers(folder, root, n)}) & declared


def _read_package_json(root: Path, project_root: Path) -> Manifest | None:
    pkg = root / "package.json"
    if not pkg.is_file():
        return None
    try:
        data = json.loads(pkg.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    m = Manifest(file="package.json", language="javascript")
    for name, spec in (data.get("dependencies", {}) or {}).items():
        m.dependencies[name] = str(spec)
    for key in ("devDependencies", "peerDependencies", "optionalDependencies"):
        for name, spec in (data.get(key, {}) or {}).items():
            m.dev_dependencies[name] = str(spec)
    m.implied = _implied(data, root, project_root, set(m.dependencies) | set(m.dev_dependencies))
    return m if m.dependencies or m.dev_dependencies else None


def read_manifests(root: Path, dirs: Iterable[str] = ("",)) -> list[Manifest]:
    """Every dependency manifest in the given folders: pyproject (PEP 621 and poetry), requirements files, package.json.
    A monorepo keeps one per package (frontend/package.json beside the root pyproject.toml); each governs its own folder."""
    out: list[Manifest] = []
    for d in sorted(set(dirs)):
        folder = root / d if d else root
        if not folder.is_dir():
            continue
        for m in (_read_pyproject(folder), *_read_requirements(folder), _read_package_json(folder, root)):
            if m is not None:
                m.dir, m.file = d, posixpath.join(d, m.file) if d else m.file
                out.append(m)
    return out


def governing(manifests: list[Manifest], language: str, rel: str) -> list[Manifest]:
    """The manifests that govern a file: those of its language in the nearest folder above it that has any."""
    mine = [m for m in manifests if m.language == language]
    d = posixpath.dirname(rel)
    while True:
        here = [m for m in mine if m.dir == d]
        if here or d == "":
            return here
        d = posixpath.dirname(d)


def is_py_stdlib(name: str) -> bool:
    return name in sys.stdlib_module_names or name in {"__future__", "__main__"}


def is_js_alias(spec: str) -> bool:
    """A specifier no package provides: a Vite virtual module, a Docusaurus alias, a runtime's own module."""
    return spec.startswith(JS_ALIAS_PREFIXES)


def js_package_for_specifier(spec: str) -> str | None:
    if spec.startswith((".", "/", "~", "@/", "#")) or is_js_alias(spec):
        return None
    if spec.startswith("node:"):
        return None
    parts = spec.split("/")
    name = "/".join(parts[:2]) if spec.startswith("@") else parts[0]
    if name in NODE_BUILTINS:
        return None
    return name


def is_js_tool_package(name: str) -> bool:
    return name.startswith(JS_TOOL_PACKAGES_PREFIXES) or name in JS_IMPLICIT_PACKAGES
