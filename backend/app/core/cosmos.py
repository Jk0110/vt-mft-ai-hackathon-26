"""Azure Cosmos DB client wrapper.

Provides a single container handle (EasyDevOps) for all document types.
Auth strategy:
  * If ``COSMOS_KEY`` is set in .env, use the account key directly. This is
    the simplest path for local dev because it skips data-plane RBAC.
  * Otherwise fall back to AAD via the shared credential factory, which
    requires the principal to hold the *Cosmos DB Built-in Data Contributor*
    role assignment on the account.
"""
from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any, AsyncIterator, Dict

from azure.cosmos.aio import ContainerProxy, CosmosClient, DatabaseProxy

from app.config import get_settings
from app.core.auth import get_credential

log = logging.getLogger(__name__)


class CosmosRepository:
    """Thin async repository over Cosmos containers used by the platform."""

    def __init__(self) -> None:
        settings = get_settings()
        self._settings = settings
        self._client: CosmosClient | None = None
        self._db: DatabaseProxy | None = None
        self._containers: Dict[str, ContainerProxy] = {}

    async def _ensure(self) -> None:
        if self._client is not None:
            return
        if not self._settings.cosmos_endpoint:
            raise RuntimeError(
                "COSMOS_ENDPOINT is not configured in .env. Set it to the SQL API "
                "endpoint shown in the Azure portal Overview blade."
            )
        try:
            credential: Any
            if self._settings.cosmos_key:
                credential = self._settings.cosmos_key
                log.debug("Cosmos: using account key authentication")
            else:
                credential = get_credential()
                log.debug("Cosmos: using AAD (DefaultAzureCredential) authentication")
            self._client = CosmosClient(
                self._settings.cosmos_endpoint, credential=credential
            )
            self._db = self._client.get_database_client(self._settings.cosmos_database)
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(
                "Could not connect to Cosmos DB. Either set COSMOS_KEY in .env with "
                "the account read-write key, or ensure your AAD identity holds the "
                "'Cosmos DB Built-in Data Contributor' role on the account (assigned "
                "via 'az cosmosdb sql role assignment create' — the portal cannot "
                f"grant this role).\nUnderlying error: {exc}"
            ) from exc

    async def container(self, name: str) -> ContainerProxy:
        await self._ensure()
        assert self._db is not None
        if name not in self._containers:
            self._containers[name] = self._db.get_container_client(name)
        return self._containers[name]

    # ---- typed accessor ----
    async def data(self) -> ContainerProxy:
        return await self.container(self._settings.cosmos_container)

    # ---- helpers ----
    async def upsert(self, container_name: str, item: Dict[str, Any]) -> Dict[str, Any]:
        c = await self.container(container_name)
        return await c.upsert_item(item)

    async def query(
        self,
        container_name: str,
        query: str,
        parameters: list[dict] | None = None,
        partition_key: str | None = None,
    ) -> AsyncIterator[Dict[str, Any]]:
        c = await self.container(container_name)
        kwargs: Dict[str, Any] = {"query": query, "parameters": parameters or []}
        if partition_key is not None:
            kwargs["partition_key"] = partition_key
        # azure-cosmos async 4.x: cross-partition is implicit when partition_key
        # is omitted; passing enable_cross_partition_query raises TypeError.
        async for item in c.query_items(**kwargs):
            yield item

    async def close(self) -> None:
        if self._client is not None:
            await self._client.close()
            self._client = None
            self._db = None
            self._containers.clear()


@lru_cache(maxsize=1)
def get_cosmos() -> CosmosRepository:
    return CosmosRepository()
