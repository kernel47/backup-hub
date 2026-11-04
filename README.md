# BackupHub

Python 3.12 : transmission des données OpenSearch déjà collectées et vérifiées vers DPR,
avec rapports JSON et API FastAPI de consultation. Premier périmètre : NetBackup,
policies et jobs.

## Installation

```bash
python3.12 -m venv venv
venv/bin/python -m pip install -r requirements.txt
venv/bin/python -m pip install -e .
```

Un fichier `.env` local est chargé automatiquement pour la CLI et l'API. Un token API aléatoire
a été généré lors de l'initialisation ; il n'est pas inclus dans `.env.example`. Compléter les
accès OpenSearch et DPR dans `.env`. Les variables déjà exportées restent prioritaires.
Le fichier `.env` est exclu de Git. Après modification, redémarrer l'API.
Les certificats TLS sont vérifiés ; pour une autorité interne, configurer `SSL_CERT_FILE`.

## Configuration à compléter avant utilisation

`config.json` référence les index autorisés par scope et type. Les noms d'index et champs
fournis sont des exemples à remplacer par les vrais noms. `asset_field` doit être un champ
non analysé adapté à une recherche exacte. Les dates utilisent l'intervalle début inclus,
fin exclue.

Les objets DPR sont construits directement en Python dans
`backup_hub/netbackup/parsers.py`, sans mapping d'attributs dans le JSON :

```python
def parse_policy(source: dict) -> dict:
    return {
        "name": source["policy_name"],
        "asset": source["master_server"],
    }
```

Le service boucle sur les documents sélectionnés et appelle `parse_policy(source)`
ou `parse_job(source)`. Chaque parser retourne un nouvel objet : on peut renommer,
ajouter, calculer ou supprimer des attributs indépendamment du document source.
Un champ obligatoire absent est enregistré comme un échec de parsing dans le rapport.

Les attributs actuels sont des exemples à adapter au contrat DPR réel : policies
produit `name` et `asset` ; jobs produit `id`, `type` et `asset` à partir de `job_id`,
`job_type` et `master_server`. Confirmer ces noms avant un envoi réel.
`config.json` conserve uniquement les paramètres OpenSearch et les noms des champs
utilisés pour la recherche et le filtrage.

Renseigner les règles métier dans `backup_hub/netbackup/filters.py` :
- `POLICY_NAMES` : noms exacts ;
- `POLICY_NAME_PARTS` : sous-chaînes, sensibles à la casse ;
- `JOB_TYPES` : types autorisés, dans leur type d'origine (entier ou chaîne).

Les noms exacts et partiels sont combinés avec OU. Des listes vides autorisent tous les objets.
Les filtres sont appliqués après lecture OpenSearch et avant parsing, jamais via la CLI.
L'API de consultation n'applique pas ces règles d'envoi.

## Commandes

Depuis le répertoire du projet (pour retrouver `config.json` et `reports/`) :

Après `source venv/bin/activate`, la commande est directement `backup-hub`.
Sans activation, utiliser `venv/bin/backup-hub` comme ci-dessous.
`python -m backup_hub` reste disponible. Le point d'entrée est déclaré dans
`pyproject.toml` ; les dépendances restent définies uniquement dans `requirements.txt`.
L'installation éditable (`-e .`) utilise directement le code du projet.

```bash
venv/bin/backup-hub send --scope netbackup --type policies --start now-1d/d --end now/d
venv/bin/backup-hub send --scope netbackup --type jobs --asset master01 --start now-1d/d --end now/d
venv/bin/backup-hub retry UUID_EXECUTION
venv/bin/backup-hub report UUID_EXECUTION
venv/bin/backup-hub status
```

Sans dates, la commande parcourt tout l'index. `status` affiche les 20 dernières exécutions,
pas l'état de santé des services externes. Codes de sortie : 0 succès, 1 envoi incomplet,
2 commande invalide. Aucun scheduler embarqué.

Exemple cron (adapter les chemins ; le `.env` du projet est chargé automatiquement) :

