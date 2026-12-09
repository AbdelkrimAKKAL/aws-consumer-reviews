# CloudWatch : vérifier les traitements Lambda

## Objectif et responsabilités

CloudWatch conserve les journaux envoyés par Lambda. Pour chaque fichier, le
sujet demande le nombre d'avis lus, le nombre de nouveaux avis et les erreurs.

- Membre 2 : permissions, consultation des journaux et vérification de la démo.
- Membre 3 : code Python qui calcule et écrit les informations de traitement.
- Membre 4 : vérification des indicateurs affichés dans le dashboard.

Les permissions seules ne produisent pas les compteurs métier : ils doivent
être journalisés par le code Lambda. La procédure ci-dessous reste à exécuter
quand la fonction sera disponible ; aucun résultat de démonstration n'est
affirmé ici.

## Accéder aux journaux

1. Vérifier que la fonction utilise `Reviews-Lambda-Role`, avec les politiques
   `Reviews-Lambda-S3` et `AWSLambdaBasicExecutionRole`.
2. Déclencher un premier traitement avec un fichier JSON valide sous
   `s3://consumer-reviews-s3/raw/`.
3. Ouvrir CloudWatch dans **Europe (Stockholm), `eu-north-1`**.
4. Aller dans Journaux / Logs → Groupes de journaux / Log groups.
5. Ouvrir `/aws/lambda/<nom-de-la-fonction>`, le groupe par défaut.
6. Consulter le flux le plus récent et les événements de la période du test.

Le groupe est normalement créé à la première invocation disposant des droits
nécessaires. Son nom dépend du nom réel de la fonction, pas du nom du rôle.
Si le membre 3 configure un groupe personnalisé, utiliser ce groupe.
Pour le projet, une conservation de **14 jours** peut être configurée dans les
paramètres du groupe ; vérifier ce choix avec le groupe avant la soutenance.

## Format à convenir avec le membre 3

Exemple attendu, à adapter dans le code Lambda :

```json
{"file":"raw/collecte.json","reviews_read":40,"new_reviews":12,"duplicates":28,"errors":0}
```

| Champ | Signification |
|---|---|
| `file` | Clé S3 du fichier traité |
| `reviews_read` | Nombre d'entrées lues dans le fichier |
| `new_reviews` | Nouveaux avis uniques effectivement enregistrés |
| `duplicates` | Avis déjà connus ou répétés dans le fichier |
| `errors` | Nombre d'entrées invalides ou d'erreurs selon la convention du traitement |

Une ligne de bilan doit être identifiable pour chaque fichier traité. Les
erreurs doivent aussi fournir une explication exploitable, avec la clé du
fichier ; éviter de journaliser le texte complet des avis ou des secrets.
Une erreur globale de lecture ou d'écriture doit être visible comme un échec,
pas comme un traitement réussi avec zéro nouvel avis.

## Démonstration : redéposer le même fichier

1. Lancer une collecte avec le scraper du membre 1 et déposer son JSON dans `raw/`.
2. Attendre la fin du traitement et relever le bilan CloudWatch.
3. Relever le total d'avis uniques et la moyenne du dashboard.
4. Copier **le même contenu JSON** sous une nouvelle clé, par exemple
   `raw/demo-copie-01.json`. On peut utiliser S3 → Charger pour téléverser le
   même fichier local renommé. Choisir un nom qui n'existe pas déjà.
5. Attendre le traitement de cette copie et retrouver sa clé dans les logs.
6. Vérifier `new_reviews = 0`, `errors = 0` pour un fichier valide et le même
   nombre d'entrées lues que lors du traitement initial.
7. Actualiser le dashboard : total d'avis uniques et note moyenne inchangés.

La date de dernière mise à jour et le nom du dernier fichier peuvent changer.
Ce sont les indicateurs métier qui doivent rester identiques.
Les notifications S3 peuvent être livrées plusieurs fois : toute réexécution
d'un fichier déjà traité doit aussi conserver les mêmes indicateurs.

## Consigner les preuves après le test

Compléter ce tableau avec les résultats réels, puis conserver des captures
lisibles des logs et du dashboard pour la démonstration.

| Vérification | Collecte initiale | Copie du fichier |
|---|---|---|
| Clé S3 | À renseigner | À renseigner |
| Date et heure du traitement | À renseigner | À renseigner |
| Avis lus | À renseigner | Même nombre attendu |
| Nouveaux avis | À renseigner | `0` attendu |
| Erreurs | `0` attendu pour un fichier valide | `0` attendu |
| Total d'avis uniques affiché | À renseigner | Identique attendu |
| Note moyenne affichée | À renseigner | Identique attendue |

## Si cela ne fonctionne pas

| Symptôme | Vérification |
|---|---|
| Aucun groupe de logs | Région, invocation de la fonction, rôle réellement attaché et présence de `AWSLambdaBasicExecutionRole` |
| Seulement START / END / REPORT | Ajouter les journaux métier dans le code ; si `logging.info` est utilisé, vérifier le niveau INFO |
| `AccessDenied` sur S3 | Bucket, clé, préfixe, rôle et éventuelles restrictions du compte ; voir aussi le cas du premier historique absent dans la documentation IAM |
| Aucun traitement au dépôt | Déclencheur S3, filtre `raw/` et `.json`, même région et autorisation d'invocation de Lambda |
| La copie ajoute des avis | Dédupliquer sur un identifiant stable et relire l'historique de `processed/` ; ne pas utiliser le nom du fichier comme identifiant d'avis |
| Des avis disparaissent lors de collectes simultanées | Vérifier la protection contre les écritures concurrentes de l'historique avec le membre 3 |

## Documentation AWS

- [Journaux Lambda dans CloudWatch](https://docs.aws.amazon.com/lambda/latest/dg/monitoring-cloudwatchlogs.html)
- [Permissions Lambda et invocation par un service](https://docs.aws.amazon.com/lambda/latest/dg/lambda-permissions.html)
