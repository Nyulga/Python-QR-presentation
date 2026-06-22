# Collections CMS Directus — proposition (NON synchronisées)

> ⚠️ **Document de préparation uniquement.** Ces collections sont à créer **dans
> Directus** (base dédiée `apsys_directus_cms`). Elles **ne sont pas** connectées à
> la base métier QR / QC / SAV et **aucune synchronisation automatique** n'est mise
> en place à ce stade.
>
> Rappel des règles : ne remplace aucune table existante, ne touche aucune colonne
> métier, n'active aucune synchro tant qu'un plan validé (voir §13 de
> `DIRECTUS_CMS_DEPLOYMENT.md`) n'est pas décidé.

Les collections se créent via l'interface Directus (Settings → Data Model) ou plus
tard via un schéma exporté. Ci-dessous la structure proposée.

---

## `cms_dashboard_widgets`
Widgets configurables du tableau de bord.

| Champ            | Type                  | Notes                                  |
|------------------|-----------------------|----------------------------------------|
| `title`          | string                | Titre du widget                        |
| `description`    | text                  | Description courte                     |
| `icon`           | string                | Nom/clé d'icône                        |
| `color`          | string                | Couleur (hex ou token)                 |
| `metric_key`     | string                | Clé de la métrique affichée            |
| `visible`        | boolean               | Affiché ou non                         |
| `sort_order`     | integer               | Ordre d'affichage                      |
| `role_visibility`| json / csv            | Rôles autorisés                        |
| `config_json`    | json                  | Configuration libre                    |

## `cms_ui_texts`
Libellés / textes d'interface (équivalent CMS des textes UI).

| Champ        | Type     | Notes                          |
|--------------|----------|--------------------------------|
| `key`        | string   | Clé unique (ex. `nav.home`)    |
| `label`      | string   | Libellé lisible                |
| `value`      | text     | Texte affiché                  |
| `locale`     | string   | Langue (ex. `fr`)              |
| `context`    | string   | Contexte d'usage               |
| `updated_at` | datetime | Horodatage                     |

## `cms_product_form_fields`
Définition de champs de fiche produit (préparation CMS, non reliée au métier).

| Champ             | Type    | Notes                                |
|-------------------|---------|--------------------------------------|
| `product_family`  | string  | Famille produit concernée            |
| `field_key`       | string  | Clé du champ                         |
| `label`           | string  | Libellé                              |
| `type`            | string  | Type de champ                        |
| `required`        | boolean | Obligatoire                          |
| `visible_internal`| boolean | Visible en interne                   |
| `visible_public`  | boolean | Visible sur la fiche publique        |
| `sort_order`      | integer | Ordre                                |
| `options_json`    | json    | Options (listes, etc.)               |

## `cms_quality_steps`
Étapes de contrôle qualité (préparation CMS).

| Champ            | Type    | Notes                          |
|------------------|---------|--------------------------------|
| `product_family` | string  | Famille produit                |
| `step_key`       | string  | Clé d'étape                    |
| `label`          | string  | Libellé                        |
| `required`       | boolean | Obligatoire                    |
| `blocking`       | boolean | Bloquante                      |
| `sort_order`     | integer | Ordre                          |
| `help_text`      | text    | Aide                           |
| `config_json`    | json    | Configuration libre            |

## `cms_internal_pages`
Pages internes éditables.

| Champ         | Type     | Notes                                  |
|---------------|----------|----------------------------------------|
| `slug`        | string   | Identifiant d'URL                      |
| `title`       | string   | Titre                                  |
| `status`      | string   | draft / published                      |
| `layout_json` | json      | Disposition                            |
| `created_at`  | datetime | Création                               |
| `updated_at`  | datetime | Mise à jour                            |

## `cms_public_product_templates`
Modèles de fiche produit publique.

| Champ               | Type     | Notes                              |
|---------------------|----------|------------------------------------|
| `product_family`    | string   | Famille produit                    |
| `title`             | string   | Titre                              |
| `description`       | text     | Description                        |
| `hero_image`        | file (uuid) | Image principale (uploads Directus)|
| `document_assets`   | files / json | Documents associés              |
| `video_url`         | string   | Lien vidéo                         |
| `support_text`      | text     | Texte support / SAV                |
| `public_layout_json`| json      | Disposition publique               |
| `status`            | string   | draft / published                  |

## `cms_public_bundle_templates`
Modèles de fiche bundle publique.

| Champ                  | Type     | Notes                                      |
|------------------------|----------|--------------------------------------------|
| `template_key`         | string   | Clé stable du modèle (`default`, etc.)     |
| `title`                | string   | Titre visible dans Directus                |
| `description`          | text     | Description du modèle                      |
| `hero_label`           | string   | Libellé du bandeau (`BUNDLE`)              |
| `display_product_table`| boolean  | Afficher ou non le tableau produits        |
| `visible_columns_json` | json     | Colonnes visibles dans la fiche bundle     |
| `resource_blocks_json` | json     | Sections documents / liens                 |
| `status`               | string   | draft / published                          |
| `updated_at`           | datetime | Mise à jour                                |

## `cms_logistics_scan_rules`
Règles préparatoires pour le scan logistique mobile.

| Champ                  | Type    | Notes                                      |
|------------------------|---------|--------------------------------------------|
| `rule_key`             | string  | Clé stable de la règle                     |
| `label`                | string  | Nom lisible                                |
| `enabled`              | boolean | Active ou non                              |
| `requires_fin_fab`     | boolean | Exiger statut fin de fabrication           |
| `requires_stock`       | boolean | Exiger emplacement Stock                   |
| `allow_bundle_creation`| boolean | Proposer la création de bundle             |
| `rejection_message`    | text    | Message si produit refusé                  |
| `config_json`          | json    | Configuration libre                        |

---

## Amorçage automatique

Les collections ci-dessus peuvent être créées automatiquement avec :

```bash
docker exec apsys-directus node /directus/extensions/bootstrap-cms.mjs
```

Le script se trouve dans `directus/extensions/bootstrap-cms.mjs` et ajoute aussi
des contenus de départ. Il est idempotent : on peut le relancer sans doubler les
données existantes.

---

## À NE PAS faire à ce stade

- ❌ Connecter ces collections à la base métier QR / QC / SAV.
- ❌ Remplacer les tables ou la logique existantes de l'app.
- ❌ Activer une synchronisation automatique.

La trajectoire de synchronisation **contrôlée et unidirectionnelle** (Directus →
app, en lecture, vers des tables dédiées) est décrite au §13 de
`DIRECTUS_CMS_DEPLOYMENT.md`.