```cron
0 3 * * * cd /opt/backup-hub && /usr/bin/flock -n /tmp/backup-hub.lock /opt/backup-hub/venv/bin/backup-hub send --scope netbackup --type jobs --start now-1d/d --end now/d >> /var/log/backup-hub.log 2>&1
```

`flock` est un exemple Linux pour éviter les exécutions concurrentes. Prévoir une entrée
supplémentaire pour policies, à un horaire distinct. Les dates relatives OpenSearch dépendent
du fuseau du serveur ; utiliser des dates ISO explicites pour une période locale précise.

## DPR et reprise

L'adaptateur actuel effectue un POST par objet vers `DPR_URL`, avec Bearer optionnel.
Une réponse HTTP 2xx est considérée comme un succès. Endpoint, authentification,
format et éventuels statuts métier doivent être confirmés avec le contrat DPR.

Chaque objet possède une clé `Idempotency-Key`, conservée lors d'un retry. DPR doit
prendre en charge cette clé pour garantir l'absence de doublons après un timeout.
Une nouvelle commande send crée de nouvelles clés : elle ne déduplique pas les exécutions.
Pas de retry automatique aveugle.

Le retry reprend les sources des objets en échec du rapport, avec les filtres et parsers
actuels. Si l'extraction a échoué, relancer send sur la période après diagnostic : le
rapport ne contient pas les documents qui n'ont pas été lus. Vérifier les doublons avec DPR
avant une telle relance. Un rapport resté running indique un processus actif ou brutalement
interrompu ; aucune reprise automatique n'est effectuée.

## Rapports

`reports/<uuid>.json` : périmètre, période, dates UTC, durée, compteurs, statut, erreurs,
identifiants source, sources et clés de reprise. Écriture atomique après chaque tentative
et en fin d'exécution. Les sources sont conservées pour permettre le renvoi : restreindre
les accès au répertoire et prévoir sa rétention. Les réponses HTTP et tokens ne sont pas
stockés. Les erreurs objet indiquent leur étape, leur classe et le statut HTTP disponible.
Les rapports sont en mémoire pendant l'exécution : à adapter si les volumes deviennent élevés.

## API de consultation

```bash
venv/bin/uvicorn backup_hub.api:app --host 127.0.0.1 --port 8000
# Dans cet exemple, exporter API_TOKEN dans le shell ou remplacer sa valeur.
curl -H "Authorization: Bearer $API_TOKEN" 'http://127.0.0.1:8000/search?scope=netbackup&type=jobs&asset=master01&size=50'
```

`GET /search` accepte scope, type, asset, start, end, size et offset. Les index sont limités
à la configuration, la pagination à 10 000 résultats. `GET /health` vérifie uniquement
que l'API répond, sans authentification. Sans `API_TOKEN`, la recherche retourne 503.

Documentation interactive : http://127.0.0.1:8000/docs ; documentation ReDoc :
http://127.0.0.1:8000/redoc ; schéma OpenAPI : `/openapi.json`.

Dans Swagger :
1. Cliquer sur **Authorize**.
2. Copier uniquement la valeur de `API_TOKEN` depuis `.env` (sans `Bearer`).
3. Valider, puis utiliser **Try it out** sur `GET /search`.

Swagger ajoute automatiquement `Authorization: Bearer <token>` aux recherches.
Un token absent ou incorrect retourne 401. Le token n'est jamais intégré au schéma ou
à la page Swagger ; l'autorisation n'est pas conservée après rechargement de la page.
La documentation reste accessible sans token pour permettre la saisie via Authorize.

## Structure

- `config.py`, `config.json` : paramètres et correspondance des index/champs.
- `clients.py` : accès OpenSearch et DPR.
- `netbackup/filters.py`, `netbackup/parsers.py` : sélection et transformation.
- `service.py`, `reports.py` : envoi, reprise et rapports.
- `__main__.py`, `api.py` : CLI et API.

## Vérification

```bash
venv/bin/python -m unittest discover -s tests -v
```

Quatre tests ciblés : filtres/parsing, échec partiel et reprise, rapport après configuration
incomplète, authentification Bearer et déclaration Swagger. L'intégration réelle nécessite les accès OpenSearch/DPR et leurs schémas.
