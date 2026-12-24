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

Sans les URL réelles, les composants utilisent leurs simulateurs locaux et les événements de traçabilité l'indiquent. `DEMO_MODE=true` autorise uniquement les simulateurs réservés à la démonstration.

## Démarrage avec OPA

Compose configure la passerelle avec `OPA_URL=http://opa:8181` et démarre le serveur OPA avec les politiques Rego du dossier `policies/`.
Compose sépare l'accès hôte et les services internes. OPA, Presidio et Prompt Guard sont uniquement sur `internal-services` (`internal: true`) et n'ont aucun port publié. La passerelle est aussi reliée à `host-access` pour publier son port 8000; son pare-feu iptables bloque les nouvelles connexions sortantes hors du CIDR interne et DNS local, et autorise les réponses aux connexions entrantes déjà établies. L'entrypoint retire ensuite `NET_ADMIN` et lance Uvicorn sans privilèges root. Ainsi l'hôte peut joindre la passerelle, mais pas les services internes, et la passerelle ne peut pas initier une connexion Internet.

```powershell
docker compose up -d --build
docker compose ps
```

Vérification de la politique plateforme depuis le réseau interne, via le conteneur gateway (OPA n'est pas publié sur l'hôte) :

```powershell
docker compose exec -T gateway python -c "import httpx; r=httpx.post('http://opa:8181/v1/data/mvp/platform/decision',json={'input':{'use_case':'compliance.analysis','destination_profile':'local-compliance-demo','organization_mismatch':False,'quota_exceeded':False,'classification_missing':False}}); print(r.status_code,r.json())"
```

L'adaptateur interroge séparément les politiques plateforme et organisme. Il combine leurs décisions selon l'ordre `REJECTED > MASKED > AUTHORIZED`. L'événement conserve la source `OPA`, `SIMULATOR`, `OPA_ERROR` ou `NOT_USED`.

## Démarrage avec Presidio et Prompt Guard local

Compose démarre Presidio Analyzer sur `presidio-analyzer:3000`. Prompt Guard utilise le modèle local `meta-llama/Prompt-Guard-86M` par défaut, chargé sur CPU depuis un volume cache persistant. L'inférence ne contacte aucun service Hugging Face. Le simulateur reste actif tant que `PROMPT_GUARD_URL` n'est pas configuré.

Quand le profil réel est actif, Prompt Guard classifie localement les extraits originaux avant masquage; il peut donc traiter des données personnelles en mémoire. Presidio masque ensuite ces données, et seul le texte masqué est transmis au générateur. Aucun texte de requête n'est envoyé à Hugging Face.

```powershell
Copy-Item .env.example .env
docker compose up -d --build
docker compose ps
```

Presidio détecte les entités anglaises. Les expressions locales françaises/arabes complètent ces résultats dans `app/adapters.py`; elles ne remplacent pas Presidio.

Le modèle Meta est gated. Après acceptation des conditions, place un token de lecture HF récent dans `.env` (jamais dans Git). Ce token sert uniquement au téléchargement initial :

```dotenv
HF_TOKEN=your-fresh-read-token
PROMPT_GUARD_MODEL_ID=meta-llama/Prompt-Guard-86M
PROMPT_GUARD_URL=http://prompt-guard:8001
```

Télécharge les poids une seule fois dans le volume persistant :

```powershell
docker compose --profile model-download run --rm prompt-guard-download
```

Puis démarre le modèle local :

```powershell
docker compose --profile real-model up -d --build
```

Le service `prompt-guard` monte le volume en lecture seule, active le mode offline et charge `transformers.pipeline()` sur CPU. Seul le service de téléchargement ponctuel possède une interface avec sortie réseau; le service d'inférence reste sur le réseau Compose interne et ne reçoit pas `HF_TOKEN`. Si les poids locaux manquent, `/health` renvoie 503 et les requêtes échouent fermées. La source de traçabilité du modèle est `PROMPT_GUARD_LOCAL`; celle du simulateur reste `SIMULATOR`.

Si l'accès Meta ou le téléchargement local échoue, le modèle non gated ProtectAI peut servir de repli local :

```dotenv
PROMPT_GUARD_MODEL_ID=protectai/deberta-v3-base-prompt-injection-v2
```

Relance le téléchargement avec le même service ponctuel, puis recrée le profil réel. Cette alternative est en anglais et son dépôt upstream est archivé; évalue ses limites avant usage.

## Appel API

L'API est publiée sur toutes les interfaces de l'hôte au port 8000 (`0.0.0.0:8000`). Le contrôle `/health` doit répondre depuis PowerShell; les ports OPA et Presidio restent inaccessibles depuis l'hôte :

```powershell
curl.exe -i http://localhost:8000/health
curl.exe --max-time 3 http://localhost:8181
curl.exe --max-time 3 http://localhost:3000
```

Le premier appel doit répondre HTTP 200; les deux suivants doivent échouer à la connexion.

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

La suite locale utilise les simulateurs pour les composants sans URL configurée. `test_live_presidio_analyzer_detects_english_email` s'exécute uniquement si `PRESIDIO_ANALYZER_URL` est configuré. `test_live_prompt_guard_model_detects_injection` s'exécute si `PROMPT_GUARD_URL` est configuré et vérifie l'inférence locale depuis le volume cache.

Pour exécuter la suite dans le conteneur gateway démarré par Compose :

