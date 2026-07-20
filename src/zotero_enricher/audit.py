from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

from .models import AuditFinding, ItemAudit, ItemRecord


SEVERITY_WEIGHT = {"alta": 12, "média": 6, "baixa": 2}


@dataclass(frozen=True, slots=True)
class Rule:
    code: str
    field: str
    severity: str
    applies: Callable[[ItemRecord], bool]
    is_problem: Callable[[ItemRecord], bool]
    recommendation: str
    proposed_action: str
    evidence_needed: str
    value: Callable[[ItemRecord], str]


def _empty(value: str) -> bool:
    return not value or not value.strip()


def _has_author(item: ItemRecord) -> bool:
    return any(
        creator.get("creatorType") in {"author", "bookAuthor", "inventor", "programmer"}
        for creator in item.creators
    )


def _has_institutional_creator(item: ItemRecord) -> bool:
    return any(creator.get("name") for creator in item.creators)


def _suspicious_title(title: str) -> bool:
    normalized = title.strip()
    if not normalized:
        return True
    if normalized.lower().endswith(".pdf"):
        return True
    if "_" in normalized and " " not in normalized:
        return True
    if len(normalized) < 8:
        return True
    return bool(re.fullmatch(r"[A-Z0-9._\- ]+", normalized) and len(normalized) > 20)


def _item_id(item: ItemRecord) -> str:
    return item.doi or item.isbn or item.issn or item.report_number


def _id_label(item: ItemRecord) -> str:
    values = [
        f"DOI={item.doi}" if item.doi else "",
        f"ISBN={item.isbn}" if item.isbn else "",
        f"ISSN={item.issn}" if item.issn else "",
        f"reportNumber={item.report_number}" if item.report_number else "",
    ]
    return "; ".join(value for value in values if value)


ALWAYS = lambda _item: True
IS_ARTICLE = lambda item: item.item_type in {"journalArticle", "conferencePaper", "preprint"}
IS_BOOK = lambda item: item.item_type in {"book", "bookSection"}
IS_REPORT = lambda item: item.item_type in {"report", "document", "manuscript", "standard"}
IS_WEB = lambda item: item.item_type in {"webpage", "blogPost", "forumPost"}


