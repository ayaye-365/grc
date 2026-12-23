<<<<<<< HEAD
# MVP passerelle IA

Ce dépôt contient une démonstration technique isolée du parcours M2. Les données sont synthétiques et l'adaptation externe doit être activée uniquement dans un environnement de démonstration.

## Prérequis

- Python 3.15
- Docker Desktop recommandé pour OPA

## Installation

```powershell
Copy-Item .env.example .env
python -m pip install -r requirements.txt
$env:DEMO_MODE="true"
$env:M2_SERVICE_TOKEN="demo-m2-token"
$env:M2_SERVICE_ORGANIZATION="org-demo-001"
$env:LOCAL_DESTINATION_PROFILE="local-compliance-demo"
$env:OUTBOX_DB_PATH="data/outbox.sqlite3"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## Appel API

```powershell
$body = Get-Content -Raw .\fixtures\request.json
Invoke-RestMethod -Uri "http://127.0.0.1:8000/v1/requests" -Method Post -Headers @{
  Authorization="Bearer demo-m2-token"
  "X-Correlation-ID"="corr-demo-001"
} -ContentType "application/json" -Body $body
```

Le fichier `fixtures/request.json` doit être ajouté depuis l'exemple du cahier des charges avant l'appel.

## Tests

```powershell
python -m pytest -q
```

## Adaptateurs

- Presidio: `PRESIDIO_ANALYZER_URL`, sinon les reconnaisseurs locaux synthétiques en mode démonstration.
- Prompt Guard: `PROMPT_GUARD_URL`, sinon le détecteur déterministe synthétique en mode démonstration.
- OPA: `OPA_URL`, sinon l'évaluateur démonstration local.
- Modèle local: `LOCAL_MODEL_URL` et `LOCAL_MODEL_NAME`.
- Journal: `JOURNAL_URL`.

Ces simulateurs sont réservés aux tests. Ils ne garantissent pas une détection exhaustive ni une intégration production.

## Limites

- Aucun fournisseur externe n'est activé par défaut.
- L'identité est simulée par un jeton partagé explicitement configuré.
- Les classifications et références sont des fixtures synthétiques.
- Le modèle local doit être fourni par une URL compatible HTTP.
- Les 12 scénarios sont exécutables localement, sous réserve des dépendances réelles notées dans le rapport.
=======
# grc
module 7
>>>>>>> a90076c4edc875032001b642b182937c50a622e5
