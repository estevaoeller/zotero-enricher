import json
import unittest
from email.message import Message
from unittest.mock import patch

from zotero_enricher.client import ZoteroLocalClient
from zotero_enricher.errors import CollectionNotFoundError


class FakeResponse:
    def __init__(self, payload, status=200, headers=None, raw_text=None):
        if raw_text is not None:
            self._body = raw_text.encode("utf-8")
        else:
            self._body = json.dumps(payload).encode("utf-8")
        self.status = status
        self.headers = Message()
        for key, value in (headers or {}).items():
            self.headers[key] = value

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class ClientTests(unittest.TestCase):
    @patch("zotero_enricher.client.urlopen")
    def test_status_probes_documented_json_endpoint(self, mock_urlopen):
        mock_urlopen.return_value = FakeResponse(
            [],
            headers={
                "Zotero-API-Version": "3",
                "Zotero-Schema-Version": "42",
                "Last-Modified-Version": "901",
            },
        )
        status = ZoteroLocalClient().status()
        request = mock_urlopen.call_args.args[0]
        self.assertTrue(status["ok"])
        self.assertIn("/api/users/0/collections", request.full_url)
        self.assertEqual(status["api_version"], "3")
        self.assertEqual(status["schema_version"], "42")
        self.assertEqual(status["library_version"], "901")

    @patch("zotero_enricher.client.urlopen")
    def test_plain_text_response_is_preserved_for_diagnostics(self, mock_urlopen):
        mock_urlopen.return_value = FakeResponse(None, raw_text="Zotero is running")
        response = ZoteroLocalClient()._request("/")
        self.assertEqual(response.data, "Zotero is running")

    @patch("zotero_enricher.client.urlopen")
    def test_pagination_reads_all_pages(self, mock_urlopen):
        page_1 = [
            {"key": f"A{i:07d}", "data": {"key": f"A{i:07d}", "name": f"Collection {i}"}}
            for i in range(100)
        ]
        page_2 = [
            {"key": "BBBB2345", "data": {"key": "BBBB2345", "name": "Last Collection"}}
        ]
        mock_urlopen.side_effect = [FakeResponse(page_1), FakeResponse(page_2)]
        collections = ZoteroLocalClient().list_collections()
        self.assertEqual(len(collections), 101)
        second_request = mock_urlopen.call_args_list[1].args[0]
        self.assertIn("start=100", second_request.full_url)

    @patch("zotero_enricher.client.urlopen")
    def test_resolve_collection_rejects_ambiguous_name(self, mock_urlopen):
        mock_urlopen.return_value = FakeResponse(
            [
                {"key": "AAAA2345", "data": {"key": "AAAA2345", "name": "Piloto"}},
                {"key": "BBBB2345", "data": {"key": "BBBB2345", "name": "Piloto"}},
            ]
        )
        with self.assertRaises(CollectionNotFoundError):
            ZoteroLocalClient().resolve_collection(name="Piloto")


if __name__ == "__main__":
    unittest.main()
