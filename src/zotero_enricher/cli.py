from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from . import __version__
from .audit import audit_items
from .client import ZoteroLocalClient
from .errors import ZoteroEnricherError
from .models import ItemRecord
from .reporting import (
    write_audit_json,
    write_findings_csv,
    write_inventory_json,
    write_markdown_report,
)
from .runlog import append_daily_journal, create_run_id, write_manifest


def _root_from_args(value: str) -> Path:
    return Path(value).expanduser().resolve()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="zotero-enricher",
        description="Auditoria rastreável de coleções do Zotero.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--base-url", default="http://127.0.0.1:23119/api")
    parser.add_argument("--user-id", default="0")
    parser.add_argument("--timeout", type=float, default=15.0)
    parser.add_argument("--project-root", default=".", help="Raiz do projeto LLM Wiki.")

    subparsers = parser.add_subparsers(dest="command", required=True)

    status = subparsers.add_parser("status", help="Testa a API local do Zotero.")
    status.add_argument("--json", action="store_true", dest="as_json")

    collections = subparsers.add_parser("collections", help="Lista coleções disponíveis.")
    collections.add_argument("--json", action="store_true", dest="as_json")

    audit = subparsers.add_parser("audit", help="Audita uma coleção sem alterar o Zotero.")
    selector = audit.add_mutually_exclusive_group(required=True)
    selector.add_argument("--collection-key")
    selector.add_argument("--collection-name")
    audit.add_argument("--include-subcollections", action="store_true")
    audit.add_argument("--skip-attachments", action="store_true")
    audit.add_argument("--output-dir", default="outputs")
    audit.add_argument("--run-id")

    sample = subparsers.add_parser("sample-audit", help="Executa auditoria sobre fixture local.")
    sample.add_argument("--fixture", default="tests/fixtures/sample_items.json")
    sample.add_argument("--output-dir", default="outputs/sample")
    sample.add_argument("--run-id", default="RUN-SAMPLE-001")
    return parser


def make_client(args: argparse.Namespace) -> ZoteroLocalClient:
    return ZoteroLocalClient(base_url=args.base_url, user_id=args.user_id, timeout=args.timeout)


def command_status(args: argparse.Namespace) -> int:
    payload = make_client(args).status()
    if args.as_json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print("API local acessível.")
        print(f"Base URL: {payload['base_url']}")
        print(f"API version: {payload.get('api_version') or 'não informada'}")
        print(f"Schema version: {payload.get('schema_version') or 'nao informada'}")
        print(f"Library version: {payload.get('library_version') or 'nao informada'}")
        print(f"Probe: {payload.get('probe_url')}")
    return 0


def command_collections(args: argparse.Namespace) -> int:
    collections = make_client(args).list_collections()
    if args.as_json:
        print(
            json.dumps(
                [
                    {
                        "key": item.key,
                        "name": item.name,
                        "parent_collection": item.parent_collection,
                        "version": item.version,
                    }
                    for item in collections
                ],
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        if not collections:
            print("Nenhuma coleção encontrada.")
        for item in collections:
            parent = item.parent_collection or "-"
            print(f"{item.key}\t{item.name}\tparent={parent}")
    return 0


def _write_outputs(
    *,
    root: Path,
    output_dir: Path,
    run_id: str,
    collection_name: str,
    collection_key: str,
    include_subcollections: bool,
    items: list[ItemRecord],
) -> list[Path]:
    audits = audit_items(items)
    output_dir.mkdir(parents=True, exist_ok=True)
    inventory_path = output_dir / f"{run_id}-inventory.json"
    audit_json_path = output_dir / f"{run_id}-audit.json"
    findings_path = output_dir / f"{run_id}-findings.csv"
    report_path = output_dir / f"{run_id}-report.md"

    write_inventory_json(inventory_path, items)
    write_audit_json(audit_json_path, audits)
    write_findings_csv(findings_path, audits)
    write_markdown_report(
        report_path,
        run_id=run_id,
        collection_name=collection_name,
        collection_key=collection_key,
        items=items,
        audits=audits,
        include_subcollections=include_subcollections,
    )

    findings_count = sum(len(audit.findings) for audit in audits)
    manifest_path = root / "journal" / "runs" / f"{run_id}.yaml"
    write_manifest(
        manifest_path,
        [
            ("run_id", run_id),
            ("timestamp", datetime.now().astimezone().isoformat()),
            ("mode", "audit"),
            ("collection_name", collection_name),
            ("collection_key", collection_key),
            ("include_subcollections", include_subcollections),
            ("item_count", len(items)),
            ("finding_count", findings_count),
            ("status", "completed"),
            ("inventory", inventory_path.relative_to(root) if inventory_path.is_relative_to(root) else inventory_path),
            ("audit_json", audit_json_path.relative_to(root) if audit_json_path.is_relative_to(root) else audit_json_path),
            ("findings_csv", findings_path.relative_to(root) if findings_path.is_relative_to(root) else findings_path),
            ("report", report_path.relative_to(root) if report_path.is_relative_to(root) else report_path),
        ],
    )
    outputs = [inventory_path, audit_json_path, findings_path, report_path, manifest_path]
    append_daily_journal(
        root,
        run_id=run_id,
        summary=(
            f"Auditoria concluída para `{collection_name}`: {len(items)} itens e "
            f"{findings_count} apontamentos. Nenhum item do Zotero foi alterado."
        ),
        outputs=outputs,
    )
    return outputs


def command_audit(args: argparse.Namespace) -> int:
    root = _root_from_args(args.project_root)
    output_dir = Path(args.output_dir)
    if not output_dir.is_absolute():
        output_dir = root / output_dir
    client = make_client(args)
    collection = client.resolve_collection(key=args.collection_key, name=args.collection_name)
    items = client.list_collection_items(
        collection.key,
        include_subcollections=args.include_subcollections,
        inspect_attachments=not args.skip_attachments,
    )
    run_id = args.run_id or create_run_id(root=root)
    outputs = _write_outputs(
        root=root,
        output_dir=output_dir,
        run_id=run_id,
        collection_name=collection.name,
        collection_key=collection.key,
        include_subcollections=args.include_subcollections,
        items=items,
    )
    print(f"Auditoria concluída: {run_id}")
    print(f"Itens: {len(items)}")
    for path in outputs:
        print(path)
    return 0


def command_sample_audit(args: argparse.Namespace) -> int:
    root = _root_from_args(args.project_root)
    fixture = Path(args.fixture)
    if not fixture.is_absolute():
        fixture = root / fixture
    payload = json.loads(fixture.read_text(encoding="utf-8"))
    items = [ItemRecord.from_api(item) for item in payload]
    output_dir = Path(args.output_dir)
    if not output_dir.is_absolute():
        output_dir = root / output_dir
    outputs = _write_outputs(
        root=root,
        output_dir=output_dir,
        run_id=args.run_id,
        collection_name="Fixture de demonstração",
        collection_key="SAMPLE001",
        include_subcollections=False,
        items=items,
    )
    print(f"Auditoria de demonstração concluída: {args.run_id}")
    for path in outputs:
        print(path)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "status":
            return command_status(args)
        if args.command == "collections":
            return command_collections(args)
        if args.command == "audit":
            return command_audit(args)
        if args.command == "sample-audit":
            return command_sample_audit(args)
        parser.error("Comando não implementado.")
        return 2
    except ZoteroEnricherError as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Erro: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
