# Se connecter ? EC2 depuis le navigateur

Aucun fichier `.pem` ni logiciel ? installer : utilise ton acc?s au projet AWS.

1. Connecte-toi ? AWS et ouvre le projet **AWS - ESGI**, puis **Console AWS**.
2. Recherche **EC2** et ouvre le service.
3. Choisis la r?gion **Europe (Stockholm) ? `eu-north-1`**.
4. Clique sur **Instances** et s?lectionne **`consumer-reviews-ec2`**.
5. V?rifie que la machine est **En cours d?ex?cution** et que les contr?les sont r?ussis.
6. Clique sur **Se connecter ? EC2 Instance Connect**.
7. Choisis la connexion par **IP publique**, garde l?adresse propos?e et l?utilisateur **`ec2-user`**.
8. Clique sur **Se connecter**.

Un terminal s?ouvre dans le navigateur : tu es sur la machine AWS.
Tous les membres utilisent le m?me compte Linux : coordonnez vos modifications.

Pour te d?connecter, tape `exit`. Cela ne met pas la machine ? l?arr?t.

Si la machine n?appara?t pas, v?rifie le projet et la r?gion. Si la connexion
?choue, envoie le message d?erreur au responsable EC2 pour v?rifier les acc?s
et le r?seau. La connexion par navigateur reste ? tester par le groupe.
