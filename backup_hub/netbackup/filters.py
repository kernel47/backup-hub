"""Règles métier à adapter ici. Aucune règle = tous les objets sont retenus."""

POLICY_NAMES: set[str] = set()
POLICY_NAME_PARTS: tuple[str, ...] = ()
JOB_TYPES: set[str | int] = set()


def keep_policy(source: dict, mapping: dict) -> bool:
    if not POLICY_NAMES and not POLICY_NAME_PARTS:
        return True
    name = source.get(mapping["name_field"], "")
    return isinstance(name, str) and (
        name in POLICY_NAMES or any(part in name for part in POLICY_NAME_PARTS)
    )


def keep_job(source: dict, mapping: dict) -> bool:
    return not JOB_TYPES or source.get(mapping["job_type_field"]) in JOB_TYPES
