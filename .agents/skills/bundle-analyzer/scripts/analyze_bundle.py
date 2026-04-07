#!/usr/bin/env python3
"""
Parse .next/diagnostics/analyze/data/analyze.data and report large modules.

Usage:
  python3 analyze_bundle.py [--threshold KB] [--top N] [--dir PATH]

Options:
  --threshold KB   Report modules larger than KB kilobytes (default: 100)
  --top N          Show top N modules (default: 20)
  --dir PATH       Path to .next/diagnostics/analyze/data/ (default: auto-detect)
"""

import json
import sys
import argparse
from collections import defaultdict
from pathlib import Path


def parse_binary_json(path: Path) -> dict:
    """Parse a Next.js .data file (4-byte header + JSON body)."""
    with open(path, "rb") as f:
        content = f.read()

    # Skip 4-byte binary header; find JSON boundaries
    start = 4
    depth = 0
    in_string = False
    escape_next = False
    json_end = -1

    for i in range(start, len(content)):
        b = content[i : i + 1]
        if escape_next:
            escape_next = False
            continue
        if b == b"\\" and in_string:
            escape_next = True
            continue
        if b == b'"':
            in_string = not in_string
            continue
        if not in_string:
            if b == b"{":
                depth += 1
            elif b == b"}":
                depth -= 1
                if depth == 0:
                    json_end = i + 1
                    break

    if json_end == -1:
        raise ValueError(f"Could not find JSON end in {path}")

    return json.loads(content[start:json_end].decode("utf-8", errors="replace"))


def find_data_dir() -> Path:
    """Auto-detect the analyze data directory."""
    candidates = [
        Path(".next/diagnostics/analyze/data"),
        Path("../.next/diagnostics/analyze/data"),
    ]
    for c in candidates:
        if c.exists():
            return c
    raise FileNotFoundError(
        "Could not find .next/diagnostics/analyze/data/. "
        "Run 'pnpm next experimental-analyze --output' first."
    )


def build_path_map(sources: list) -> dict:
    """Build a flat map of source_index -> full path string.

    Each source entry has a 'path' that may end with '/' (directory),
    and a 'parent_source_index' pointing to its container. Paths are
    joined by walking up the parent chain and concatenating in reverse.
    """
    path_map = {}

    def resolve(idx: int, visited: set) -> str:
        if idx in path_map:
            return path_map[idx]
        if idx is None or idx in visited or idx >= len(sources):
            return ""
        visited.add(idx)
        s = sources[idx]
        own = s.get("path", "")
        parent_idx = s.get("parent_source_index")
        parent = resolve(parent_idx, visited) if parent_idx is not None else ""
        result = parent + own
        path_map[idx] = result
        return result

    for i in range(len(sources)):
        resolve(i, set())
    return path_map


def classify_module(full_path: str) -> str:
    """Return a human-readable category for a module path."""
    if "node_modules" in full_path:
        # Extract package name
        parts = full_path.split("node_modules/")[-1].split("/")
        # Handle scoped packages (@org/pkg)
        if parts[0].startswith("@") and len(parts) > 1:
            return f"npm:{parts[0]}/{parts[1]}"
        return f"npm:{parts[0]}"
    if full_path.startswith("[project]/src"):
        return "app-code"
    if full_path.startswith("[project]/"):
        return "project"
    return "internal"


def suggest_fix(full_path: str, size_kb: float) -> str:
    """Return an improvement suggestion based on module characteristics."""
    path_lower = full_path.lower()

    # Icon libraries
    if any(x in path_lower for x in ["lucide", "heroicons", "@mui/icons", "react-icons"]):
        return (
            "Icon library: use named imports only or add to `optimizePackageImports` "
            "in next.config to enable tree-shaking."
        )

    # Moment.js
    if "moment" in path_lower and "node_modules" in full_path:
        return "Replace moment.js with date-fns or dayjs (much smaller)."

    # Lodash
    if "lodash" in path_lower:
        return (
            "Import individual lodash functions (`import debounce from 'lodash/debounce'`) "
            "or switch to lodash-es for proper tree-shaking."
        )

    # Large chart/viz libraries on client
    if any(x in path_lower for x in ["chart.js", "recharts", "d3", "echarts", "victory"]):
        return (
            "Charting library is large. Consider dynamic import with `next/dynamic` "
            "and `ssr: false` to lazy-load it only when needed."
        )

    # Syntax highlighting
    if any(x in path_lower for x in ["prism", "highlight.js", "shiki"]):
        return (
            "Syntax highlighter: move to a Server Component so it never ships to the client, "
            "or use dynamic import with `ssr: false`."
        )

    # Markdown parsers
    if any(x in path_lower for x in ["remark", "rehype", "marked", "markdown"]):
        return (
            "Markdown parser: process on the server (Server Component) instead of the client."
        )

    # polyfills
    if "polyfill" in path_lower:
        return (
            "Polyfill bundle is large. Review `browsersList` targets — modern targets "
            "need fewer polyfills."
        )

    # Generic large module
    if size_kb > 200:
        return (
            "Very large module. Check if it can be: (1) moved to a Server Component, "
            "(2) lazy-loaded with `next/dynamic`, or (3) replaced with a lighter alternative."
        )
    if size_kb > 100:
        return (
            "Large module. Consider tree-shaking, `optimizePackageImports`, "
            "or `next/dynamic` lazy loading."
        )
    return ""


