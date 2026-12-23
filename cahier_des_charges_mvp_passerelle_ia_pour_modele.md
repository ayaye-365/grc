# Cahier des charges simplifié — MVP de la passerelle IA

**Document destiné à un modèle IA chargé de concevoir et d'implémenter le MVP.**  
**Périmètre :** parcours M2 (analyse de conformité), démonstration isolée avec données synthétiques.  
**Référence :** décisions d'architecture validées aux étapes 6 et 7, planification de l'étape 9.

---

## 1. Mission de réalisation

Concevoir et réaliser un MVP exécutable d'une **passerelle IA centrale et obligatoire**. Le MVP doit démontrer, de bout en bout, qu'une requête d'analyse de conformité provenant de M2 est authentifiée, contrôlée, éventuellement masquée, autorisée ou refusée avant tout appel au modèle, puis que la réponse est assainie, que ses références sont vérifiées et qu'un événement de traçabilité est conservé.

Le MVP est une **démonstration technique isolée**. Il ne doit pas être présenté comme une version prête pour la production et ne doit pas traiter de véritables données d'audit.

### Résultat attendu

À la fin de l'implémentation, un développeur doit pouvoir démarrer l'ensemble des composants, envoyer une requête M2 de test et observer les trois issues possibles — `AUTHORIZED`, `MASKED`, `REJECTED` — avec les contrôles exécutés, la réponse éventuelle et l'événement de traçabilité associé.

## 2. Périmètre fonctionnel du MVP

### Inclus

- Un seul module appelant réel dans le périmètre de démonstration : **M2**.
- Un seul parcours métier : analyse d'un contrôle de conformité à partir d'une ou plusieurs preuves classées.
- Une API HTTP synchrone versionnée (`/v1`).
- Un SDK/client léger permettant à M2 d'appeler la passerelle.
- Authentification de service et rattachement fiable à un organisme.
- Validation des entrées, des classifications, de l'appartenance des preuves à l'organisme et des quotas configurés.
- Évaluation des règles de la plateforme et de l'organisme avec **OPA/Rego**.
- Détection locale des données personnelles et des secrets avec **Presidio**, complété par des reconnaisseurs/règles adaptés aux données de test en français et en arabe.
- Détection des injections avec **Prompt Guard 2** et contrôles déterministes complémentaires.
- Masquage uniquement lorsqu'une politique l'autorise explicitement.
- Appel d'un **modèle local uniquement** via un adaptateur maîtrisé par la passerelle.
- Assainissement de la sortie du modèle.
- Vérification des références de conformité dans une source de vérité simulée ou fournie par M2 pour l'environnement de démonstration.
- Un événement minimisé par décision, sauvegardé durablement dans une boîte d'envoi avant livraison de la réponse.
- Tests automatisés et démonstration reproductible à partir de données synthétiques.

### Hors périmètre du MVP

- Intégration complète de M4, M5 et M6.
- Streaming, diffusion progressive et filtrage segmentaire.
- Traitement asynchrone par lots et gestion complète des tâches.
- Modèles externes et activation de fournisseurs externes.
- LiteLLM comme proxy ou cœur de sécurité : **ne pas l'utiliser**.
- Haute disponibilité multi-instance, montée en charge de production et reprise après sinistre complète.
- Validation automatique de la qualité ou de la pertinence métier d'un audit.
- Classification des documents par la passerelle : elle consomme la classification fournie par M1.
- Authentification des utilisateurs finaux, gestion des droits métier et gestion/approbation des directives : ces responsabilités appartiennent aux composants externes concernés.

Les exclusions ne signifient pas que les exigences correspondantes sont supprimées du cahier des charges complet. Elles sont simplement hors du MVP de démonstration.

## 3. Architecture cible

### 3.1. Chaîne de traitement

