import unittest

from zotero_enricher.audit import audit_item
from zotero_enricher.models import AttachmentSummary, ItemRecord


class AuditTests(unittest.TestCase):
    def test_complete_article_has_no_high_findings(self):
        item = ItemRecord.from_api(
            {
                "key": "ABCD2345",
                "data": {
                    "key": "ABCD2345",
                    "itemType": "journalArticle",
                    "title": "A complete article title",
                    "creators": [
                        {"creatorType": "author", "firstName": "Ana", "lastName": "Silva"}
                    ],
                    "date": "2025",
                    "abstractNote": "Abstract",
                    "url": "https://example.org",
                    "DOI": "10.1000/test",
                    "language": "en",
                },
            }
        )
        item.attachments = [
            AttachmentSummary("ATTACH01", "PDF", "paper.pdf", "application/pdf", "imported_file")
        ]
        audit = audit_item(item)
        self.assertFalse(any(finding.severity == "alta" for finding in audit.findings))

    def test_report_without_metadata_is_prioritized(self):
        item = ItemRecord.from_api(
            {
                "key": "EFGH5678",
                "data": {
                    "key": "EFGH5678",
                    "itemType": "report",
                    "title": "PRODUTO_3_VFINAL.pdf",
                    "creators": [],
                    "date": "",
                },
            }
        )
        audit = audit_item(item)
        codes = {finding.issue_code for finding in audit.findings}
        self.assertIn("suspicious_title", codes)
        self.assertIn("missing_creator", codes)
        self.assertIn("missing_date", codes)
        self.assertLess(audit.completeness_score, 70)


if __name__ == "__main__":
    unittest.main()
