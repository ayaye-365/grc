# MVP passerelle IA

Ce dépôt contient une démonstration technique isolée du parcours M2. Les données sont synthétiques. Ce MVP n'est pas destiné à la production ni au traitement de véritables données d'audit.

## Prérequis

- Python 3.15 pour l'exécution locale
- Docker Desktop avec le moteur Docker démarré pour Compose et OPA

## Démarrage local simulé

```powershell
python -m pip install -r requirements.txt
$env:DEMO_MODE="true"
$env:M2_SERVICE_TOKEN="demo-m2-token"
$env:M2_SERVICE_ORGANIZATION="org-demo-001"
$env:LOCAL_DESTINATION_PROFILE="local-compliance-demo"
$env:OUTBOX_DB_PATH="data/outbox.sqlite3"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Sans `OPA_URL`, l'évaluation des politiques utilise le simulateur Python et les événements de traçabilité l'indiquent. Les autres adaptateurs restent également simulés en local, sauf si leurs URL sont explicitement configurées.

## Démarrage avec OPA

Compose configure la passerelle avec `OPA_URL=http://opa:8181` et démarre le serveur OPA avec les politiques Rego du dossier `policies/`.
La passerelle et OPA sont attachés au réseau Compose `default` déclaré `internal: true`, sans route de sortie vers les réseaux externes. Les ports publiés permettent l'accès entrant depuis l'hôte, mais ne donnent pas aux conteneurs un accès sortant aux fournisseurs IA.

```powershell
docker compose up -d --build
docker compose ps
```

Vérification de la politique plateforme depuis PowerShell :

```powershell
curl.exe -sS -X POST http://localhost:8181/v1/data/mvp/platform/decision `
  -H "Content-Type: application/json" `
  -d '{"input":{"use_case":"compliance.analysis","destination_profile":"local-compliance-demo","organization_mismatch":false,"quota_exceeded":false,"classification_missing":false}}'
```

L'adaptateur interroge séparément les politiques plateforme et organisme. Il combine leurs décisions selon l'ordre `REJECTED > MASKED > AUTHORIZED`. L'événement conserve la source `OPA`, `SIMULATOR`, `OPA_ERROR` ou `NOT_USED`.

## Appel API

```powershell
$body = Get-Content -Raw .\fixtures\request.json
Invoke-RestMethod -Uri "http://127.0.0.1:8000/v1/requests" -Method Post -Headers @{
  Authorization="Bearer demo-m2-token"
  "X-Correlation-ID"="corr-demo-001"
} -ContentType "application/json" -Body $body
```

Le SDK Python est disponible dans `sdk/m2_client.py`.

## Tests

```powershell
python -m pytest -q
```

La suite locale utilise les simulateurs pour les composants sans URL configurée. Le test `test_opa_uses_both_policies_and_restrictive_decision` vérifie l'adaptateur avec des réponses HTTP de test. Le test `test_live_opa_platform_allows_organization_rejects` appelle les deux politiques réellement si `OPA_URL` est configuré.

Pour exécuter la suite dans le conteneur gateway démarré par Compose, avec `OPA_URL=http://opa:8181` :

```powershell
docker cp .\tests\test_acceptance.py grc-gateway-1:/tmp/test_acceptance.py
docker compose exec -T gateway python -m pytest -q /tmp/test_acceptance.py
docker compose exec -T gateway rm -f /tmp/test_acceptance.py
```

Cette configuration active aussi un test réel où la politique plateforme autorise et la politique organisme refuse. Les autres adaptateurs restent simulés tant que leurs propres URL ne sont pas configurées. Pour un lancement depuis l'hôte, configurez plutôt `$env:OPA_URL="http://localhost:8181"` avant `python -m pytest -q`.

## Quotas

Le compteur SQLite est partagé par organisme et par fenêtre fixe. Chaque requête authentifiée est comptée avant le traitement; la requête N+1 est refusée avec `QUOTA_EXCEEDED`. Les paramètres positifs se règlent avec `MAX_REQUESTS_PER_WINDOW` et `QUOTA_WINDOW_SECONDS` (défaut de démonstration : 60 requêtes par 60 secondes). La table des compteurs est stockée dans la même base SQLite que l'outbox.

## Appels directs aux fournisseurs (MVP-12)

Le schéma de requête rejette les champs explicites d'URL de fournisseur/modèle et de credentials (par exemple `provider_url`, `model_url`, `api_key` ou `secret_key`); le SDK ne contient pas de clé fournisseur. Côté infrastructure, `internal: true` coupe la sortie réseau des conteneurs gateway et OPA de Compose. Les ports publiés ne sont que des ports entrants.

M2 n'est pas un service de ce fichier Compose. S'il s'exécute hors de ce réseau, Compose ne contrôle pas ses sorties : l'hôte ou le réseau de déploiement doit alors appliquer sa propre règle de sortie restrictive. Le MVP ne prétend pas avoir testé une tentative d'accès direct depuis un processus M2 absent.

## Adaptateurs et limites

- OPA : vrai service lorsque `OPA_URL` est configuré; sinon simulateur local uniquement si `DEMO_MODE=true`.
- Presidio : `PRESIDIO_ANALYZER_URL`; sinon reconnaisseurs synthétiques locaux en mode démo.
- Prompt Guard : `PROMPT_GUARD_URL`; sinon détecteur déterministe synthétique en mode démo.
- Modèle local : `LOCAL_MODEL_URL` et `LOCAL_MODEL_NAME`; sinon réponse synthétique en mode démo.
- Journal : `JOURNAL_URL`; sinon les événements restent durablement dans l'outbox SQLite.
- L'identité de démonstration est simulée par un jeton partagé explicitement configuré.
- Les classifications et références sont des fixtures synthétiques.
- Les simulateurs ne garantissent pas une détection exhaustive et ne constituent pas des intégrations production.