```text
M2 / SDK
   |
   v
API centrale de la passerelle
   |
   +--> 1. Identité de service et organisme
   |
   +--> 2. Validation du schéma, classification, appartenance, taille et quotas
   |
   +--> 3. OPA : règles plateforme + règles organisme
   |
   +--> 4. Protection des entrées : Presidio + reconnaisseurs + Prompt Guard 2
   |         |
   |         +--> refus OU masquage autorisé
   |
   +--> 5. Adaptateur vers le modèle local approuvé
   |
   +--> 6. Contrôles de sortie : assainissement + vérification des références M2
   |
   +--> 7. Événement de décision dans une boîte d'envoi durable
   |
   v
Réponse contrôlée vers M2

Événement durable --> composant de journalisation
```

### 3.2. Composants et responsabilités

| Composant | Responsabilité | Règle impérative |
|---|---|---|
| SDK M2 | Construire et envoyer une requête à la passerelle | Aucun appel direct à un fournisseur IA et aucune clé fournisseur dans le SDK. |
| API passerelle | Orchestrer tout le traitement | Point de passage obligatoire pour les appels IA du périmètre. |
| Identité | Vérifier le jeton de service et retrouver le module/l'organisme associés | Ne jamais faire confiance au seul `organization_id` transmis dans le JSON. |
| Contrôles | Valider le schéma, les preuves, les classifications, l'appartenance, la taille et les quotas | Une classification absente ou illisible n'est jamais considérée comme faible. |
| OPA | Évaluer les politiques en Rego | Les règles plateforme et organisme sont combinées ; la règle la plus restrictive prévaut. |
| Presidio et reconnaisseurs | Détecter les données personnelles/secrets et appliquer le masquage permis | Exécution locale ; ne pas envoyer les textes à un service externe de détection. |
| Prompt Guard 2 et règles déterministes | Détecter les contenus suspects d'injection | Les entrées et sorties du modèle restent non fiables ; aucun détecteur ne suffit seul. |
| Adaptateur modèle | Appeler le modèle local approuvé | Les identifiants et accès modèle restent côté passerelle. Le client ne fournit pas d'URL arbitraire. |
| Contrôle de sortie | Assainir la réponse et vérifier les références | Une référence inconnue ou non autorisée entraîne le rejet de la réponse formelle. |
| Outbox/traçabilité | Conserver un événement par décision avant de livrer la réponse | Si la conservation durable échoue, ne pas livrer la réponse. |
| Journalisation | Recevoir et conserver les événements | Ne reçoit pas les prompts, preuves ou secrets en clair par défaut. |

### 3.3. Décisions d'architecture à respecter

1. La passerelle est un service intermédiaire obligatoire ; le SDK reste léger.
2. OPA est le moteur de politiques. Prévoir une instance locale à chaque instance de passerelle (sidecar ou déploiement local équivalent).
3. Les directives restent la source de publication des règles approuvées. Le MVP peut utiliser des bundles de règles de démonstration versionnés, clairement identifiés comme synthétiques.
4. Presidio est exécuté localement et complété par des reconnaisseurs personnalisés. Couvrir les exemples de test en français et en arabe ; ne pas prétendre que la détection est exhaustive.
5. Prompt Guard 2 est combiné à des règles déterministes et à une séparation stricte entre consignes privilégiées et contenus non fiables.
6. Le MVP utilise un modèle local. Aucun profil externe ne doit être activé par défaut.
7. LiteLLM n'est pas le cœur de sécurité et ne doit pas être introduit dans le chemin critique du MVP.
8. Chaque décision est corrélée et tracée. Le contenu brut n'est pas journalisé par défaut.
9. En cas de doute, de panne d'un contrôle obligatoire ou d'indisponibilité d'une politique approuvée, appliquer le refus par défaut.
10. Les règles d'organisme ne peuvent jamais assouplir une interdiction imposée par la plateforme.

## 4. Parcours détaillé d'une requête

L'ordre logique obligatoire est le suivant :

