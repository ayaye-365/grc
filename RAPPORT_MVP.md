# Rapport MVP passerelle IA

## Exécution de validation

Validation effectuée le 2026-12-23 avec Docker Compose.

- `docker compose up -d opa` : OPA 1.6.0 démarré.
- `curl` sur `/v1/data/mvp/platform/decision` : HTTP 200, résultat `AUTHORIZED`.
- `curl` sur `/v1/data/mvp/organization/decision` avec une interdiction organisme : HTTP 200, résultat `REJECTED`.
- `docker compose up -d --build` : gateway et OPA démarrés.
- Gateway `/health` : HTTP 200.
- Requête API de démonstration envoyée au gateway Compose : `AUTHORIZED`, référence valide, trace `DURABLE`.
- Événement SQLite de cette requête : `policy_engine=OPA`, `trace_status=DURABLE`.
- Suite d'acceptation exécutée **dans le conteneur gateway**, avec `OPA_URL=http://opa:8181` et l'instance OPA Compose : **16 passed, 1 warning in 1.25s**.
- Le test réel plateforme autorisée / organisme refusant est inclus dans cette exécution.

L'image gateway utilise Python 3.13 : le premier build basé sur Python 3.15 a échoué car `pydantic-core` n'avait pas de wheel compatible et le compilateur C manquait. Le passage à 3.13 a permis d'utiliser le wheel précompilé et de terminer le build.

## État par composant

| Composant | Implémentation | Validation réellement effectuée |
|---|---|---|
| API FastAPI / SDK M2 | Implémentés | API testée via le gateway Docker Compose et suite d'acceptation |
| Authentification M2 | Jeton partagé de démonstration | Jeton synthétique testé; aucune identité externe réelle |
| OPA | Politiques Rego et adaptateur HTTP branchés par `OPA_URL` | **Vrai OPA 1.6.0 testé** via les deux endpoints, le gateway Compose et les 16 tests |
| Presidio | Adaptateur HTTP et reconnaisseurs synthétiques locaux | **Simulateur local uniquement**; aucun service Presidio configuré ou appelé |
| Prompt Guard 2 | Adaptateur HTTP et détecteur déterministe local | **Simulateur local uniquement**; aucun service Prompt Guard configuré ou appelé |
| Modèle local | Adaptateur HTTP; réponse de démonstration synthétique | **Simulateur local uniquement**; aucun modèle local configuré ou appelé |
| Références M2 | Fixture de références synthétiques | Fixture locale uniquement; aucune source M2 réelle |
| Outbox / journal | Outbox SQLite; livraison HTTP optionnelle | Persistance et trace testées dans le conteneur; aucun service externe de journalisation configuré |

## Scénarios MVP

Les scénarios MVP-01 à MVP-12 ont été exécutés dans le conteneur gateway alors qu'il était configuré vers le vrai service OPA Compose. Les contrôles sans service externe configuré (Presidio, Prompt Guard et modèle) sont restés simulés. Le test supplémentaire de combinaison plateforme/organisme a interrogé le vrai OPA et confirmé `AUTHORIZED` côté plateforme, `REJECTED` côté organisme, puis `REJECTED` au résultat combiné.

Commande reproductible depuis PowerShell, après `docker compose up -d --build` :

```powershell
docker cp .\tests\test_acceptance.py grc-gateway-1:/tmp/test_acceptance.py
docker compose exec -T gateway python -m pytest -q /tmp/test_acceptance.py
docker compose exec -T gateway rm -f /tmp/test_acceptance.py
```
