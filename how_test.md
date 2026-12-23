# Comment tester ce prototype

Ce document explique comment vérifier, étape par étape, que le MVP de la passerelle IA fonctionne conformément au cahier des charges (`cahier_des_charges_mvp_passerelle_ia_pour_modele.md`).

## Prérequis

- Python 3.13+ installé
- Docker Desktop (pour l'étape avec le vrai serveur OPA)
- PowerShell (Windows) — adapter les commandes pour bash/zsh si besoin

## Étape 1 — Récupérer le code

```powershell
git clone https://github.com/ayaye-365/grc.git
cd grc
```

## Étape 2 — Test rapide en mode simulateur (sans Docker)

Tous les composants (OPA, Presidio, Prompt Guard, modèle) tournent en mode simulé localement.

```powershell
python -m pip install -r requirements.txt
python -m pytest -q
```

**Résultat attendu** : `24 passed, 1 skipped` (le test ignoré nécessite un vrai serveur OPA, voir étape 4).

Si un test échoue ici, ne pas poursuivre vers l'étape suivante : identifier et corriger la régression d'abord.

## Étape 3 — Démarrer l'API en local et l'appeler manuellement

```powershell
Copy-Item .env.example .env
$env:DEMO_MODE="true"
$env:M2_SERVICE_TOKEN="demo-m2-token"
$env:M2_SERVICE_ORGANIZATION="org-demo-001"
$env:LOCAL_DESTINATION_PROFILE="local-compliance-demo"
$env:OUTBOX_DB_PATH="data/outbox.sqlite3"
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Dans un **second terminal** (laisser le premier tourner) :

```powershell
curl.exe http://127.0.0.1:8000/health
```
Résultat attendu : `{"status":"ok"}`

Envoyer une requête M2 réelle :

```powershell
$body = Get-Content -Raw .\fixtures\request.json
Invoke-RestMethod -Uri "http://127.0.0.1:8000/v1/requests" -Method Post -Headers @{
  Authorization="Bearer demo-m2-token"
  "X-Correlation-ID"="corr-demo-001"
} -ContentType "application/json" -Body $body
```

Résultat attendu : réponse JSON avec `"decision": "AUTHORIZED"` et un `trace.event_id`.

### Tester les 3 issues possibles (AUTHORIZED / MASKED / REJECTED)

Modifier le champ `evidence[0].excerpt` dans `fixtures/request.json` :

| Valeur de `excerpt` | Décision attendue | Champ à vérifier |
|---|---|---|
| (valeur actuelle, texte synthétique neutre) | `AUTHORIZED` | — |
| `"Email: demo@example.test"` | `MASKED` | `"masking_applied": true` |
| `"api_key=SECRET123"` | `REJECTED` | `"reason_code": "SENSITIVE_DATA_NOT_MASKED"` |

### Vérifier la traçabilité (outbox)

```powershell
python -c "import sqlite3; c=sqlite3.connect('data/outbox.sqlite3'); [print(r[0]) for r in c.execute('SELECT payload FROM outbox_events')]"
```

Vérifier qu'un événement JSON existe par requête envoyée, et qu'il ne contient **ni texte brut des preuves, ni secret en clair**.

## Étape 4 — Test complet avec Docker (vrai OPA, réseau isolé)

Nécessite Docker Desktop démarré.

```powershell
docker compose up -d --build
docker compose ps
```

Vérifier qu'OPA répond réellement :

```powershell
curl.exe -sS -X POST http://localhost:8181/v1/data/mvp/platform/decision `
  -H "Content-Type: application/json" `
  -d '{"input":{"use_case":"compliance.analysis","destination_profile":"local-compliance-demo","organization_mismatch":false,"quota_exceeded":false,"classification_missing":false}}'
```
Résultat attendu : `{"result":"AUTHORIZED"}`

Relancer la même requête `/v1/requests` qu'à l'étape 3 (port 8000), et vérifier dans l'événement de traçabilité que `policy_engine` vaut `"OPA"` (et non `"SIMULATOR"`), confirmant que c'est le vrai moteur de politiques qui a répondu.

Lancer la suite de tests **dans le conteneur**, avec OPA réellement branché :

```powershell
docker cp .\tests\test_acceptance.py grc-gateway-1:/tmp/test_acceptance.py
docker compose exec -T gateway python -m pytest -q /tmp/test_acceptance.py
docker compose exec -T gateway rm -f /tmp/test_acceptance.py
```
Résultat attendu : `25 passed`

## Étape 5 — Vérifier le blocage réseau (scénario MVP-12)

```powershell
docker compose exec gateway python -c "import socket; socket.create_connection(('1.1.1.1',443), timeout=3)"
```
Résultat attendu : échec avec une erreur réseau (ex. `Network is unreachable`), confirmant que le conteneur n'a aucune route sortante vers l'extérieur.

## Étape 6 — Nettoyer l'environnement

```powershell
docker compose down -v
```

## En cas d'échec

Si une étape échoue ou donne un résultat inattendu :
1. Copier la sortie exacte (erreur ou JSON retourné).
2. Noter l'étape précise où ça a échoué.
3. Ne pas supposer que c'est normal — un refus inattendu ou une exception doit être investigué avant de continuer.

## Limites connues (voir aussi `RAPPORT_MVP.md`)

- Presidio, Prompt Guard 2 et le modèle local tournent uniquement en **mode simulateur** dans cette configuration — aucun vrai service n'est démarré pour eux (seul OPA est réellement branché).
- L'isolement réseau du scénario MVP-12 ne couvre que les conteneurs de ce `docker-compose.yaml` ; un module M2 tournant hors de ce réseau nécessiterait un contrôle réseau séparé.