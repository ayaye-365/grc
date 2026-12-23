# Rapport MVP passerelle IA

## Tests exécutés après les corrections

- Suite locale, sans `OPA_URL` : **24 passed, 1 skipped in 2.92s**. Le test ignoré est l'intégration OPA réelle, indisponible dans l'environnement local.
- Suite exécutée dans l'image gateway reconstruite de Docker Compose avec `OPA_URL=http://opa:8181` et OPA réel : **25 passed, 1 warning in 1.87s**.
- Sortie pytest Docker :

```text
.........................                                                [100%]
=============================== warnings summary ===============================
../usr/local/lib/python3.13/site-packages/starlette/testclient.py:37
  /usr/local/lib/python3.13/site-packages/starlette/testclient.py:37: DeprecationWarning: The anyio.abc.BlockingPortal alias is deprecated, use anyio.from_thread.BlockingPortal instead.
    _PortalFactoryType = typing.Callable[[], typing.ContextManager[anyio.abc.BlockingPortal]]

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
25 passed, 1 warning in 1.87s
```

- La configuration Compose indique `internal: true`. Une tentative TCP depuis le conteneur gateway vers `1.1.1.1:443` a retourné `101` (`Network is unreachable`), confirmant l'absence de route de sortie depuis ce conteneur.

## Correspondance des scénarios d'acceptation

| Scénario | Test(s) qui le couvrent |
|---|---|
| MVP-01 — Requête M2 authentifiée et autorisée | `test_mvp01_authenticated_authorized` |
| MVP-02 — Donnée personnelle masquée avant le modèle | `test_mvp02_personal_data_masked` |
| MVP-03 — Secret non masquable refusé | `test_mvp03_secret_rejected` |
| MVP-04 — Classification manquante ou illisible | `test_mvp04_missing_classification_rejected`, `test_mvp04_unrecognized_classification_rejected` |
| MVP-05 — Règle la plus restrictive appliquée | `test_live_opa_platform_allows_organization_rejects` (OPA réel dans la suite Docker), `test_opa_uses_both_policies_and_restrictive_decision` (adaptateur avec réponses simulées) |
| MVP-06 — Injection suspectée dans une preuve | `test_mvp06_injection_rejected` |
| MVP-07 — Référence valide | `test_mvp07_valid_reference_available` |
| MVP-08 — Référence inconnue refusée | `test_mvp08_invalid_reference_rejected` |
| MVP-09 — Contenu actif et lien neutralisés | `test_mvp09_active_content_sanitized` |
| MVP-10 — Panne OPA, Presidio ou Prompt Guard : refus par défaut | `test_mvp10_opa_unavailable_rejects_by_default`, `test_mvp10_presidio_unavailable_rejects_by_default`, `test_mvp10_prompt_guard_unavailable_rejects_by_default`; identité invalide couverte séparément par `test_invalid_token_rejected` |
| MVP-11 — Événements durables, sans valeurs sensibles | `test_mvp11_three_decisions_have_durable_events`, `test_no_sensitive_values_in_outbox` |
| MVP-12 — Appel direct fournisseur bloqué | Configuration `internal: true` du réseau Compose et tentative TCP sortante bloquée (code 101); champs interdits vérifiés via `test_mvp12_request_schema_rejects_provider_urls_and_credentials` |

Le scénario MVP-12 est d'abord un contrôle d'infrastructure réseau, pas un contrôle applicatif. Le réseau `default` Compose est interne et ne fournit pas de route sortante aux conteneurs Gateway/OPA. Le gateway ne reçoit qu'un port entrant publié; aucune clé de fournisseur n'est présente dans le SDK. M2 n'est pas un service de ce Compose : l'isolement de ses processus lorsqu'ils tournent hors du réseau Compose exige une règle de sortie de l'hôte/réseau et n'a pas été testé ici. Le test de schéma n'est pas présenté comme une preuve du blocage réseau.

## Composants réellement testés

| Composant | Statut constaté |
|---|---|
| API / outbox / quota SQLite | Tests de démonstration locaux; aucune base de production |
| OPA | Un test d'intégration réel est conditionnel à `OPA_URL`; le reste de ses tests d'adaptateur peut utiliser des réponses simulées |
| Presidio | Simulateur local; service réel non configuré |
| Prompt Guard 2 | Simulateur local; service réel non configuré |
| Modèle local | Réponse synthétique; service de modèle réel non configuré |
| Source M2 / références | Fixture synthétique; source M2 réelle non connectée |

## Quota

Le compteur SQLite compte les requêtes authentifiées par organisme dans des fenêtres fixes de `QUOTA_WINDOW_SECONDS`. `MAX_REQUESTS_PER_WINDOW` fixe le maximum configurable. Le test `test_quota_rejects_n_plus_one_request` limite temporairement le seuil à deux et vérifie les décisions des trois requêtes ainsi que le code `QUOTA_EXCEEDED` sur la troisième.

## Exécution Docker Compose

Commande exécutée pour la suite dans le conteneur connecté au vrai OPA :

```powershell
docker compose up -d --build
docker cp .\tests\test_acceptance.py grc-gateway-1:/tmp/test_acceptance.py
docker compose exec -T gateway python -m pytest -q /tmp/test_acceptance.py
docker compose exec -T gateway rm -f /tmp/test_acceptance.py
```

Le réseau Compose porte l'alias DNS explicite `opa` pour maintenir la résolution de service sur le réseau interne.