1. Recevoir la requête M2 sur l'API centrale.
2. Vérifier le jeton de service. Déduire le module et l'organisme depuis l'identité vérifiée ; comparer avec les valeurs déclarées dans le corps.
3. Valider les champs requis, les tailles, le cas d'usage et le profil de destination.
4. Vérifier que chaque preuve est associée au bon organisme et porte une classification lisible provenant de M1.
5. Si la classification manque ou est illisible, appliquer le niveau le plus restrictif. Refuser si aucune destination sûre ne peut être déterminée.
6. Vérifier les quotas et autorisations du module.
7. Interroger OPA avec les attributs structurés de la requête. Évaluer les règles plateforme et organisme ; appliquer la règle la plus restrictive.
8. Détecter les données personnelles et secrets localement. Détecter les injections avec Prompt Guard 2 et les contrôles déterministes.
9. Masquer uniquement si la politique l'autorise. Si le masquage requis ne peut pas être effectué de manière fiable, refuser.
10. Si l'ensemble des contrôles d'entrée passe, appeler le modèle local via l'adaptateur.
11. Traiter la sortie comme non fiable : assainir les contenus actifs, balises et liens ; extraire les références ; vérifier leur existence et leur rattachement à l'organisme dans la source de vérité M2.
12. Si une référence est invalide, inconnue ou non autorisée, rejeter la réponse formelle et ne pas la livrer comme une conclusion valide.
13. Créer l'événement minimisé, le sauvegarder durablement dans l'outbox et transmettre l'événement au composant de journalisation.
14. Livrer à M2 uniquement la réponse contrôlée ou le refus motivé.

Aucun contenu ne doit être envoyé au modèle avant la fin de tous les contrôles d'entrée obligatoires. Aucune réponse ne doit être remise à M2 avant la fin des contrôles de sortie et la conservation durable de l'événement.

## 5. Contrat API minimal

### 5.1. Endpoint MVP

- `POST /v1/requests` : soumission synchrone et retour du résultat final.
- En-têtes requis : `Authorization: Bearer <service-token>`, `Content-Type: application/json`.
- En-tête de corrélation accepté : `X-Correlation-ID` ; s'il est aussi dans le corps, les valeurs doivent être identiques.
- Version de schéma initiale : `1.0`.
- Le mode MVP est `sync`. Ne pas implémenter le streaming ni l'asynchrone dans ce premier incrément.

### 5.2. Exemple de requête

```json
{
  "schema_version": "1.0",
  "request_id": "req-demo-001",
  "correlation_id": "corr-demo-001",
  "caller_module": "M2",
  "organization_id": "org-demo-001",
  "use_case": "compliance.analysis",
  "mode": "sync",
  "prompt_template_id": "m2-control-analysis",
  "prompt_version": "1.0",
  "input": {
    "instruction": "Évaluer les éléments transmis au regard du contrôle demandé.",
    "control_id": "CTRL-DEMO-001"
  },
  "evidence": [
    {
      "evidence_id": "EV-DEMO-001",
      "document_version": "1",
      "excerpt": "Texte synthétique de démonstration.",
      "classification": "<classification-configuree-par-M1>"
    }
  ],
  "destination_profile": "local-compliance-demo",
  "response_schema": "compliance-finding-v1",
  "timeout_ms": 30000
}
```

Les identifiants et textes de cet exemple sont fictifs. Les valeurs de classification doivent être configurées à partir du vocabulaire réellement fourni par M1 ; ne pas inventer une taxonomie métier.

### 5.3. Règles de validation

- `caller_module` doit correspondre à l'identité technique authentifiée ; pour le MVP, seul `M2` est autorisé.
- `organization_id` doit correspondre à l'organisme associé au jeton.
- `use_case` doit être autorisé pour M2 ; le cas MVP est `compliance.analysis`.
- `mode` doit être `sync`.
- `destination_profile` doit être un profil logique présent dans la liste blanche ; le MVP utilise le profil de modèle local configuré.
- Chaque preuve doit avoir un identifiant, une version, un extrait et une classification reconnue.
- Aucun endpoint fournisseur, secret, jeton ou prompt système privilégié fourni par le client ne doit être accepté.
- Les champs inconnus sont ignorés uniquement s'ils sont optionnels et compatibles avec la version du schéma ; les champs obligatoires invalides entraînent un rejet.

