from __future__ import annotations

import argparse
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from lifecycle.forwardfuture import (  # type: ignore
        CATALOG_URL,
        CatalogFetchError,
        LifecycleValidationError,
        convert_catalog,
        fetch_catalog,
        validate_lifecycles,
        write_import,
    )
else:
    from .forwardfuture import (
        CATALOG_URL,
        CatalogFetchError,
        LifecycleValidationError,
        convert_catalog,
        fetch_catalog,
        validate_lifecycles,
        write_import,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="omegaclaw lifecycle")
    subcommands = parser.add_subparsers(dest="command", required=True)

    import_parser = subcommands.add_parser(
        "import-loop-library",
        help="Import Forward Future Loop Library entries as OmegaClaw lifecycle definitions.",
    )
    import_parser.add_argument("--catalog", default=CATALOG_URL, help="Catalog URL or local JSON path.")
    import_parser.add_argument(
        "--out",
        default="lifecycles/imported/forwardfuture",
        help="Output directory for lifecycle YAML files.",
    )
    import_parser.add_argument("--format", default="yaml", choices=["yaml"], help="Output format.")
    import_parser.add_argument(
        "--include-source-prompt",
        dest="include_source_prompt",
        action="store_true",
        default=True,
        help="Preserve source prompts in lifecycle YAML.",
    )
    import_parser.add_argument(
        "--exclude-source-prompt",
        dest="include_source_prompt",
        action="store_false",
        help="Omit source prompts from lifecycle YAML.",
    )
    import_parser.add_argument(
        "--generate-index",
        dest="generate_index",
        action="store_true",
        default=True,
        help="Generate index.yaml.",
    )
    import_parser.add_argument(
        "--no-generate-index",
        dest="generate_index",
        action="store_false",
        help="Do not generate index.yaml.",
    )
    import_parser.add_argument("--dry-run", action="store_true", help="Fetch, convert, and optionally validate without writing files.")
    import_parser.add_argument("--validate", action="store_true", help="Validate converted lifecycle definitions.")
    import_parser.set_defaults(func=run_import_loop_library)
    return parser


def run_import_loop_library(args: argparse.Namespace) -> int:
    try:
        catalog = fetch_catalog(args.catalog)
        lifecycles, index = convert_catalog(
            catalog,
            catalog_url=str(catalog.get("catalogUrl") or args.catalog),
            include_source_prompt=args.include_source_prompt,
        )
    except (CatalogFetchError, LifecycleValidationError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    name = catalog.get("name") or "Loop Library"
    schema_version = catalog.get("schemaVersion", "")
    loop_count = catalog.get("loopCount", len(catalog.get("loops") or []))
    updated = catalog.get("updated", "")
    print(f"Fetched catalog: {name} schemaVersion={schema_version} loopCount={loop_count} updated={updated}")
    print(f"Converted: {len(lifecycles)} lifecycle definitions")

    if args.validate:
        passed, errors = validate_lifecycles(lifecycles)
        if errors:
            print(f"Validated: {passed} passed, {len(errors)} failed")
            for error in errors:
                print(f"Validation error: {error}", file=sys.stderr)
            return 1
        print(f"Validated: {passed} passed, 0 failed")

    out_dir = Path(args.out)
    index_path = out_dir / "index.yaml"
    if args.dry_run:
        if args.generate_index:
            print(f"Generated index: {index_path}")
        print("No actions executed: dry-run mode")
        return 0

    write_import(lifecycles, index, out_dir, generate_index=args.generate_index)
    print(f"Wrote: {len(lifecycles)} lifecycle definitions to {out_dir}")
    if args.generate_index:
        print(f"Generated index: {index_path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

