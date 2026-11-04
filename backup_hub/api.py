import secrets
from typing import Annotated

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query

from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .clients import opensearch, search
from .config import Settings

settings = Settings()
app = FastAPI(
    title="BackupHub",
    version="0.1.0",
    description="Consultation OpenSearch par scope, type, asset et période. "
                "Utiliser Authorize pour saisir le token Bearer défini dans API_TOKEN.",
    swagger_ui_parameters={"persistAuthorization": False},
)
bearer = HTTPBearer(auto_error=False, scheme_name="BearerToken", description="Valeur de API_TOKEN dans .env, sans le préfixe Bearer.")


def authenticate(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
    if not settings.api_token:
        raise HTTPException(503, "API_TOKEN non configuré")
    if credentials is None or not secrets.compare_digest(
        credentials.credentials.encode(), settings.api_token.encode()
    ):
        raise HTTPException(401, "Authentification requise", headers={"WWW-Authenticate": "Bearer"})


@app.get("/health", tags=["Service"], summary="Vérifier que l’API répond")
def health():
    """Sonde publique ; ne vérifie pas OpenSearch ni DPR."""
    return {"status": "ok"}


@app.get(
    "/search", dependencies=[Depends(authenticate)], tags=["Consultation"],
    summary="Rechercher des documents OpenSearch",
    responses={401: {"description": "Token absent ou invalide"},
               400: {"description": "Scope ou type non configuré"},
               502: {"description": "Erreur OpenSearch"},
               503: {"description": "Configuration indisponible"}},
)
def search_documents(
    scope: str,
    type: str,
    asset: str | None = None,
    start: str | None = None,
    end: str | None = None,
    size: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0, le=9500),
):
    """Retourne le total et les documents bruts. Les filtres métier d'envoi ne
    s'appliquent pas à cette consultation. Début inclus, fin exclue ; dates ISO
    8601 ou expressions OpenSearch. Pagination limitée aux 10 000 premiers résultats.
    """
    try:
        mapping = settings.mapping(scope, type)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except OSError as exc:
        raise HTTPException(503, "Configuration indisponible") from exc
    try:
        with opensearch(settings) as client:
            result = search(client, mapping, asset, start, end, size, offset)
        return {"total": result["hits"]["total"], "items": result["hits"]["hits"]}
    except (httpx.HTTPError, RuntimeError, ValueError) as exc:
        raise HTTPException(502, "Recherche OpenSearch indisponible ou invalide") from exc
