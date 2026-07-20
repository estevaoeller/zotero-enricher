from __future__ import annotations

import json
import socket
from dataclasses import dataclass
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .errors import CollectionNotFoundError, ZoteroConnectionError
from .models import AttachmentSummary, Collection, ItemRecord


@dataclass(slots=True)
class ApiResponse:
    data: Any
    headers: dict[str, str]
    status: int
    url: str


class ZoteroLocalClient:
    """Read-only client for Zotero's local Web API implementation."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:23119/api",
        user_id: str = "0",
        timeout: float = 15.0,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.user_id = str(user_id)
        self.timeout = timeout
        self.default_headers = {
            "Accept": "application/json",
            "Zotero-API-Version": "3",
            "User-Agent": "zotero-enricher/0.1.1",
        }

    @property
    def prefix(self) -> str:
        return f"/users/{self.user_id}"

    def _request(self, path: str, params: dict[str, Any] | None = None) -> ApiResponse:
        query = urlencode(
            {key: value for key, value in (params or {}).items() if value is not None},
            doseq=True,
        )
        url = f"{self.base_url}/{path.lstrip('/')}"
        if query:
            url = f"{url}?{query}"
        request = Request(url, headers=self.default_headers, method="GET")
        try:
            with urlopen(request, timeout=self.timeout) as response:
                raw = response.read()
                text = raw.decode("utf-8", errors="replace") if raw else ""
                if not text:
                    data: Any = None
                else:
                    try:
                        data = json.loads(text)
                    except json.JSONDecodeError:
                        # Some Zotero server endpoints return plain text or HTML. Keep the
                        # response available for diagnostics instead of reporting a false
                        # connection failure.
                        data = text
                return ApiResponse(
                    data=data,
                    headers={key: value for key, value in response.headers.items()},
                    status=int(response.status),
                    url=url,
                )
        except HTTPError as exc:
            if exc.code == 403:
                raise ZoteroConnectionError(
                    "A API local do Zotero respondeu 403. Ative em Configuracoes > Avancado > "
                    "'Permitir que outros aplicativos neste computador se comuniquem com o Zotero'."
                ) from exc
            body = exc.read().decode("utf-8", errors="replace").strip()
            detail = f" Resposta: {body[:300]}" if body else ""
            raise ZoteroConnectionError(f"Erro HTTP {exc.code} ao acessar {url}.{detail}") from exc
        except (URLError, socket.timeout, ConnectionError) as exc:
            raise ZoteroConnectionError(
                "Nao foi possivel acessar a API local do Zotero em "
                f"{self.base_url}. Verifique se o Zotero esta aberto e se a API local esta habilitada."
            ) from exc

    def _get_all(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        *,
        page_size: int = 100,
    ) -> list[dict[str, Any]]:
        """Retrieve all pages from a Zotero list endpoint."""
        results: list[dict[str, Any]] = []
        start = 0
        while True:
            page_params = dict(params or {})
            page_params.update({"limit": page_size, "start": start})
            response = self._request(path, page_params)
            if not isinstance(response.data, list):
                raise ZoteroConnectionError(
                    f"A API local retornou formato inesperado em {response.url}: "
                    f"{type(response.data).__name__}."
                )
            page = response.data
            results.extend(item for item in page if isinstance(item, dict))
            if len(page) < page_size:
                break
            start += page_size
        return results

    def status(self) -> dict[str, Any]:
        # Probe a documented JSON endpoint. The /api/ root can return plain text,
        # which previously caused a false "invalid response" error.
        response = self._request(
            f"{self.prefix}/collections",
            {"limit": 1, "start": 0},
        )
        if not isinstance(response.data, list):
            raise ZoteroConnectionError(
                f"A API local respondeu, mas o endpoint de colecoes nao retornou JSON: {response.url}."
            )
        return {
            "ok": response.status == 200,
            "base_url": self.base_url,
            "probe_url": response.url,
            "api_version": response.headers.get("Zotero-API-Version"),
            "schema_version": response.headers.get("Zotero-Schema-Version"),
            "library_version": response.headers.get("Last-Modified-Version"),
            "sample_collection_count": len(response.data),
        }

    def list_collections(self) -> list[Collection]:
        payload = self._get_all(
            f"{self.prefix}/collections",
            {"sort": "title", "direction": "asc"},
        )
        return [Collection.from_api(item) for item in payload]

    def resolve_collection(self, *, key: str | None = None, name: str | None = None) -> Collection:
        if key:
            response = self._request(f"{self.prefix}/collections/{key}")
            if not isinstance(response.data, dict):
                raise CollectionNotFoundError(f"Colecao invalida ou nao encontrada: {key}")
            return Collection.from_api(response.data)
        if not name:
            raise CollectionNotFoundError("Informe --collection-key ou --collection-name.")
        normalized = name.casefold().strip()
        matches = [item for item in self.list_collections() if item.name.casefold().strip() == normalized]
        if not matches:
            raise CollectionNotFoundError(f"Colecao nao encontrada: {name}")
        if len(matches) > 1:
            keys = ", ".join(item.key for item in matches)
            raise CollectionNotFoundError(
                f"Ha {len(matches)} colecoes chamadas '{name}'. Use --collection-key. Chaves: {keys}"
            )
        return matches[0]

    def list_subcollections(self, collection_key: str) -> list[Collection]:
        payload = self._get_all(f"{self.prefix}/collections/{collection_key}/collections")
        return [Collection.from_api(item) for item in payload]

    def collection_tree_keys(self, collection_key: str) -> list[str]:
        keys = [collection_key]
        pending = [collection_key]
        while pending:
            parent = pending.pop(0)
            children = self.list_subcollections(parent)
            for child in children:
                if child.key not in keys:
                    keys.append(child.key)
                    pending.append(child.key)
        return keys

    def list_collection_items(
        self,
        collection_key: str,
        *,
        include_subcollections: bool = False,
        inspect_attachments: bool = True,
    ) -> list[ItemRecord]:
        collection_keys = (
            self.collection_tree_keys(collection_key) if include_subcollections else [collection_key]
        )
        by_key: dict[str, ItemRecord] = {}
        for current_key in collection_keys:
            payloads = self._get_all(
                f"{self.prefix}/collections/{current_key}/items/top",
                {"sort": "title", "direction": "asc", "include": "data"},
            )
            for payload in payloads:
                record = ItemRecord.from_api(payload)
                by_key[record.key] = record

        records = list(by_key.values())
        if inspect_attachments:
            for record in records:
                record.attachments = self.list_attachments(record.key)
        return records

    def list_attachments(self, item_key: str) -> list[AttachmentSummary]:
        payloads = self._get_all(
            f"{self.prefix}/items/{item_key}/children",
            {"include": "data"},
        )
        attachments: list[AttachmentSummary] = []
        for payload in payloads:
            data = payload.get("data", payload)
            if data.get("itemType") == "attachment":
                attachments.append(AttachmentSummary.from_api(payload))
        return attachments
