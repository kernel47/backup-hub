"""Construction explicite des objets DPR, indépendante de config.json.

Les attributs ci-dessous sont une base à adapter au contrat DPR réel.
Chaque fonction reçoit un seul document ; le service boucle sur les documents.
"""


def parse_policy(source: dict) -> dict:
    return {
        "name": source["policy_name"],
        "asset": source["master_server"],
    }


def parse_job(source: dict) -> dict:
    return {
        "id": source["job_id"],
        "type": source["job_type"],
        "asset": source["master_server"],
    }
