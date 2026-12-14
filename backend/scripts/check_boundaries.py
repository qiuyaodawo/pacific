"""Static architecture boundary & anti-hack checker for Pacific backend.

Enforces:
1. Clean layered imports (no UI/API/Runtime leaking into domain/core/db/providers).
2. Ban-hacks: no `time.sleep(...)` in async app code, no bare `except:` or `except Exception: pass`.
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[1] / "app"

ALLOWED_DEPS: dict[str, set[str]] = {
    "domain": set(),
    "core": {"domain"},
    "db": {"domain", "core"},
    "ingest": {"domain", "core", "db", "providers"},
    "providers": {"domain", "core", "db"},
    "skills": {"domain", "core"},
    "mcp_server": {"domain", "core", "skills", "providers"},
    "runtimes": {"domain", "core", "skills", "mcp_server", "providers"},
    "api": {"domain", "core", "db", "ingest", "providers", "skills", "mcp_server", "runtimes"},
}


def get_layer(rel_path: Path) -> str | None:
    parts = rel_path.parts
    if not parts:
        return None
    if parts[0] == "main.py":
        return "api"
    return parts[0] if parts[0] in ALLOWED_DEPS else None


def check_file(path: Path) -> list[str]:
    errors: list[str] = []
    rel = path.relative_to(APP_ROOT)
    layer = get_layer(rel)
    if layer is None:
        return errors

    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    allowed = ALLOWED_DEPS[layer] | {layer}

    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("app."):
            target = node.module.split(".")[1]
            if target in ALLOWED_DEPS and target not in allowed:
                errors.append(
                    f"{rel}:{node.lineno}: Forbidden import 'app.{target}' from layer '{layer}'. "
                    f"Allowed layers for '{layer}': {sorted(allowed)}. "
                    f"Depend on Protocols in 'app.core.protocols' or models in 'app.domain' instead."
                )
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("app."):
                    parts = alias.name.split(".")
                    if len(parts) > 1 and parts[1] in ALLOWED_DEPS and parts[1] not in allowed:
                        errors.append(
                            f"{rel}:{node.lineno}: Forbidden import '{alias.name}' from layer '{layer}'."
                        )

        # Ban-hacks: time.sleep in app/
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "sleep"
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "time"
        ):
            errors.append(
                f"{rel}:{node.lineno}: Forbidden 'time.sleep(...)'. Use 'asyncio.sleep(...)' or event-driven waits."
            )

        # Ban-hacks: bare except or silent `except Exception: pass`
        if isinstance(node, ast.ExceptHandler):
            if node.type is None:
                errors.append(
                    f"{rel}:{node.lineno}: Forbidden bare 'except:'. Catch explicit exception types."
                )
            elif (
                isinstance(node.type, ast.Name)
                and node.type.id == "Exception"
                and len(node.body) == 1
                and isinstance(node.body[0], ast.Pass)
            ):
                errors.append(
                    f"{rel}:{node.lineno}: Forbidden silent 'except Exception: pass'. Log or raise explicitly."
                )

    return errors


def main() -> int:
    if not APP_ROOT.exists():
        print(f"App root not found: {APP_ROOT}")
        return 1

    all_errors: list[str] = []
    for py_file in sorted(APP_ROOT.rglob("*.py")):
        all_errors.extend(check_file(py_file))

    if all_errors:
        print("Boundary / anti-hack check FAILED:")
        for err in all_errors:
            print(f"  - {err}")
        return 1

    print("Boundary & anti-hack check PASSED (0 violations).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
