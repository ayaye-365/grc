# Rapport MVP

## Statut

Exécution locale effectuée le 2026-12-23.

Résultat: **14 tests réussis**, dont les scénarios MVP-01 à MVP-12.

## Composants

| Composant | Statut |
|---|---|
| API FastAPI / SDK M2 | Implémenté |
| Authentification de service | Simulée par jeton configuré |
| OPA | Politique Rego fournie; adaptateur HTTP disponible; démonstration locale simulée |
| Presidio | Adaptateur HTTP disponible; reconnaisseurs synthétiques locaux en mode démo |
| Prompt Guard | Adaptateur HTTP disponible; détecteur synthétique local en mode démo |
| Modèle local | Adaptateur HTTP disponible; réponse synthétique locale en mode démo |
| Source M2 | Fixture locale synthétique |
| Outbox SQLite / journal | Implémenté; livraison HTTP optionnelle |

## Résultats observés

```text
14 passed in 1.79s
```

Les deux tests supplémentaires couvrent la neutralisation des contenus actifs/liens et l’absence de valeurs sensibles dans l’outbox.

Vérification HTTP locale: le service a démarré sur le port alternatif `8010` et l’endpoint `/health` a retourné `{"status":"ok"}`. Le port `8000` était déjà occupé par un processus existant sur l’environnement partagé.
