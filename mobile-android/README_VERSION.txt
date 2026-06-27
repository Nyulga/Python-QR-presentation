Innled QR Mobile v0.9.23 PYTHON NAS

Date : 2026-06-26

Objectif :
- Version de test terrain synchronisee avec le deploiement NAS Innled QR v1.18.2.
- URL debug configuree vers le NAS local : http://192.168.0.10:8000/
- Release non debuggable, HTTP clair interdit en release, URL release via APSYS_RELEASE_API_BASE_URL.
- Scan par lot sans limite fixe de 10 scans.
- Selection uniquement de la classe produit dans le scan par lot.
- Date produit automatique sur les scans par lot.
- Export direct vers le site a cote du bouton "Appliquer a la liste".
- Workflow contextuel apres scan : affectation produit, controle qualite dynamique, fiche fin de fabrication puis entree stock.
- Controles qualite dynamiques multi-etapes par sous-classe Produit.
- Affichage des controles bloquants et non bloquants.
- Le choix Article non cree remonte une alerte admin au lieu de lancer un controle qualite.
- Le scan ajoute seulement le numero a la liste, puis le bouton "Verifier la liste" controle l'existence en base.
- Les numeros inconnus sont ecartes du lot et affiches a l'operateur.
- Apres affectation, l'application propose de quitter ou de passer au QC etape 1.
- Apres chaque etape QC, l'application propose l'etape suivante si elle existe, puis demande de remplir la fiche fin de fabrication si tout est OK.
- L'affectation produit n'est plus faite dans la fenetre de scan.
- Les numeros non definis ouvrent une page dediee d'affectation avant le QC.
- Le lot scanne reste conserve pendant tout le parcours verification -> affectation -> QC.
- Application renommee Innled QR.
- Logo Innled ajoute sur l'ecran d'accueil et icone de raccourci mise a jour.
- Ecran d'accueil apres connexion ouvert sur le tableau de bord avec vue rapide.
- Boutons du haut agrandis et boutons de fin d'ecran eloignes de la barre Android.
- Affectation possible sur tout le lot scanne en une seule action.
- Fonction SAV mobile supprimee.
- Import CSV mobile supprime.
- Exports de numeros en fichier Excel .xls.
- Affectation de lot par Classe Produit puis Sous-classe Produit.
- Le serveur refuse le passage en stock tant que tous les controles qualite ne sont pas termines et OK, et tant que la fiche fin de fabrication n'est pas validee.
- Refonte graphique mobile dans le style Atelier compact de l'intranet : palette Innled sombre/taupe, fonds chauds, cartes plus plates, menu scrollable et vue rapide en indicateurs.
- Variante intranetRelease ajoutee pour generer une APK non debug compatible avec le NAS HTTP local.
- En intranetRelease/release, l'adresse serveur n'est plus visible ni modifiable dans l'ecran de connexion.
- Correction intranetRelease : HTTP clair autorise uniquement pour le NAS 192.168.0.10 via network_security_config specifique.
- APK intranet signee avec adresse serveur verrouillee sur http://192.168.0.10:8000/ et champ URL cache.
- Variante intranet non debug reconstruite sans minification R8/shrink resources pour stabiliser le lancement sur telephone.
- Variante intranet signee avec la cle debug Android locale afin de produire un APK installable en atelier.
- Le scanner conserve le dernier zoom par pincement et le restaure a la prochaine ouverture camera.
- Le passage mobile en Stock renseigne uniquement Emplacement = Stock et conserve le statut Fin de fabrication.
- Nouveau bouton Scan logistique : verification Statut = Fin de fabrication et Emplacement = Stock, puis choix Creer un bundle ou Expedier sans bundle.
- Le controle qualite mobile ne propose plus le stock direct : il renvoie vers la fiche fin fabrication de l'intranet.
- Logistique mobile alignee sur Python : chargement des champs logistique affiches, envoi des champs fixes/personnalises, validation serveur de tous les champs obligatoires.
- Creation de bundle mobile alignee sur le web : le bundle cree passe aussi les produits en Expedie.

Version Android :
- versionName 0.9.23
- versionCode 33

Utilisation debug :
1. Ouvrir mobile-android dans Android Studio.
2. Verifier que le telephone est sur le meme Wi-Fi que le NAS.
3. Verifier que le site repond sur http://192.168.0.10:8000/
4. Cliquer Run ou installer l'APK debug.
5. Se connecter avec l'identifiant Innled QR.
6. Tester le scan QR, l'affectation produit, le controle qualite et le passage en stock.

Build release plus tard :
- Fournir une URL HTTPS avec -PAPSYS_RELEASE_API_BASE_URL=https://votre-domaine.example/
- Signer avec une vraie cle privee.
- Ne jamais versionner keystore, mot de passe de signature ou local.properties.

Build intranet non debug :
- .\gradlew.bat assembleIntranetRelease
- APK non debug pour tests NAS local en HTTP.
