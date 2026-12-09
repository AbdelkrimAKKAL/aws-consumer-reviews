# IAM : accès EC2 et Lambda

## Configuration du groupe

| Paramètre | Valeur |
|---|---|
| Bucket S3 | `consumer-reviews-s3` |
| Région des ressources | Europe (Stockholm), `eu-north-1` |
| Dossiers S3 | `raw/` et `processed/` |
| Rôle EC2 | `Reviews-EC2-Role` |
| Rôle Lambda | `Reviews-Lambda-Role` |

Paris avait été envisagé au début ; la région retenue est **Stockholm**.
Utiliser cette région pour S3, EC2, Lambda et la consultation des logs CloudWatch.
IAM est un service global : les ARN S3 présents dans ces fichiers ne contiennent
pas de région.

## Statut

Le bucket, les dossiers, les deux politiques S3 et les deux rôles ont été créés
dans la console selon les confirmations du membre 2. Ces fichiers conservent la
configuration prévue ; ils ne sont pas un export automatique du compte AWS.
L'attachement aux ressources et les tests de bout en bout restent à vérifier.

## Comprendre les fichiers

Une **politique de permissions** indique les actions autorisées. Une **politique
de confiance** indique quel service peut utiliser le rôle.

| Fichier | Utilisation |
|---|---|
| `ec2-policy.json` | Politique `Reviews-EC2-S3` : écrire dans `raw/`, lire dans `processed/` |
| `lambda-policy.json` | Politique `Reviews-Lambda-S3` : lire `raw/` et `processed/`, écrire dans `processed/` |
| `ec2-trust-policy.json` | Confiance du rôle EC2 : service `ec2.amazonaws.com` |
| `lambda-trust-policy.json` | Confiance du rôle Lambda : service `lambda.amazonaws.com` |

Le rôle Lambda porte aussi la politique AWS gérée `AWSLambdaBasicExecutionRole` :

```text
arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole
```

Elle autorise `logs:CreateLogGroup`, `logs:CreateLogStream` et
`logs:PutLogEvents`. Elle est attachée séparément de `lambda-policy.json`.

Les politiques S3 permettent l'accès à des objets dont la clé est connue. Elles
n'accordent pas `s3:ListBucket` : le dashboard doit par exemple appeler
`GetObject` sur `processed/summary.json`, sans lister tout le bucket. Si un
composant a besoin de lister des clés, prévoir une permission dédiée sur l'ARN
du bucket, avec une condition limitant les préfixes nécessaires.

## Vérifier ou recréer la configuration dans IAM

Pour une politique S3 : IAM → Politiques → Créer une politique → JSON, coller le
fichier correspondant et utiliser le nom de la politique indiqué ci-dessus.
Si la politique existe déjà, consulter sa version actuelle au lieu d'en créer
une deuxième.

Pour chaque rôle : IAM → Rôles → Créer un rôle → Service AWS, choisir EC2 ou
Lambda, puis attacher les politiques suivantes :

| Rôle | Service de confiance | Politiques attachées |
|---|---|---|
| `Reviews-EC2-Role` | EC2 | `Reviews-EC2-S3` |
| `Reviews-Lambda-Role` | Lambda | `Reviews-Lambda-S3`, `AWSLambdaBasicExecutionRole` |

Le choix du service génère la politique de confiance. Les fichiers `*-trust-policy.json`
servent à vérifier cette configuration dans l'onglet Relations d'approbation.

## Attacher le rôle EC2 — membre 5

1. Dans la région `eu-north-1`, ouvrir EC2 → Instances.
2. Sélectionner la machine du projet.
3. Actions → Sécurité → Modifier le rôle IAM.
4. Choisir le profil d'instance correspondant à `Reviews-EC2-Role` et enregistrer.

Un rôle EC2 créé via la console dispose normalement de son profil d'instance.
Si la machine utilise déjà un rôle, vérifier ses permissions avant de le remplacer.
La personne qui attache le rôle doit disposer des droits d'administration EC2
nécessaires et de `iam:PassRole` pour ce rôle.

Le scraper et le dashboard utilisent les identifiants temporaires du rôle via
le SDK AWS. Aucune clé d'accès n'est nécessaire dans leur code ou dans Git.

## Attacher le rôle Lambda — membre 3

1. Dans `eu-north-1`, ouvrir la fonction dans Lambda.
2. Configuration → Autorisations → Rôle d'exécution → Modifier.
3. Choisir Utiliser un rôle existant, puis `Reviews-Lambda-Role`.
4. Enregistrer et configurer `S3_BUCKET=consumer-reviews-s3` pour le code.

Configurer aussi le déclencheur S3 avec le membre 3 : bucket du projet,
événements de création d'objet, préfixe `raw/` et suffixe `.json`.
Le préfixe évite que l'écriture des résultats dans `processed/` relance Lambda.
S3 et la fonction doivent être dans la même région.

L'autorisation donnée à S3 pour **invoquer** Lambda est distincte du rôle
d'exécution. Vérifier la politique basée sur les ressources de la fonction :
elle doit autoriser `s3.amazonaws.com` à faire `lambda:InvokeFunction`, limitée
au bucket du projet et au compte propriétaire. L'ajout d'un déclencheur via la
console Lambda configure normalement cette autorisation.

## Vérifications à réaliser

- [ ] Le rôle EC2 est attaché à la bonne instance.
- [ ] Depuis EC2, le scraper dépose un JSON sous `raw/`.
- [ ] Lambda utilise le bon rôle et possède les deux politiques attendues.
- [ ] Un dépôt JSON sous `raw/` déclenche le traitement.
- [ ] Lambda lit l'historique et produit les résultats sous `processed/`.
- [ ] Depuis EC2, le dashboard lit ces résultats.
- [ ] Les logs et la démonstration des doublons sont vérifiés selon [la procédure CloudWatch](../../docs/cloudwatch.md).

Au premier passage, `processed/reviews.json` peut être absent : le membre 3 doit
gérer ce cas comme un historique vide. Sans `ListBucket`, S3 peut renvoyer un
403 pour une clé absente ; un 403 peut aussi être une véritable erreur de
permissions. Ne pas traiter indistinctement tous les 403 comme un fichier vide.
Prévoir avec le membre 3 une initialisation explicite de l'historique, ou une
permission de liste limitée si son implémentation en a besoin.

## Documentation AWS

- [Rôles IAM pour EC2](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/iam-roles-for-amazon-ec2.html)
- [Attacher un rôle à EC2](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/attach-iam-role.html)
- [Rôle d'exécution Lambda](https://docs.aws.amazon.com/lambda/latest/dg/lambda-intro-execution-role.html)
- [Politique AWSLambdaBasicExecutionRole](https://docs.aws.amazon.com/aws-managed-policy/latest/reference/AWSLambdaBasicExecutionRole.html)
