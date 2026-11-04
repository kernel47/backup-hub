import hashlib
from datetime import datetime, timezone
from uuid import uuid4

from .clients import DPR, iter_documents, opensearch
from .netbackup import filters
from .netbackup.filters import keep_job, keep_policy
from .netbackup.parsers import parse_job, parse_policy
from .reports import save

HANDLERS = {("netbackup", "policies"): (keep_policy, parse_policy),
            ("netbackup", "jobs"): (keep_job, parse_job)}


def now():
    return datetime.now(timezone.utc).isoformat()


def run(settings, scope, data_type, asset=None, start=None, end=None, previous=None):
    report = {
        "id": str(uuid4()), "parent_id": previous["id"] if previous else None,
        "scope": scope, "type": data_type, "asset": asset, "start": start, "end": end,
        "started_at": now(), "finished_at": None, "duration_seconds": None,
        "status": "running", "counts": {"read": 0, "excluded": 0, "sent": 0, "failed": 0},
        "items": [], "error": None,
    }
    save(settings.reports_dir, report)
    dpr = None
    try:
        mapping = settings.mapping(scope, data_type)
        keep, parse = HANDLERS[(scope, data_type)]
        report["filters"] = (
            {"names": sorted(filters.POLICY_NAMES), "name_parts": list(filters.POLICY_NAME_PARTS)}
            if data_type == "policies" else {"job_types": sorted(filters.JOB_TYPES, key=str)}
        )
        report["mapping"] = mapping
        dpr = DPR(settings)
        with opensearch(settings) as client:
            if previous:
                documents = (item for item in previous["items"] if item["status"] == "failed")
            else:
                documents = ({"index": hit["_index"], "id": hit["_id"], "source": hit["_source"]}
                             for hit in iter_documents(client, mapping, asset, start, end))
            for document in documents:
                report["counts"]["read"] += 1
                item = {"index": document["index"], "id": document["id"],
                        "source": document["source"], "status": "failed", "stage": "filter"}
                try:
                    if not keep(item["source"], mapping):
                        report["counts"]["excluded"] += 1
                        continue
                    item["stage"] = "parse"
                    payload = parse(item["source"])
                    item["stage"] = "send"
                    key = document.get("key") or hashlib.sha256(
                        f'{report["id"]}:{item["index"]}:{item["id"]}'.encode()
                    ).hexdigest()
                    item["key"] = key
                    item["http_status"] = dpr.send(payload, key)
                    item["status"] = "sent"
                    report["counts"]["sent"] += 1
                except Exception as exc:
                    # Ne pas conserver corps HTTP, URLs ou secrets dans le rapport.
                    item["error"] = type(exc).__name__
                    if hasattr(exc, "response"):
                        item["http_status"] = exc.response.status_code
                    report["counts"]["failed"] += 1
                report["items"].append(item)
                save(settings.reports_dir, report)
        report["status"] = "partial" if report["counts"]["failed"] else "success"
        if report["counts"]["failed"] and not report["counts"]["sent"]:
            report["status"] = "failed"
    except Exception as exc:
        report["status"] = "partial" if report["counts"]["sent"] else "failed"
        report["error"] = {"type": type(exc).__name__, "message": str(exc) if isinstance(exc, (ValueError, KeyError)) else "Exécution interrompue ; vérifier la configuration et les services."}
    finally:
        if dpr:
            dpr.close()
        report["finished_at"] = now()
        report["duration_seconds"] = (datetime.fromisoformat(report["finished_at"]) -
                                      datetime.fromisoformat(report["started_at"])).total_seconds()
        save(settings.reports_dir, report)
    return report
