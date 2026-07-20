from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class Collection:
    key: str
    name: str
    parent_collection: str | bool | None = False
    version: int | None = None

    @classmethod
    def from_api(cls, payload: dict[str, Any]) -> "Collection":
        data = payload.get("data", payload)
        return cls(
            key=str(data.get("key") or payload.get("key") or ""),
            name=str(data.get("name") or ""),
            parent_collection=data.get("parentCollection", False),
            version=payload.get("version") or data.get("version"),
        )


@dataclass(slots=True)
class AttachmentSummary:
    key: str
    title: str
    filename: str
    content_type: str
    link_mode: str

    @classmethod
    def from_api(cls, payload: dict[str, Any]) -> "AttachmentSummary":
        data = payload.get("data", payload)
        return cls(
            key=str(data.get("key") or payload.get("key") or ""),
            title=str(data.get("title") or ""),
            filename=str(data.get("filename") or ""),
            content_type=str(data.get("contentType") or ""),
            link_mode=str(data.get("linkMode") or ""),
        )


@dataclass(slots=True)
class ItemRecord:
    key: str
    version: int | None
    item_type: str
    title: str
    creators: list[dict[str, Any]]
    date: str
    abstract_note: str
    url: str
    doi: str
    isbn: str
    issn: str
    language: str
    publisher: str
    institution: str
    report_number: str
    rights: str
    extra: str
    tags: list[str]
    collections: list[str]
    date_added: str
    date_modified: str
    attachments: list[AttachmentSummary] = field(default_factory=list)
    raw_data: dict[str, Any] = field(default_factory=dict, repr=False)

    @classmethod
    def from_api(cls, payload: dict[str, Any]) -> "ItemRecord":
        data = dict(payload.get("data", payload))
        tags = [
            str(tag.get("tag", ""))
            for tag in data.get("tags", [])
            if isinstance(tag, dict) and tag.get("tag")
        ]
        return cls(
            key=str(data.get("key") or payload.get("key") or ""),
            version=payload.get("version") or data.get("version"),
            item_type=str(data.get("itemType") or ""),
            title=str(data.get("title") or ""),
            creators=list(data.get("creators") or []),
            date=str(data.get("date") or ""),
            abstract_note=str(data.get("abstractNote") or ""),
            url=str(data.get("url") or ""),
            doi=str(data.get("DOI") or ""),
            isbn=str(data.get("ISBN") or ""),
            issn=str(data.get("ISSN") or ""),
            language=str(data.get("language") or ""),
            publisher=str(data.get("publisher") or ""),
            institution=str(data.get("institution") or data.get("university") or ""),
            report_number=str(data.get("reportNumber") or data.get("number") or ""),
            rights=str(data.get("rights") or ""),
            extra=str(data.get("extra") or ""),
            tags=tags,
            collections=[str(value) for value in data.get("collections", [])],
            date_added=str(data.get("dateAdded") or ""),
            date_modified=str(data.get("dateModified") or ""),
            raw_data=data,
        )

    @property
    def creator_names(self) -> list[str]:
        names: list[str] = []
        for creator in self.creators:
            if creator.get("name"):
                names.append(str(creator["name"]).strip())
                continue
            combined = " ".join(
                part.strip()
                for part in [str(creator.get("firstName") or ""), str(creator.get("lastName") or "")]
                if part.strip()
            )
            if combined:
                names.append(combined)
        return names

    def as_inventory_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result.pop("raw_data", None)
        result["creator_names"] = self.creator_names
        result["attachment_count"] = len(self.attachments)
        result["pdf_count"] = sum(1 for item in self.attachments if item.content_type == "application/pdf")
        return result


@dataclass(slots=True)
class AuditFinding:
    item_key: str
    title: str
    item_type: str
    field: str
    current_value: str
    issue_code: str
    severity: str
    recommendation: str
    proposed_action: str
    evidence_needed: str

    def as_dict(self) -> dict[str, str]:
        return asdict(self)


@dataclass(slots=True)
class ItemAudit:
    item_key: str
    title: str
    item_type: str
    completeness_score: int
    findings: list[AuditFinding]

    def as_dict(self) -> dict[str, Any]:
        return {
            "item_key": self.item_key,
            "title": self.title,
            "item_type": self.item_type,
            "completeness_score": self.completeness_score,
            "finding_count": len(self.findings),
            "findings": [finding.as_dict() for finding in self.findings],
        }