```powershell
docker cp .\tests\test_acceptance.py grc-gateway-1:/tmp/test_acceptance.py
docker compose exec -T gateway python -m pytest -q /tmp/test_acceptance.py
docker compose exec -T gateway rm -f /tmp/test_acceptance.py
```

La configuration Compose par défaut active OPA et Presidio réels, et laisse Prompt Guard en simulateur. Le profil `real-model` démarre l'inférence locale; les poids doivent déjà être présents dans le volume. Le profil `model-download` est le seul à accéder au réseau externe, uniquement pour récupérer les poids.

## Quotas

Le compteur SQLite est partagé par organisme et par fenêtre fixe. Chaque requête authentifiée est comptée avant le traitement; la requête N+1 est refusée avec `QUOTA_EXCEEDED`. Les paramètres positifs se règlent avec `MAX_REQUESTS_PER_WINDOW` et `QUOTA_WINDOW_SECONDS` (défaut de démonstration : 60 requêtes par 60 secondes). La table des compteurs est stockée dans la même base SQLite que l'outbox.

## Appels directs aux fournisseurs (MVP-12)

Le schéma de requête rejette les champs explicites d'URL de fournisseur/modèle et de credentials (par exemple `provider_url`, `model_url`, `api_key` ou `secret_key`); le SDK ne contient pas de clé fournisseur. OPA, Presidio et Prompt Guard restent sur `internal-services`, sans ports publiés. La passerelle est multiréseau uniquement pour recevoir le trafic hôte sur 8000 et joindre les services internes; son pare-feu limite les sorties au CIDR interne, au DNS Docker et aux réponses établies. `NET_ADMIN` n'est accordé qu'à l'entrypoint, puis supprimé avant le lancement d'Uvicorn. Le profil de téléchargement de modèles est une tâche ponctuelle séparée avec egress; il ne reçoit aucune donnée de requête.

M2 n'est pas un service de ce fichier Compose. S'il s'exécute hors de ce réseau, Compose ne contrôle pas ses sorties : l'hôte ou le réseau de déploiement doit alors appliquer sa propre règle de sortie restrictive. Le MVP ne prétend pas avoir testé une tentative d'accès direct depuis un processus M2 absent.

## Adaptateurs et limites

- OPA : vrai service lorsque `OPA_URL` est configuré; sinon simulateur local uniquement si `DEMO_MODE=true`.
- Presidio : `PRESIDIO_ANALYZER_URL`; sinon reconnaisseurs synthétiques locaux en mode démo. Les événements indiquent `PRESIDIO`, `PRESIDIO_ERROR` ou `SIMULATOR`, ainsi que le complément `REGEX_FR_AR`.
- Prompt Guard : simulateur déterministe par défaut; le profil réel exécute localement `transformers.pipeline()` en CPU à partir du volume persistant. `HF_TOKEN` n'est fourni qu'au téléchargement initial, jamais au service d'inférence. Les événements indiquent `SIMULATOR`, `PROMPT_GUARD_LOCAL` ou `PROMPT_GUARD_ERROR`.
- Modèle local : `LOCAL_MODEL_URL`, `LOCAL_MODEL_NAME` et `LOCAL_MODEL_API`; sinon réponse synthétique en mode démo.
- Journal : `JOURNAL_URL`; sinon les événements restent durablement dans l'outbox SQLite.
- L'identité de démonstration est simulée par un jeton partagé explicitement configuré.
- Les classifications et références sont des fixtures synthétiques.
- Les simulateurs ne garantissent pas une détection exhaustive et ne constituent pas des intégrations production.

## Générateur local Docker Model Runner

Le générateur Llama est indépendant du détecteur Prompt Guard. Le dépôt Meta `meta-llama/Llama-3.1-8B` distribue des poids Safetensors; Docker Model Runner utilise des fichiers GGUF. La configuration ci-dessous utilise une variante communautaire Instruct Q4_K_M, dérivée de Llama 3.1 8B, d'environ 4,9 Go.

Active Docker Model Runner dans Docker Desktop, puis télécharge et vérifie le modèle localement :

```powershell
docker desktop enable model-runner
docker model pull hf.co/bartowski/Meta-Llama-3.1-8B-Instruct-GGUF:Q4_K_M
docker model configure --context-size 4096 hf.co/bartowski/Meta-Llama-3.1-8B-Instruct-GGUF:Q4_K_M
docker model configure hf.co/bartowski/Meta-Llama-3.1-8B-Instruct-GGUF:Q4_K_M -- --n-gpu-layers 0
docker model list
docker model run hf.co/bartowski/Meta-Llama-3.1-8B-Instruct-GGUF:Q4_K_M "Réponds uniquement en JSON."
```

Configure ensuite `.env` pour que la passerelle joigne l'API locale du runner :

```dotenv
LOCAL_MODEL_URL=http://model-runner.docker.internal/engines/v1/chat/completions
LOCAL_MODEL_NAME=huggingface.co/bartowski/meta-llama-3.1-8b-instruct-gguf:Q4_K_M
LOCAL_MODEL_API=openai
```

Recrée la passerelle avec `docker compose up -d --build gateway`. Le modèle est téléchargé une seule fois dans le cache Docker Model Runner; les requêtes d'inférence restent locales. Ce générateur ne remplace pas Prompt Guard et aucun token Hugging Face n'est transmis à l'API locale.