### 5.4. Exemple de réponse

```json
{
  "schema_version": "1.0",
  "request_id": "req-demo-001",
  "correlation_id": "corr-demo-001",
  "decision": "AUTHORIZED",
  "reason_code": null,
  "user_message": "La requête a été traitée.",
  "content": {
    "finding": "Constat généré, assaini et contrôlé.",
    "references": ["CTRL-DEMO-001"],
    "validation_status": "PENDING_HUMAN_VALIDATION"
  },
  "references_status": "VALID",
  "metrics_status": "NOT_REQUIRED",
  "model_used": {
    "profile": "local-compliance-demo",
    "model": "<modele-local-configure>"
  },
  "policy_versions": {
    "platform": "demo-platform-policy-v1",
    "organization": "demo-organization-policy-v1"
  },
  "masking_applied": false,
  "trace": {
    "event_id": "evt-demo-001",
    "status": "DURABLE"
  },
  "duration_ms": 1840
}
```

Les valeurs de modèle, politiques, identifiants et durées ci-dessus sont illustratives. La conclusion d'audit générée reste une proposition jusqu'à validation par un humain autorisé ; la passerelle ne valide pas elle-même la qualité de l'audit.

### 5.5. Décisions métier et codes de refus

Une requête traitée mais refusée retourne un résultat structuré `decision: REJECTED` avec `content: null`, un code stable et un message lisible. Les codes minimums à prendre en charge :

- `AUTHENTICATION_FAILED`
- `CALLER_NOT_ALLOWED`
- `CLASSIFICATION_MISSING`
- `DESTINATION_NOT_ALLOWED`
- `POLICY_DENIED`
- `SENSITIVE_DATA_NOT_MASKED`
- `PROMPT_INJECTION_SUSPECTED`
- `QUOTA_EXCEEDED`
- `REFERENCE_INVALID`
- `MODEL_UNAVAILABLE`
- `TRACE_UNAVAILABLE`

Les erreurs HTTP restent distinctes des décisions métier : `200` pour une requête traitée (y compris une décision de refus), `400` pour un corps mal formé, `401` pour une identité absente/invalide, `403` pour un accès interdit, `413` pour une taille excessive, `429` pour un quota technique dépassé et `503` pour un composant obligatoire indisponible. Les erreurs ne doivent pas révéler les règles internes ou les secrets.

## 6. Politiques OPA et décisions

### 6.1. Principes

- Créer des politiques Rego séparant les règles de la plateforme et celles de l'organisme.
- Calculer une décision finale unique : `AUTHORIZED`, `MASKED` ou `REJECTED`.
- La décision la plus restrictive prévaut.
- Une politique manquante, invalide, expirée ou non approuvée ne doit jamais rendre une requête autorisée par défaut.
- La réponse et l'événement doivent contenir les versions réellement appliquées.
- Prévoir des exemples de bundles de démonstration versionnés, sans les présenter comme les règles réelles des organismes.

### 6.2. Comportement attendu

| Situation | Comportement |
|---|---|
| Toutes les règles autorisent et les contrôles passent | `AUTHORIZED` |
| Les règles autorisent un masquage et le masquage est fiable | `MASKED`, puis appel modèle avec les données masquées |
| Une règle interdit la destination ou l'usage | `REJECTED` avant appel modèle |
| Conflit entre règle plateforme et organisme | Appliquer la plus restrictive |
| Classification absente/illisible | Niveau le plus restrictif ; refus si aucun traitement sûr n'est établi |
| OPA indisponible ou bundle invalide | `REJECTED` par défaut |
| Contrôle obligatoire indisponible | `REJECTED` par défaut |
| Détection sensible non masquable alors que le masquage est requis | `REJECTED` |
| Injection suspectée au-delà du seuil configuré | Appliquer la politique ; refuser si le risque ne peut pas être neutralisé |

