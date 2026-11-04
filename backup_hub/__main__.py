import argparse
import json

from .config import Settings
from .reports import list_reports, read
from .service import run


def main():
    parser = argparse.ArgumentParser(description="BackupHub — OpenSearch vers DPR")
    commands = parser.add_subparsers(dest="command", required=True)
    send = commands.add_parser("send", help="Envoyer les données sélectionnées par les filtres métier")
    send.add_argument("--scope", required=True)
    send.add_argument("--type", dest="data_type", required=True)
    send.add_argument("--asset")
    send.add_argument("--start", help="Date de début incluse (ISO 8601 ou expression OpenSearch)")
    send.add_argument("--end", help="Date de fin exclue")
    retry = commands.add_parser("retry", help="Renvoyer uniquement les objets en échec")
    retry.add_argument("execution_id")
    report = commands.add_parser("report", help="Afficher un rapport JSON")
    report.add_argument("execution_id")
    commands.add_parser("status", help="Afficher un résumé des dernières exécutions")
    args = parser.parse_args()
    settings = Settings()
    try:
        if args.command == "send":
            result = run(settings, args.scope, args.data_type, args.asset, args.start, args.end)
        elif args.command == "retry":
            previous = read(settings.reports_dir, args.execution_id)
            if previous["status"] == "running":
                raise ValueError("Exécution encore active ou interrompue : vérifier son état avant reprise")
            if previous.get("error"):
                raise ValueError("Extraction ou configuration incomplète : relancer send sur la période après correction")
            if not any(item["status"] == "failed" for item in previous["items"]):
                raise ValueError("Aucun objet en échec à renvoyer")
            result = run(settings, previous["scope"], previous["type"], previous["asset"],
                         previous["start"], previous["end"], previous)
        elif args.command == "report":
            result = read(settings.reports_dir, args.execution_id)
        else:
            result = [{key: report[key] for key in ("id", "scope", "type", "status", "started_at", "counts")}
                      for report in list_reports(settings.reports_dir)[:20]]
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 1 if args.command in ("send", "retry") and result["status"] != "success" else 0
    except (ValueError, OSError, KeyError) as exc:
        parser.exit(2, f"Erreur : {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
