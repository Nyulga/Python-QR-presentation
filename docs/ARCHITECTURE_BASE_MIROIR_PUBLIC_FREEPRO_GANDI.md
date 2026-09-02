# Architecture publique miroir - FreePro / Gandi / NAS Synology

> Note (cutover jetons opaques) : les exemples d'URL par numero de serie
> (`/product?sn=...`) ci-dessous sont historiques. L'acces public se fait
> desormais uniquement par jetons opaques `/p/{token}` et `/b/{token}` ; les
> liens `?sn=` repondent 410. Les principes d'architecture restent valables.

Objectif : publier une fiche produit consultable depuis un QR code sans exposer
la base intranet APSYS QR.

## Principe de securite

- Ne jamais ouvrir MariaDB sur Internet.
- Ne jamais publier le port `3306` sur la FreePro.
- Ne jamais exposer la base principale `apsys_qr` au site public.
- Les QR codes doivent pointer vers un site public qui lit uniquement la base
  miroir.
- La base miroir ne contient que les donnees explicitement publiees (mission
  gouvernance par reference, lots P1-P5) :
  - fiches produit et colonnes des bundles : la **politique de publication de
    la reference** du produit (carte Reference, onglet References et fiche
    interne) — plus aucune selection globale ;
  - dossiers SAV : interrupteur + champs coches dans **Reglages SAV** ;
  - packing lists et en-tete bundle (n° de commande) : colonnes cochees dans
    **Reglages Logistique** ;
  - l'ecran `Sync SQL` est purement technique : cible, activation,
    « Synchroniser maintenant », etat et compteurs — il ne decide rien, il
    transporte.
- Les comptes SQL doivent etre separes :
  - `apsys_qr` : application intranet vers base principale.
  - `apsys_qr_mirror` : synchronisation intranet vers base miroir.
  - `apsys_qr_public_reader` : site public en lecture seule.

## Architecture recommandee

```text
Operateur / Admin LAN
        |
        v
App intranet APSYS QR : http://192.168.X.X:8000
        |
        | lecture/ecriture
        v
Base principale : apsys_qr
        |
        | synchro controlee 24h ou manuelle
        v
Base miroir : apsys_qr_mirror
        |
        | lecture seule
        v
Site public fiche QR : https://qr.votre-domaine.fr/product?sn=...
```

## Separation sur le meme NAS

Minimum acceptable :

- une base SQL `apsys_qr` ;
- une base SQL `apsys_qr_mirror` ;
- deux utilisateurs SQL differents ;
- aucun port MariaDB ouvert vers Internet ;
- seul le reverse proxy HTTPS du NAS expose le site public.

Niveau plus fort :

- un conteneur MariaDB principal pour `apsys_qr` ;
- un deuxieme conteneur MariaDB miroir pour `apsys_qr_mirror` ;
- un reseau Docker prive pour l'intranet ;
- un reseau Docker separe pour le public ;
- le site public utilise seulement `apsys_qr_public_reader`.

## Variables `.env` intranet

Exemple si la base miroir est sur le meme conteneur MariaDB :

```env
APSYS_MIRROR_DB_HOST=db
APSYS_MIRROR_DB_PORT=3306
APSYS_MIRROR_DB_NAME=apsys_qr_mirror
APSYS_MIRROR_DB_USER=apsys_qr_mirror
APSYS_MIRROR_DB_PASS=mot-de-passe-writer-tres-fort
APSYS_MIRROR_PUBLIC_BASE_URL=https://qr.votre-domaine.fr
```

Exemple si la base miroir est externe ou dans un deuxieme conteneur :

```env
APSYS_MIRROR_DB_HOST=db-mirror
APSYS_MIRROR_DB_PORT=3306
APSYS_MIRROR_DB_NAME=apsys_qr_mirror
APSYS_MIRROR_DB_USER=apsys_qr_mirror
APSYS_MIRROR_DB_PASS=mot-de-passe-writer-tres-fort
APSYS_MIRROR_PUBLIC_BASE_URL=https://qr.votre-domaine.fr
```

## DNS Gandi

Dans Gandi LiveDNS, creer un sous-domaine dedie, par exemple :

```text
qr.votre-domaine.fr
```

Si votre FreePro a une IP publique fixe :

```text
Type : A
Nom  : qr
Valeur : IP publique FreePro
TTL : 300 ou 10800
```

Si vous utilisez un nom Synology DDNS :

```text
Type : CNAME
Nom  : qr
Valeur : votre-nom.synology.me.
TTL : 300 ou 10800
```

Attention : un CNAME doit pointer vers un nom DNS, pas vers une IP.

## FreePro

Sur la FreePro, publier seulement :

- TCP `80` vers le NAS pour la validation Let's Encrypt / redirection HTTP ;
- TCP `443` vers le NAS pour HTTPS.

Ne pas publier :

- `3306` MariaDB ;
- les ports DSM `5000` / `5001` si non necessaire ;
- le port intranet `8000` directement vers Internet.

## Synology

Dans DSM :

1. Installer/configurer le certificat Let's Encrypt pour `qr.votre-domaine.fr`.
2. Creer une regle de reverse proxy :
   - source : `https://qr.votre-domaine.fr:443` ;
   - destination : service public interne `http://127.0.0.1:8081`
     quand le conteneur separe `apsys-qr-public` est utilise.
3. Associer le certificat au reverse proxy.
4. Verifier que l'URL publique ouvre uniquement une fiche publique.

## Regle d'or

Le public ne doit jamais acceder a l'administration intranet. La solution la
plus propre a terme est une deuxieme instance web publique, limitee aux fiches
QR, connectee avec `apsys_qr_public_reader`.