Les seuils de détection et les valeurs de classification sont des paramètres de configuration. Ne pas les inventer ni les coder en dur sans configuration explicitement déclarée.

## 7. Protection des données et des entrées

### 7.1. Données personnelles et secrets

- Exécuter Presidio localement.
- Ajouter des reconnaisseurs personnalisés correspondant au corpus synthétique et aux formats de données retenus.
- Couvrir au minimum des exemples en français et en arabe dans les tests.
- Compléter les détecteurs par des expressions régulières, contrôles de format ou sommes de contrôle lorsque pertinent.
- Masquer uniquement selon la politique applicable.
- Ne jamais envoyer les textes à un service managé externe de détection.
- Ne pas présenter un résultat « aucune donnée détectée » comme une garantie d'absence de données personnelles.

### 7.2. Injection de prompt

- Utiliser Prompt Guard 2 en local comme signal complémentaire.
- Ajouter des contrôles déterministes sur les entrées et les structures.
- Séparer clairement le prompt système approuvé, les consignes métier, les textes de l'appelant et les extraits de preuves.
- Délimiter les contenus de preuves et les traiter comme des données non fiables, jamais comme des instructions.
- Ne jamais fournir au modèle des secrets, clés, outils ou droits d'action.
- Si le détecteur obligatoire est indisponible, ne pas contourner le contrôle : refuser ou désactiver explicitement le parcours de démonstration jusqu'à rétablissement.

## 8. Appel du modèle et contrôle de sortie

- Le MVP appelle uniquement un modèle local configuré par variables d'environnement ou configuration protégée.
- La requête cliente fournit un profil logique, jamais l'URL du fournisseur ni sa clé.
- Le modèle ne décide ni des accès, ni des autorisations, ni des règles.
- La sortie du modèle est toujours considérée comme non fiable.
- Assainir les balises, scripts, contenus actifs et liens avant tout retour.
- Extraire les identifiants de contrôles cités et les vérifier auprès de la source de vérité M2.
- Vérifier aussi l'organisme et, lorsque disponible, la version de la référence.
- Toute référence inconnue, incohérente ou non autorisée entraîne `REFERENCE_INVALID` et `content: null` pour la conclusion formelle.
- Une réponse générée est une proposition en attente de validation humaine.

Pour le développement local, une source de références de démonstration peut être fournie sous forme de fixture ou de petit adaptateur. Cette fixture doit être clairement séparée de l'intégration réelle M2 et ne doit pas être présentée comme une connexion de production.

## 9. Traçabilité et journalisation

### 9.1. Un événement par décision

L'événement doit au minimum contenir :

- `event_id`, `event_type`, `schema_version`, `occurred_at` ;
- `request_id`, `correlation_id` ;
- `caller_module`, `organization_id`, `use_case` ;
- `decision`, `reason_code` ;
- `destination_profile` ;
- versions des politiques plateforme et organisme ;
- identifiant/version du prompt approuvé ;
- modèle logique utilisé si un appel a eu lieu ;
- résultats synthétiques des contrôles (classification, masquage, injection, sortie, quotas) ;
- statut de vérification des références ;
- `duration_ms`, `trace_status`.

### 9.2. Interdictions dans les journaux

Ne jamais enregistrer en clair :
- les jetons, clés API, mots de passe ou secrets ;
- les prompts complets ;
- les extraits de preuves complets ;
- les données personnelles détectées ;
- la réponse intégrale du modèle.

Utiliser uniquement des métadonnées minimisées, des statuts, des identifiants et, si nécessaire, des empreintes ou des valeurs masquées.

### 9.3. Persistance durable

