from __future__ import annotations

import ast
from pathlib import Path
from typing import Dict, Iterable, List, Set

IGNORED_DIRS = {".git", "__pycache__", ".venv", "venv", ".pytest_cache", ".mypy_cache", "node_modules"}


def list_repo_files(repo_root: Path) -> List[str]:
    """Return sorted repo-relative POSIX paths, excluding standard ignored directories."""
    root = repo_root.resolve()
    files: List[str] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if any(part in IGNORED_DIRS for part in rel.parts):
            continue
        files.append(rel.as_posix())
    files.sort()
    return files


def _build_module_index(repo_root: Path) -> Dict[str, str]:
    """Map dotted Python module names (supporting both root and src/ layouts) to repo-relative POSIX paths."""
    index: Dict[str, str] = {}
    for rel_str in list_repo_files(repo_root):
        if not rel_str.endswith(".py"):
            continue
        rel = Path(rel_str)
        parts = list(rel.parts)

        # Strip .py suffix or __init__.py
        if parts[-1] == "__init__.py":
            mod_parts = parts[:-1]
        else:
            mod_parts = parts[:-1] + [parts[-1][:-3]]

        if mod_parts:
            index[".".join(mod_parts)] = rel_str
        # Also index without leading 'src/' for src-layout repos
        if len(mod_parts) > 1 and mod_parts[0] == "src":
            index[".".join(mod_parts[1:])] = rel_str
    return index


def _resolve_relative_module(current_file: str, level: int, module: str | None) -> List[str]:
    """Resolve relative import targets to candidate dotted module names."""
    parts = list(Path(current_file).parts)
    # Package directory parts
    pkg_parts = parts[:-1]
    if level > len(pkg_parts):
        return []
    base = pkg_parts[: len(pkg_parts) - (level - 1)]
    if module:
        full = base + module.split(".")
    else:
        full = base
    candidates = [".".join(full)] if full else []
    if len(full) > 1 and full[0] == "src":
        candidates.append(".".join(full[1:]))
    return candidates


def extract_direct_imports(repo_root: Path, rel_file: str) -> Set[str]:
    """Parse a Python file via AST and return 1-hop repo-local imported file paths."""
    root = repo_root.resolve()
    file_path = root / rel_file
    if not file_path.is_file() or file_path.suffix != ".py":
        return set()

    try:
        source = file_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=rel_file)
    except (SyntaxError, UnicodeDecodeError, OSError):
        return set()

    module_index = _build_module_index(root)
    imported_files: Set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                name = alias.name
                # Try exact match and parent package match
                parts = name.split(".")
                for end in range(len(parts), 0, -1):
                    cand = ".".join(parts[:end])
                    if cand in module_index:
                        imported_files.add(module_index[cand])
                        break
        elif isinstance(node, ast.ImportFrom):
            candidates: List[str] = []
            if node.level and node.level > 0:
                base_cands = _resolve_relative_module(rel_file, node.level, node.module)
                candidates.extend(base_cands)
                for base in base_cands:
                    for alias in node.names:
                        if alias.name != "*":
                            candidates.append(f"{base}.{alias.name}" if base else alias.name)
            elif node.module:
                candidates.append(node.module)
                for alias in node.names:
                    if alias.name != "*":
                        candidates.append(f"{node.module}.{alias.name}")

            for cand in candidates:
                if cand in module_index:
                    imported_files.add(module_index[cand])
                else:
                    parts = cand.split(".")
                    for end in range(len(parts) - 1, 0, -1):
                        parent = ".".join(parts[:end])
                        if parent in module_index:
                            imported_files.add(module_index[parent])
                            break

    imported_files.discard(rel_file)
    return imported_files


def expand_one_hop_dependencies(repo_root: Path, seed_files: Iterable[str]) -> List[str]:
    """Expand seed files with their 1-hop Python AST import dependencies."""
    expanded: Set[str] = set()
    for seed in seed_files:
        norm = Path(seed).as_posix().lstrip("./")
        if (repo_root / norm).is_file():
            expanded.add(norm)
            expanded.update(extract_direct_imports(repo_root, norm))
    return sorted(expanded)