RULES = [
    Rule(
        code="missing_title",
        field="title",
        severity="alta",
        applies=ALWAYS,
        is_problem=lambda item: _empty(item.title),
        recommendation="Identificar o título explícito na fonte oficial ou no documento.",
        proposed_action="research_then_read",
        evidence_needed="Fonte oficial ou título declarado na capa/folha de rosto.",
        value=lambda item: item.title,
    ),
    Rule(
        code="suspicious_title",
        field="title",
        severity="média",
        applies=ALWAYS,
        is_problem=lambda item: not _empty(item.title) and _suspicious_title(item.title),
        recommendation="Verificar se o campo contém nome de arquivo, sigla isolada ou título truncado.",
        proposed_action="research_then_read",
        evidence_needed="Título completo na página oficial ou no PDF.",
        value=lambda item: item.title,
    ),
    Rule(
        code="missing_creator",
        field="creators",
        severity="alta",
        applies=lambda item: item.item_type not in {"statute", "case"},
        is_problem=lambda item: not _has_author(item) and not _has_institutional_creator(item),
        recommendation="Identificar autores pessoais ou organização responsável.",
        proposed_action="research_then_read",
        evidence_needed="Autoria explícita, expediente, ficha catalográfica ou página institucional.",
        value=lambda item: "; ".join(item.creator_names),
    ),
    Rule(
        code="missing_date",
        field="date",
        severity="alta",
        applies=ALWAYS,
        is_problem=lambda item: _empty(item.date),
        recommendation="Localizar a data de publicação ou emissão, sem usar a data do arquivo como substituta.",
        proposed_action="research_then_read",
        evidence_needed="Data declarada pela fonte ou pelo documento.",
        value=lambda item: item.date,
    ),
    Rule(
        code="missing_identifier",
        field="identifier",
        severity="média",
        applies=lambda item: IS_ARTICLE(item) or IS_BOOK(item) or IS_REPORT(item),
        is_problem=lambda item: _empty(_item_id(item)),
        recommendation="Pesquisar DOI, ISBN, ISSN ou número institucional adequado ao tipo documental.",
        proposed_action="structured_search",
        evidence_needed="Registro bibliográfico ou fonte institucional inequívoca.",
        value=_id_label,
    ),
    Rule(
        code="missing_url",
        field="url",
        severity="média",
        applies=lambda item: IS_WEB(item) or IS_REPORT(item) or IS_ARTICLE(item),
        is_problem=lambda item: _empty(item.url),
        recommendation="Localizar URL persistente, DOI ou página oficial do documento.",
        proposed_action="official_web_search",
        evidence_needed="Página oficial, repositório ou resolvedor persistente.",
        value=lambda item: item.url,
    ),
    Rule(
        code="missing_abstract_or_description",
        field="abstractNote",
        severity="baixa",
        applies=lambda item: IS_ARTICLE(item) or IS_REPORT(item),
        is_problem=lambda item: _empty(item.abstract_note),
        recommendation=(
            "Procurar resumo original. Na ausência, criar nota filha de descrição, sem apresentá-la como resumo do autor."
        ),
        proposed_action="research_then_describe",
        evidence_needed="Resumo original ou descrição identificada explicitamente como gerada.",
        value=lambda item: item.abstract_note,
    ),
    Rule(
        code="missing_language",
        field="language",
        severity="baixa",
        applies=ALWAYS,
        is_problem=lambda item: _empty(item.language),
        recommendation="Registrar o idioma principal em padrão consistente.",
        proposed_action="inspect_document",
        evidence_needed="Idioma observado no conteúdo.",
        value=lambda item: item.language,
    ),
    Rule(
        code="report_missing_institution",
        field="institution",
        severity="média",
        applies=IS_REPORT,
        is_problem=lambda item: _empty(item.institution) and not _has_institutional_creator(item),
        recommendation="Identificar a organização autora, contratante ou publicadora conforme o documento.",
        proposed_action="official_web_search_then_read",
        evidence_needed="Capa, expediente, ficha técnica ou página institucional.",
        value=lambda item: item.institution,
    ),
    Rule(
        code="report_missing_number",
        field="reportNumber",
        severity="baixa",
        applies=IS_REPORT,
        is_problem=lambda item: _empty(item.report_number),
        recommendation="Verificar se existe número de relatório, produto, contrato, processo ou norma.",
        proposed_action="inspect_document",
        evidence_needed="Identificador institucional explícito.",
        value=lambda item: item.report_number,
    ),
    Rule(
        code="missing_pdf_attachment",
        field="attachments",
        severity="média",
        applies=lambda item: item.item_type not in {"webpage", "blogPost", "forumPost"},
        is_problem=lambda item: not any(att.content_type == "application/pdf" for att in item.attachments),
        recommendation="Verificar se o documento está anexado, acessível por URL ou deliberadamente ausente.",
        proposed_action="verify_attachment",
        evidence_needed="PDF armazenado, link válido ou justificativa de ausência.",
        value=lambda item: str(len(item.attachments)),
    ),
]


def audit_item(item: ItemRecord) -> ItemAudit:
    findings: list[AuditFinding] = []
    for rule in RULES:
        if not rule.applies(item) or not rule.is_problem(item):
            continue
        findings.append(
            AuditFinding(
                item_key=item.key,
                title=item.title,
                item_type=item.item_type,
                field=rule.field,
                current_value=rule.value(item),
                issue_code=rule.code,
                severity=rule.severity,
                recommendation=rule.recommendation,
                proposed_action=rule.proposed_action,
                evidence_needed=rule.evidence_needed,
            )
        )
    penalty = sum(SEVERITY_WEIGHT[finding.severity] for finding in findings)
    score = max(0, 100 - penalty)
    return ItemAudit(
        item_key=item.key,
        title=item.title or "[sem título]",
        item_type=item.item_type,
        completeness_score=score,
        findings=findings,
    )


def audit_items(items: list[ItemRecord]) -> list[ItemAudit]:
    return [audit_item(item) for item in items]