def main():
    parser = argparse.ArgumentParser(description="Analyze Next.js bundle sizes")
    parser.add_argument("--threshold", type=float, default=100, help="Min size in KB to report")
    parser.add_argument("--top", type=int, default=20, help="Show top N modules")
    parser.add_argument("--dir", type=str, default=None, help="Path to analyze data dir")
    args = parser.parse_args()

    data_dir = Path(args.dir) if args.dir else find_data_dir()
    analyze_path = data_dir / "analyze.data"

    if not analyze_path.exists():
        print(f"ERROR: {analyze_path} not found. Run 'pnpm next experimental-analyze --output'.")
        sys.exit(1)

    print(f"Parsing {analyze_path} ...")
    data = parse_binary_json(analyze_path)

    sources = data.get("sources", [])
    chunk_parts = data.get("chunk_parts", [])
    output_files = data.get("output_files", [])

    # Aggregate size per source_index
    source_sizes: dict[int, int] = defaultdict(int)
    source_compressed: dict[int, int] = defaultdict(int)
    for cp in chunk_parts:
        idx = cp["source_index"]
        source_sizes[idx] += cp.get("size", 0)
        source_compressed[idx] += cp.get("compressed_size", 0)

    path_map = build_path_map(sources)

    # Build report rows
    threshold_bytes = args.threshold * 1024
    rows = [
        (idx, size, source_compressed[idx], path_map.get(idx, f"<unknown:{idx}>"))
        for idx, size in source_sizes.items()
        if size >= threshold_bytes
    ]
    rows.sort(key=lambda x: x[1], reverse=True)
    rows = rows[: args.top]

    total_size = sum(source_sizes.values())
    total_compressed = sum(source_compressed.values())

    print()
    print("=" * 70)
    print("NEXT.JS BUNDLE ANALYSIS REPORT")
    print("=" * 70)
    print(f"Total bundle size : {total_size / 1024:.1f} KB ({total_size / 1024 / 1024:.2f} MB)")
    print(f"Total compressed  : {total_compressed / 1024:.1f} KB")
    print(f"Sources analyzed  : {len(sources)}")
    print(f"Chunk parts       : {len(chunk_parts)}")
    print(f"Output files      : {len(output_files)}")
    print()

    if not rows:
        print(f"No modules larger than {args.threshold} KB found. Bundle looks healthy!")
        return

    print(f"LARGE MODULES (>= {args.threshold} KB)  [{len(rows)} found]")
    print("-" * 70)

    for rank, (idx, size, compressed, path) in enumerate(rows, 1):
        size_kb = size / 1024
        compressed_kb = compressed / 1024
        category = classify_module(path)
        suggestion = suggest_fix(path, size_kb)

        print(f"\n#{rank}  {size_kb:>8.1f} KB  (gzip ~{compressed_kb:.1f} KB)  [{category}]")
        # Show the most useful part of the path
        display_path = path
        if len(display_path) > 80:
            display_path = "..." + display_path[-77:]
        print(f"    {display_path}")
        if suggestion:
            print(f"    => {suggestion}")

    print()
    print("=" * 70)
    print("SUMMARY OF FINDINGS")
    print("=" * 70)

    # Categorize
    npm_modules = [(idx, s, c, p) for idx, s, c, p in rows if "node_modules" in p]
    app_modules = [(idx, s, c, p) for idx, s, c, p in rows if "node_modules" not in p]

    if npm_modules:
        npm_total = sum(s for _, s, _, _ in npm_modules)
        print(f"\nLarge npm packages ({len(npm_modules)} packages, {npm_total/1024:.0f} KB total):")
        for _, size, _, path in npm_modules:
            pkg = classify_module(path).replace("npm:", "")
            print(f"  - {pkg}: {size/1024:.1f} KB")

    if app_modules:
        print(f"\nLarge app code ({len(app_modules)} modules):")
        for _, size, _, path in app_modules:
            short = path.split("[project]/")[-1] if "[project]/" in path else path
            print(f"  - {short}: {size/1024:.1f} KB")

    print()
    print("GENERAL RECOMMENDATIONS")
    print("-" * 70)
    print("1. Move heavy computation to Server Components (no client JS shipped).")
    print("2. Use `next/dynamic` with `ssr: false` for client-only heavy libraries.")
    print("3. Add large icon/utility libs to `optimizePackageImports` in next.config.")
    print("4. Check `serverExternalPackages` for server-side packages that don't need bundling.")
    print()


if __name__ == "__main__":
    main()