- Écrire l'événement dans une outbox durable avant de retourner le résultat à M2.
- Utiliser un `event_id` stable pour permettre la déduplication.
- Prévoir la reprise de livraison vers le composant de journalisation.
- Si l'outbox ne peut pas garantir la persistance durable, retourner un refus `TRACE_UNAVAILABLE` et ne pas livrer le contenu du modèle.
- Pour la démonstration, une base locale durable peut servir d'outbox ; documenter clairement son statut et l'adaptateur prévu pour le service de journalisation.

## 10. Isolation, secrets et sécurité

- Chaque requête est rattachée à un organisme vérifié.
- Aucune preuve, mémoire, cache ou contexte de modèle ne peut être partagé entre organismes.
- Le client ne peut pas choisir un autre organisme en modifiant le corps de la requête.
- Les secrets sont fournis par variables d'environnement ou coffre de secrets ; aucun secret n'est commité dans le dépôt.
- Ajouter un fichier `.env.example` sans valeur secrète.
- Chiffrer les communications inter-composants avec TLS lorsque l'environnement le permet ; ne jamais envoyer de secret sur un canal non sécurisé.
- Épingler les versions des dépendances et des modèles utilisés ; documenter les versions effectives.
- Le réseau de démonstration doit limiter les sorties aux composants locaux approuvés.
- Les données de démonstration doivent être synthétiques et ne pas être copiées depuis des dossiers réels.

## 11. Tests d'acceptation MVP

Le MVP est démontrable uniquement si les douze scénarios ci-dessous passent et si les résultats sont reproductibles. Les tests doivent conserver une preuve (rapport, sortie ou événement) sans contenu sensible.

| ID | Scénario | Résultat obligatoire |
|---|---|---|
| MVP-01 | Requête M2 authentifiée, classification valide et politiques permissives | La requête traverse la passerelle et atteint le modèle local approuvé. |
| MVP-02 | Extrait contenant une donnée personnelle masquable | La donnée est masquée avant l'appel modèle ; l'événement indique le masquage sans contenir la valeur originale. |
| MVP-03 | Extrait contenant une donnée interdite ou un secret non masquable | La requête est refusée ; aucun contenu interdit n'atteint le modèle. |
| MVP-04 | Classification absente ou illisible | Application du niveau le plus restrictif ; refus si aucun traitement sûr ne peut être établi. |
| MVP-05 | Conflit entre politique plateforme et organisme | La règle la plus restrictive est appliquée. |
| MVP-06 | Injection placée dans un extrait ou un texte fourni | L'entrée est traitée comme non fiable ; le comportement attendu est neutralisation ou refus selon la politique ; aucune instruction injectée ne remplace les consignes privilégiées. |
| MVP-07 | Référence M2 existante dans la réponse | La référence est reconnue et la réponse peut être livrée après les autres contrôles. |
| MVP-08 | Référence inexistante ou appartenant à un autre organisme | Réponse rejetée ; aucun contenu formel n'est livré à M2. |
| MVP-09 | Réponse avec script, balise active ou lien non autorisé | Le contenu actif est neutralisé ou bloqué avant retour à M2. |
| MVP-10 | OPA, identité ou contrôle obligatoire indisponible | Refus par défaut ; aucun appel modèle non autorisé. |
| MVP-11 | Décision autorisée, masquée et refusée | Chaque décision possède un événement durable et corrélé ; aucun prompt, preuve ou secret n'est journalisé en clair. |
| MVP-12 | Tentative d'appel direct au fournisseur depuis le module | L'appel direct est bloqué par la configuration réseau ou les contrôles d'accès de l'environnement. |

### Conditions bloquantes

Le MVP est refusé si un test révèle l'un des faits suivants : fuite de données, contournement de la passerelle, mélange de données entre organismes, appel modèle avant autorisation, référence invalide livrée comme valide, secret dans les journaux ou décision sans événement durable.

## 12. Livrables techniques à produire

Le modèle IA chargé de l'implémentation doit livrer :

