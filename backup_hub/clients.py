from contextlib import contextmanager

import httpx

from .config import Settings


@contextmanager
def opensearch(settings: Settings):
    if not settings.opensearch_url:
        raise ValueError("OPENSEARCH_URL est requis")
    auth = None
    if settings.opensearch_user:
        auth = (settings.opensearch_user, settings.opensearch_password)
    with httpx.Client(base_url=settings.opensearch_url.rstrip("/") + "/", auth=auth, timeout=60) as client:
        yield client


def query(mapping: dict, asset=None, start=None, end=None) -> dict:
    filters = []
    if asset:
        filters.append({"term": {mapping["asset_field"]: asset}})
    interval = {}
    if start:
        interval["gte"] = start
    if end:
        interval["lt"] = end
    if interval:
        filters.append({"range": {mapping["date_field"]: interval}})
    return {"bool": {"filter": filters}} if filters else {"match_all": {}}


def search(client, mapping, asset=None, start=None, end=None, size=50, offset=0):
    response = client.post(f'{mapping["index"]}/_search', json={
        "query": query(mapping, asset, start, end), "size": size, "from": offset,
        "track_total_hits": True,
    })
    response.raise_for_status()
    result = response.json()
    if result.get("timed_out") or result.get("_shards", {}).get("failed", 0):
        raise RuntimeError("Recherche OpenSearch incomplète")
    return result


def iter_documents(client, mapping, asset=None, start=None, end=None):
    scroll_id = None
    try:
        response = client.post(f'{mapping["index"]}/_search', params={"scroll": "2m"}, json={
            "query": query(mapping, asset, start, end), "size": 500, "sort": ["_doc"],
        })
        while True:
            response.raise_for_status()
            result = response.json()
            scroll_id = result.get("_scroll_id", scroll_id)
            if result.get("timed_out") or result.get("_shards", {}).get("failed", 0):
                raise RuntimeError("Extraction OpenSearch incomplète")
            hits = result["hits"]["hits"]
            if not hits:
                break
            yield from hits
            if not scroll_id:
                raise RuntimeError("OpenSearch n'a pas fourni de scroll_id")
            response = client.post("_search/scroll", json={"scroll": "2m", "scroll_id": scroll_id})
    finally:
        if scroll_id:
            try:
                client.request("DELETE", "_search/scroll", json={"scroll_id": [scroll_id]})
            except httpx.HTTPError:
                pass


class DPR:
    def __init__(self, settings: Settings):
        if not settings.dpr_url:
            raise ValueError("DPR_URL est requis")
        headers = {"Authorization": f"Bearer {settings.dpr_token}"} if settings.dpr_token else {}
        self.client = httpx.Client(headers=headers, timeout=60)
        self.url = settings.dpr_url

    def send(self, payload: dict, key: str) -> int:
        response = self.client.post(self.url, json=payload, headers={"Idempotency-Key": key})
        response.raise_for_status()
        return response.status_code

    def close(self):
        self.client.close()
