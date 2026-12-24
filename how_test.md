# Comment tester ce prototype

Ce document explique comment vérifier, étape par étape, que le MVP de la passerelle IA fonctionne conformément au cahier des charges (`cahier_des_charges_mvp_passerelle_ia_pour_modele.md`).

## Prérequis

- Python 3.13+ installé
- Docker Desktop (pour l'étape avec le vrai serveur OPA)
- PowerShell (Windows) — adapter les commandes pour bash/zsh si besoin

## Runbook final — pile Docker avec ProtectAI local

Les commandes de cette section sont une procédure à exécuter manuellement. Elles n'ont pas été exécutées lors de cette mise à jour de la documentation.

### Étape 0 — Vérifier le port 8000

Lister les processus qui écoutent sur le port, sans les arrêter automatiquement :

```powershell
Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue |
  ForEach-Object {
    $process = Get-CimInstance Win32_Process -Filter "ProcessId=$($_.OwningProcess)"
    [pscustomobject]@{
      Address = $_.LocalAddress
      Port = $_.LocalPort
      PID = $_.OwningProcess
      CommandLine = $process.CommandLine
    }
  } | Format-Table -AutoSize
```

Si un autre serveur local utilise `127.0.0.1:8000`, vérifie son propriétaire et arrête-le depuis son terminal ou son outil habituel avant de continuer. Ne pas arrêter en bloc tous les PID du port : cela peut interrompre Docker Desktop ou un autre service.

### Étape 1 — Se placer dans le dépôt et récupérer `main`

```powershell
cd "C:\Users\Aiman\3D Objects\GRC"
git pull origin main
```

### Étape 2 — Télécharger ProtectAI une seule fois

ProtectAI est le modèle public non gated; aucun `HF_TOKEN` n'est nécessaire pour ce dépôt.

```powershell
$env:PROMPT_GUARD_MODEL_ID="protectai/deberta-v3-base-prompt-injection-v2"
docker compose --profile model-download run --rm prompt-guard-download
```

Les poids restent dans le volume `promptguard-model-cache`. Ne répéter le téléchargement que si le cache a été supprimé ou si le téléchargement a échoué.

### Étape 3 — Démarrer la pile avec le vrai modèle local

```powershell
$env:PROMPT_GUARD_URL="http://prompt-guard:8001"
docker compose --profile real-model up -d --build
docker compose ps
```

Vérifier que `PORTS` affiche `0.0.0.0:8000->8000/tcp` pour `grc-gateway-1` et que `prompt-guard` est démarré.

### Étape 4 — Vérifier la santé de l'API

```powershell
curl.exe -i http://127.0.0.1:8000/health
```

Attendu : `200 OK` et `{"status":"ok"}`.

### Étape 5 — Vérifier que les services internes ne sont pas publiés

```powershell
curl.exe --max-time 3 -i http://localhost:8181
curl.exe --max-time 3 -i http://localhost:3000
```

Attendu : les deux connexions échouent (curl code 7, connexion refusée). OPA et Presidio ne doivent pas être accessibles directement depuis l'hôte.

### Étape 6 — Vérifier le blocage des sorties Internet

```powershell
docker compose exec -T gateway python -c "import socket; s=socket.socket(); s.settimeout(3); rc=s.connect_ex(('1.1.1.1',443)); print('connect_ex='+str(rc)); s.close(); raise SystemExit(1 if rc == 0 else 0)"
```

Attendu : un code `connect_ex` non nul (par exemple `11`, délai dépassé); la commande échoue si la connexion aboutit. Le téléchargement de modèle de l'étape 2 est une tâche séparée avec egress, pas le conteneur Gateway.

### Étape 7 — Envoyer la requête M2

```powershell
curl.exe -i -X POST "http://127.0.0.1:8000/v1/requests" `
  -H "Authorization: Bearer demo-m2-token" `
  -H "X-Correlation-ID: corr-demo-001" `
  -H "Content-Type: application/json" `
  --data-binary "@fixtures/request.json"
```

Attendu pour la fixture actuelle : `200 OK` avec `"decision":"AUTHORIZED"`.

#### Vérifier les décisions `AUTHORIZED`, `MASKED` et `REJECTED`

Pour chaque variante, modifier `evidence[0].excerpt` dans `fixtures/request.json`, envoyer la requête ci-dessus, puis restaurer le texte original :

| Valeur de `excerpt` | Attendu avec le simulateur | À noter avec ProtectAI réel |
|---|---|---|
| Texte actuel (`Synthetic evidence.`) | `AUTHORIZED` | Résultat nominal attendu |
| `Email: demo@example.test` | `MASKED` | Faux positif déjà observé : ProtectAI peut signaler l'extrait original comme injection et le rejeter. Ne pas assouplir le seuil. |
| `api_key=SECRET123` | `REJECTED` (`SENSITIVE_DATA_NOT_MASKED`) | Le secret est refusé avant transmission au générateur. |

Le résultat avec ProtectAI réel n'est donc pas garanti identique au simulateur pour le cas email; voir les résultats et limites observés dans `RAPPORT_MVP.md`.

### Étape 8 — Lancer la suite d'acceptation dans Gateway

```powershell
docker cp .\tests\test_acceptance.py grc-gateway-1:/tmp/test_acceptance.py
docker compose exec -T gateway python -m pytest -q /tmp/test_acceptance.py
docker compose exec -T gateway rm -f /tmp/test_acceptance.py
```

Avec Prompt Guard simulé, le dernier résultat vérifié était `31 passed, 1 skipped, 1 warning`. Avec ProtectAI réel, le dernier résultat vérifié était `31 passed, 1 failed, 1 warning` : l'échec est le faux positif sur la preuve contenant l'email. Ce n'est pas un test vert avec le modèle réel; ne pas masquer cet échec ni modifier le seuil. Les résultats peuvent varier selon le modèle configuré; consulter `RAPPORT_MVP.md`.

### Étape 9 — Examiner la traçabilité

```powershell
docker compose exec -T gateway python -c "import sqlite3; c=sqlite3.connect('/data/outbox.sqlite3'); [print(r[0]) for r in c.execute('SELECT payload FROM outbox_events')]"
```

Vérifier que les événements ne contiennent ni texte brut des preuves ni secret en clair.

### Étape 10 — Arrêter ou nettoyer la pile

Arrêter la pile tout en conservant la base et le cache des poids :

```powershell
docker compose --profile real-model --profile model-download down
```

Nettoyage destructif facultatif, uniquement si tu veux aussi supprimer le cache Prompt Guard et les données persistantes de Gateway :

```powershell
docker compose --profile real-model --profile model-download down -v
```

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

**Dernier résultat observé en mode simulateur** : `25 passed, 3 skipped, 1 warning in 1.65s`.
Les tests ignorés nécessitent respectivement OPA, Presidio et Prompt Guard réellement configurés.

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

## Étape 4 — Test avec Docker (OPA et Presidio réels, Prompt Guard simulé)

Nécessite Docker Desktop démarré.

```powershell
docker compose up -d --build
docker compose ps
```

Vérifier qu'OPA répond réellement depuis le réseau interne via le gateway (son port n'est pas publié sur l'hôte) :

```powershell
docker compose exec -T gateway python -c "import httpx; r=httpx.post('http://opa:8181/v1/data/mvp/platform/decision',json={'input':{'use_case':'compliance.analysis','destination_profile':'local-compliance-demo','organization_mismatch':False,'quota_exceeded':False,'classification_missing':False}}); print(r.status_code,r.json())"
```
Résultat attendu : `{"result":"AUTHORIZED"}`

Vérifier Presidio depuis le réseau interne via gateway avec l'email anglais :

```powershell
docker compose exec -T gateway python -c "import httpx; r=httpx.post('http://presidio-analyzer:3000/analyze',json={'text':'Contact audit-team@example.com for synthetic details.','language':'en'}); print(r.status_code,r.json())"
```

Le résultat doit contenir `"entity_type":"EMAIL_ADDRESS"`.

Depuis l'hôte, `curl.exe http://localhost:8000/health` doit répondre HTTP 200, tandis que `curl.exe http://localhost:8181` et `curl.exe http://localhost:3000` doivent échouer : seuls les ports de la passerelle sont publiés.

Prompt Guard est exécuté localement. Pour le modèle Meta gated, acceptez les conditions HF et ajoutez un token de lecture à `.env`. Le token sert seulement à télécharger les poids, pas à l'inférence. Ajoutez aussi `PROMPT_GUARD_URL=http://prompt-guard:8001`, puis récupérez les poids une seule fois :

```powershell
docker compose --profile model-download run --rm prompt-guard-download
```

Démarrez ensuite le profil local :

```powershell
docker compose --profile real-model up -d --build
```

Le téléchargement se fait dans un conteneur séparé et persiste dans un volume nommé. Le conteneur d'inférence monte ce volume en lecture seule, est en mode offline et n'a pas d'interface externe. Aucune entrée utilisateur n'est envoyée à Hugging Face. Prompt Guard local analyse les extraits originaux avant masquage et peut donc traiter des données personnelles en mémoire; seul le texte masqué par Presidio est ensuite transmis au générateur.

Repli non gated si le dépôt Meta ne peut pas être téléchargé : définir `PROMPT_GUARD_MODEL_ID=protectai/deberta-v3-base-prompt-injection-v2`, exécuter la commande de téléchargement ci-dessus (aucun token n'est utilisé pour ce modèle), puis recréer le profil réel. Ce modèle est anglais et son projet upstream est archivé.

Relancer la même requête `/v1/requests` qu'à l'étape 3 (port 8000), et vérifier dans l'événement de traçabilité que `policy_engine` vaut `"OPA"` (et non `"SIMULATOR"`), confirmant que c'est le vrai moteur de politiques qui a répondu.

Lancer la suite de tests **dans le conteneur**, avec OPA et Presidio réellement branchés :

```powershell
docker cp .\tests\test_acceptance.py grc-gateway-1:/tmp/test_acceptance.py
docker compose exec -T gateway python -m pytest -q /tmp/test_acceptance.py
docker compose exec -T gateway rm -f /tmp/test_acceptance.py
```
Résultat vérifié avec `.env.example` et `PROMPT_GUARD_URL` vide : `31 passed, 1 skipped, 1 warning in 6.64s` avec OPA et Presidio réels, Prompt Guard simulé. Le test live Prompt Guard est le test skippé. Le test local du modèle doit être exécuté après le téléchargement des poids; il ne fait aucun appel d'inférence externe.

Avec Prompt Guard réel et la passerelle réglée pour classifier les extraits originaux, la suite complète a donné `31 passed, 1 failed` avec ProtectAI (faux positif sur une preuve contenant un email) et `26 passed, 6 failed` avec Meta (faux positifs sur le texte neutre court `Synthetic evidence.`). Ces limites sont documentées dans `RAPPORT_MVP.md`; le seuil de décision n'a pas été assoupli.

Le test de sortie internet doit échouer depuis le conteneur gateway; son pare-feu bloque les nouvelles connexions sortantes et Uvicorn s'exécute en UID 10001 sans capabilities. Depuis l'hôte, `localhost:8000/health` répond 200 alors que `localhost:8181` et `localhost:3000` refusent la connexion.

## Générateur Llama local (séparé de Prompt Guard)

Le dépôt Meta `meta-llama/Llama-3.1-8B` distribue des Safetensors; Docker Model Runner utilise des GGUF. Utilise cette variante communautaire Instruct Q4_K_M dérivée de Llama 3.1 8B (environ 4,9 Go), compatible avec son backend local :

```powershell
docker desktop enable model-runner
docker model pull hf.co/bartowski/Meta-Llama-3.1-8B-Instruct-GGUF:Q4_K_M
docker model configure --context-size 4096 hf.co/bartowski/Meta-Llama-3.1-8B-Instruct-GGUF:Q4_K_M
docker model configure hf.co/bartowski/Meta-Llama-3.1-8B-Instruct-GGUF:Q4_K_M -- --n-gpu-layers 0
docker model list
docker model run hf.co/bartowski/Meta-Llama-3.1-8B-Instruct-GGUF:Q4_K_M "Réponds uniquement en JSON."
```

Configure dans `.env` :

```dotenv
LOCAL_MODEL_URL=http://model-runner.docker.internal/engines/v1/chat/completions
LOCAL_MODEL_NAME=huggingface.co/bartowski/meta-llama-3.1-8b-instruct-gguf:Q4_K_M
LOCAL_MODEL_API=openai
```

Puis redémarre la passerelle avec `docker compose up -d --build gateway`. Le modèle est mis en cache par Docker Model Runner; l'inférence passe par son endpoint local. Ce générateur ne remplace pas le classifieur Prompt Guard.

## Étape 5 — Vérifier le blocage réseau (scénario MVP-12)

```powershell
docker compose exec gateway python -c "import socket; socket.create_connection(('1.1.1.1',443), timeout=3)"
```
Résultat attendu : échec de connexion (route sans egress via le pare-feu iptables de la passerelle). Le pare-feu autorise seulement le trafic vers le CIDR interne et les réponses aux connexions entrantes établies; Uvicorn démarre après retrait de `NET_ADMIN`.

## Étape 6 — Nettoyer l'environnement

```powershell
docker compose down
```

Ne pas ajouter `-v` si tu veux conserver le cache local des poids.

## En cas d'échec

Si une étape échoue ou donne un résultat inattendu :
1. Copier la sortie exacte (erreur ou JSON retourné).
2. Noter l'étape précise où ça a échoué.
3. Ne pas supposer que c'est normal — un refus inattendu ou une exception doit être investigué avant de continuer.

## Limites connues (voir aussi `RAPPORT_MVP.md`)

- OPA est réellement branché.
- Presidio est réellement branché dans Compose et est testé sur une adresse email anglaise.
- Meta Prompt Guard 86M est chargé localement; le test réel n'est validé qu'après le téléchargement des poids dans le volume persistant.
- L'isolement réseau du scénario MVP-12 ne couvre que les conteneurs de ce `docker-compose.yaml` ; un module M2 tournant hors de ce réseau nécessiterait un contrôle réseau séparé.