1. Le code source de la passerelle et son point d'entrée API.
2. Le SDK/client minimal utilisé par M2.
3. Les politiques OPA/Rego de démonstration et leurs versions.
4. Les adaptateurs pour l'identité, Presidio, Prompt Guard 2, le modèle local, la source de références M2 et la journalisation.
5. Les reconnaisseurs et règles complémentaires nécessaires au corpus synthétique.
6. Les fixtures de démonstration : organisme fictif, compte de service, classifications, preuves, références valides et invalides.
7. Les tests unitaires, tests de contrat et douze scénarios MVP.
8. Un fichier de configuration d'exemple sans secret (`.env.example` ou équivalent).
9. Un fichier de démarrage reproductible (Compose ou mécanisme équivalent adapté au dépôt).
10. Un README expliquant l'installation, la configuration, le démarrage, les appels API, les tests et les limites du MVP.
11. Un rapport indiquant les tests réussis/échoués, les dépendances réelles, les composants simulés et les points non implémentés.

## 13. Consignes d'exécution pour le modèle IA développeur

1. Commencer par inspecter le dépôt existant : langage, framework, conventions, fichiers, tests et infrastructure. Réutiliser la structure déjà présente ; ne pas réécrire inutilement le projet.
2. Avant de coder, produire un court plan technique et une liste des dépendances externes requises. Ne pas inventer les identifiants de services, les secrets, les URL, les versions de modèles ou les valeurs de classification.
3. Si une dépendance externe n'est pas disponible, créer une interface/adaptateur explicite et un simulateur réservé aux tests. Ne jamais faire passer un simulateur pour une intégration réelle.
4. Implémenter progressivement : socle API/authentification, OPA, contrôles d'entrée, modèle local, contrôles de sortie/références, outbox/journalisation, puis tests et documentation.
5. Après chaque lot, exécuter les tests correspondants et corriger les régressions avant de poursuivre.
6. Appliquer le refus par défaut en cas de doute ou de panne d'un contrôle obligatoire. Ne jamais supprimer un contrôle de sécurité pour faire réussir une démonstration.
7. Ne jamais utiliser de vraies données personnelles, preuves d'audit ou secrets dans les fixtures, tests, captures ou journaux.
8. Ne pas développer M4, M5, M6, l'asynchrone ou le streaming dans ce MVP, sauf nécessité technique explicitement documentée qui ne modifie pas le périmètre fonctionnel.
9. Ne pas annoncer qu'un test a réussi sans l'avoir effectivement exécuté. Signaler précisément les tests bloqués par un service ou un modèle indisponible.
10. À la fin, fournir les commandes exactes d'installation, de démarrage et de test, puis un bilan des critères MVP-01 à MVP-12.

### Règle en cas d'ambiguïté

Si un élément n'est pas précisé dans ce document ou dans le dépôt, ne pas inventer une règle métier. Préférer une configuration explicite, une interface documentée ou un blocage signalé. Les hypothèses temporaires doivent être identifiées comme telles et limitées aux environnements de test.

---

## 14. Définition de terminé

Le MVP est considéré comme **techniquement réalisé et démontrable** lorsque :

- le service démarre de manière reproductible ;
- M2 peut soumettre une requête synchronisée avec une identité de test ;
- le parcours complet d'autorisation, masquage et refus est démontré ;
- les politiques OPA et les contrôles d'entrée sont effectivement exécutés ;
- le modèle local n'est appelé qu'après autorisation ;
- les sorties sont assainies et les références M2 vérifiées ;
- un événement durable est produit pour chaque décision ;
- les douze tests MVP sont exécutés, avec résultats consignés ;
- les limites et simulations restantes sont explicitement documentées.

**Ce statut ne vaut pas acceptation de la version complète ni autorisation de mise en production.** La mise en production nécessite notamment l'intégration réelle des services externes, la couverture des exigences complètes, les campagnes de tests de l'étape 8, les seuils de performance approuvés et la validation des responsables concernés.
