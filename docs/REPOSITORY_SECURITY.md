# Règles de sécurité du dépôt

Ce dépôt contient uniquement le code et des exemples de configuration anonymisés.

- Les fichiers `.env`, les exports de base de données, les sauvegardes, journaux, certificats et clés privées ne doivent jamais être versionnés.
- Les mots de passe, jetons et clés doivent être fournis par les variables d’environnement ou le gestionnaire de secrets du serveur de déploiement.
- Les fichiers `.env.example` servent exclusivement de modèle : toute valeur `change-me-*` doit être remplacée localement et ne doit jamais être réécrite dans le dépôt.
- Les noms d’hôtes, domaines et réseaux utilisés dans les exemples doivent rester génériques (`your-intranet-host`, `your-public-domain.example`).
- En cas d’exposition accidentelle d’un secret, le secret doit être révoqué ou renouvelé immédiatement ; le simple retrait du fichier de Git ne suffit pas.
