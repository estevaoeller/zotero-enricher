from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path
from statistics import mean
from typing import Any

from .models import ItemAudit, ItemRecord


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def write_inventory_json(path: Path, items: list[ItemRecord]) -> None:
    write_json(path, [item.as_inventory_dict() for item in items])


def write_findings_csv(path: Path, audits: list[ItemAudit]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [finding.as_dict() for audit in audits for finding in audit.findings]
    fieldnames = [
        "item_key",
        "title",
        "item_type",
        "field",
        "current_value",
        "issue_code",
        "severity",
        "recommendation",
        "proposed_action",
        "evidence_needed",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_audit_json(path: Path, audits: list[ItemAudit]) -> None:
    write_json(path, [audit.as_dict() for audit in audits])


def _escape_table(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ").strip()


def render_markdown_report(
    *,
    run_id: str,
    collection_name: str,
    collection_key: str,
    items: list[ItemRecord],
    audits: list[ItemAudit],
    include_subcollections: bool,
) -> str:
    findings = [finding for audit in audits for finding in audit.findings]
    severity_counts = Counter(finding.severity for finding in findings)
    code_counts = Counter(finding.issue_code for finding in findings)
    average_score = round(mean(audit.completeness_score for audit in audits), 1) if audits else 0
    items_without_findings = sum(1 for audit in audits if not audit.findings)
    pdf_total = sum(
        1 for item in items for attachment in item.attachments if attachment.content_type == "application/pdf"
    )

    lines = [
        f"# Auditoria Zotero — {collection_name}",
        "",
        f"- **Run:** `{run_id}`",
        f"- **Collection key:** `{collection_key}`",
        f"- **Incluiu subcoleções:** {'sim' if include_subcollections else 'não'}",
        f"- **Itens analisados:** {len(items)}",
        f"- **PDFs identificados:** {pdf_total}",
        f"- **Pontuação média de completude:** {average_score}/100",
        f"- **Itens sem apontamentos:** {items_without_findings}",
        "",
        "## Conclusão geral",
        "",
    ]
    if not items:
        lines.append("A coleção não contém itens bibliográficos no escopo consultado.")
    elif severity_counts["alta"]:
        lines.append(
            f"Foram encontrados {severity_counts['alta']} apontamentos de prioridade alta. "
            "A coleção deve passar por enriquecimento antes de uso como base bibliográfica confiável."
        )
    elif findings:
        lines.append(
            "Não foram identificados bloqueios graves, mas existem lacunas que justificam pesquisa e revisão controlada."
        )
    else:
        lines.append("Nenhuma lacuna foi identificada pelas regras desta versão do auditor.")

    lines.extend(
        [
            "",
            "## Distribuição dos apontamentos",
            "",
            f"- Alta: {severity_counts['alta']}",
            f"- Média: {severity_counts['média']}",
            f"- Baixa: {severity_counts['baixa']}",
            "",
            "## Problemas mais frequentes",
            "",
            "| Código | Quantidade |",
            "|---|---:|",
        ]
    )
    if code_counts:
        for code, count in code_counts.most_common():
            lines.append(f"| `{code}` | {count} |")
    else:
        lines.append("| Nenhum | 0 |")

    lines.extend(
        [
            "",
            "## Priorização por item",
            "",
            "| Pontuação | Item | Tipo | Alta | Média | Baixa |",
            "|---:|---|---|---:|---:|---:|",
        ]
    )
    for audit in sorted(audits, key=lambda value: (value.completeness_score, value.title.casefold())):
        counts = Counter(finding.severity for finding in audit.findings)
        lines.append(
            "| {score} | {title} | `{item_type}` | {high} | {medium} | {low} |".format(
                score=audit.completeness_score,
                title=_escape_table(audit.title),
                item_type=audit.item_type,
                high=counts["alta"],
                medium=counts["média"],
                low=counts["baixa"],
            )
        )

    lines.extend(
        [
            "",
            "## Próxima etapa recomendada",
            "",
            "Executar o modo `propose` sobre um lote pequeno, começando pelos itens com menor pontuação. "
            "Cada campo deverá receber fonte, confiança e justificativa antes de qualquer aplicação.",
            "",
        ]
    )
    return "\n".join(lines)


def write_markdown_report(path: Path, **kwargs: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_markdown_report(**kwargs), encoding="utf-8")
