from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "image2ppt"

LAYER_RANK = {
    "types": 0,
    "config": 1,
    "repo": 2,
    "service": 3,
    "runtime": 4,
    "ui": 5,
    "cli": 5,
    "__main__": 5,
    "__init__": 0,
}

REQUIRED_DOCS = [
    "AGENTS.md",
    "ARCHITECTURE.md",
    "docs/index.md",
    "docs/product-specs/image2ppt-toolchain.md",
    "docs/design-docs/pipeline.md",
    "docs/references/harness-engineering.md",
    "docs/RELIABILITY.md",
    "docs/QUALITY_SCORE.md",
    "docs/SECURITY.md",
]


def main() -> int:
    errors: list[str] = []
    errors.extend(check_required_docs())
    errors.extend(check_agents_length())
    errors.extend(check_layers())
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    print("architecture checks passed")
    return 0


def check_required_docs() -> list[str]:
    errors: list[str] = []
    for relative in REQUIRED_DOCS:
        if not (ROOT / relative).exists():
            errors.append(f"missing required repository knowledge file: {relative}")
    return errors


def check_agents_length() -> list[str]:
    path = ROOT / "AGENTS.md"
    if not path.exists():
        return ["missing AGENTS.md"]
    lines = path.read_text(encoding="utf-8").splitlines()
    if len(lines) > 120:
        return [f"AGENTS.md is {len(lines)} lines; keep it under 120 lines"]
    return []


def check_layers() -> list[str]:
    errors: list[str] = []
    for path in SRC.glob("*.py"):
        module = path.stem
        if module not in LAYER_RANK:
            errors.append(f"module {path.relative_to(ROOT)} is missing from LAYER_RANK")
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for imported in image2ppt_imports(tree):
            imported_module = imported.split(".")[0]
            if imported_module not in LAYER_RANK:
                errors.append(
                    f"{path.relative_to(ROOT)} imports image2ppt.{imported}; "
                    f"add {imported_module} to LAYER_RANK or move the import"
                )
                continue
            if LAYER_RANK[imported_module] > LAYER_RANK[module]:
                errors.append(
                    f"{path.relative_to(ROOT)} layer {module} imports higher layer "
                    f"image2ppt.{imported_module}"
                )
    return errors


def image2ppt_imports(tree: ast.AST) -> list[str]:
    imports: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("image2ppt."):
                    imports.append(alias.name.removeprefix("image2ppt."))
        elif isinstance(node, ast.ImportFrom):
            if node.module and node.module.startswith("image2ppt."):
                imports.append(node.module.removeprefix("image2ppt."))
    return imports


if __name__ == "__main__":
    raise SystemExit(main())
