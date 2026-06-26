"""Repository des parametres applicatifs."""

from __future__ import annotations

import json
import re
from threading import RLock
from time import monotonic
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.orm import Session

from app.domain import ui_texts as ui_texts_resolver
from app.domain.models import (
    AppSetting,
    User,
    UserDashboardLayout,
    utc_now,
)

class AppSettingRepository:
    """Parametres editables depuis l'administration."""

    HOME_WELCOME_MESSAGE = "home_welcome_message"
    PRODUCT_FIELD_LABELS = "product_field_labels"
    PRODUCT_SYSTEM_FIELD_OPTIONS = "product_system_field_options"
    PRODUCT_SYSTEM_FIELD_STAGES = "product_system_field_stages"
    CMS_PUBLIC_HIDDEN_SERIALS = "cms_public_hidden_serials"
    UI_TEXTS = "ui_texts"
    MIRROR_SYNC_SETTINGS = "mirror_sync_settings"
    PUBLIC_PRODUCT_SHEET_SETTINGS = "public_product_sheet_settings"
    PUBLIC_BASE_URL = "public_base_url_override"
    SYSTEM_ATTRIBUTE_KEYS = ("emplacement", "client", "date_fab", "ordre_fabrication")
    DEFAULT_SYSTEM_FIELD_OPTIONS = {"emplacement": ["Stock"]}
    # Etape de saisie d'un champ fixe (ou il se remplit). "logistique" l'affiche
    # en menu deroulant + saisie libre sur la page Logistique.
    SYSTEM_FIELD_STAGES = ("general", "production", "logistique")
    DEFAULT_SYSTEM_FIELD_STAGES = {"client": "logistique"}
    UI_TEXT_CACHE_TTL_SECONDS = 5.0
    _ui_texts_cache: dict[str, str] | None = None
    _ui_texts_cache_until = 0.0
    _ui_texts_lock = RLock()
    # Surcouches de libellés (hiérarchie défaut < global < rôle < utilisateur) :
    # le rôle vit dans app_settings (clé préfixée), l'utilisateur dans la table
    # partagee user_dashboard_layouts (aucune migration). Le cache résolu est
    # indexé par (rôle, user_id) et purgé à toute écriture de libellé.
    UI_TEXTS_ROLE_PREFIX = "ui_texts_role:"
    USER_UI_TEXTS_PAGE = "user_ui_texts:labels"
    _resolved_ui_texts_cache: dict[tuple[str, int], tuple[dict[str, str], float]] = {}
    _RESOLVED_CACHE_MAX = 512
    DEFAULT_HOME_MESSAGE = "Bienvenue sur l'intranet Innled. Connecte-toi pour suivre les produits du jour."
    DEFAULT_QR_URL_TEMPLATE = "{mirror_base_url}/product?sn={serial_url}"
    DEFAULT_MIRROR_SYNC_SETTINGS = {
        "enabled": False,
        "datasets": ["public_product_sheet"],
        "last_run_at": "",
        "last_status": "",
        "last_message": "",
        "last_counts": {},
    }
    DEFAULT_PUBLIC_PRODUCT_SHEET_SETTINGS = {
        "fields": ["serial", "product_family", "sous_ensemble", "statut"],
        "custom_field_ids": [],
        "bundle_fields": [
            "product_serial",
            "product_family",
            "sous_ensemble",
            "ordre_fabrication",
            "statut",
            "emplacement",
            "date_fab",
        ],
        "bundle_show_order_number": True,
    }
    DEFAULT_PRODUCT_FIELD_LABELS = {
        "serial": "Serial",
        "product_family": "Produit",
        "produit": "Sous-ensemble",
        "statut": "Statut",
        "emplacement": "Emplacement",
        "client": "Client",
        "date_fab": "Date de fabrication",
        "ordre_fabrication": "Ordre de fabrication",
        "updated_by": "Derniere modif par",
        "updated_at": "Derniere modif le",
        "action": "Action",
    }
    DEFAULT_UI_TEXT_GROUPS = [
        ("Accueil / connexion", [
            ("home.title", "Bienvenue"),
            ("home.eyebrow", "Controle qualite intranet"),
            ("home.open_dashboard", "Ouvrir le tableau de bord"),
            ("home.login", "Se connecter"),
            ("login.title", "Connexion"),
            ("login.username", "Utilisateur"),
            ("login.password", "Mot de passe"),
            ("login.submit", "Se connecter"),
        ]),
        ("Navigation", [
            ("nav.home", "Accueil"),
            ("nav.quality", "Controle qualite"),
            ("nav.manufacturing_finish", "Fin fabrication"),
            ("nav.products", "Produits"),
            ("nav.catalog", "Referentiel produits"),
            ("nav.attributes", "Personnalisation fiche produit interne"),
            ("nav.quality_settings", "Regles QC"),
            ("nav.mirror_sync", "Sync SQL"),
            ("nav.public_product_sheet", "Fiche publique"),
            ("nav.generate", "Generer"),
            ("nav.trash", "Corbeille"),
            ("nav.users", "Utilisateurs"),
            ("nav.customize", "Personnalisation"),
            ("nav.password", "Mot de passe"),
            ("nav.logout", "Deconnexion"),
            ("nav.back_admin", "Retour admin"),
            ("nav.back_dashboard", "Retour tableau de bord"),
        ]),
        ("Tableau de bord", [
            ("dashboard.title", "Tableau de bord produit"),
            ("dashboard.subtitle", "Suivi fabrication, affectation sous-ensemble et controle qualite."),
            ("dashboard.focus_eyebrow", "Focus du jour"),
            ("dashboard.focus_meta_version", "Version intranet"),
            ("dashboard.focus_meta_station", "Poste atelier APSYS"),
            ("dashboard.focus_settings", "Modifier le focus du jour"),
            ("dashboard.quick_view", "Vue rapide"),
            ("dashboard.search_title", "Recherche produit"),
            ("dashboard.search_serial", "Numero de serie"),
            ("dashboard.search_placeholder", "Exemple : AA0057"),
            ("dashboard.search_button", "Rechercher"),
            ("dashboard.affected_active", "Produits affectes actifs"),
            ("dashboard.unassigned", "Numeros non affectes"),
            ("dashboard.stock", "En stock"),
            ("dashboard.sav", "En SAV"),
            ("dashboard.trash", "Dans la corbeille"),
            ("dashboard.qc_ok", "Controles OK"),
            ("dashboard.qc_to_do", "QC a traiter"),
            ("dashboard.qc_panel_title", "Produits a controler"),
            ("dashboard.open_quality", "Ouvrir le controle qualite"),
            ("dashboard.control", "Controler"),
            ("dashboard.history", "Historique"),
            ("dashboard.create_assign", "Creer / affecter ce numero"),
            ("dashboard.modify_article", "Modifier fiche"),
            ("dashboard.fill_sheet", "Renseigner fiche"),
            ("dashboard.home_message_title", "Message d'accueil"),
            ("dashboard.home_message_help", "Ce texte apparait sur la page de connexion."),
            ("dashboard.home_message_label", "Focus du jour"),
            ("dashboard.update", "Mettre a jour"),
            ("dashboard.alerts_missing_articles", "Sous-ensembles a creer"),
            ("dashboard.alert_open_catalog", "Ouvrir le referentiel produits"),
            ("dashboard.alerts_missing_articles_help", "Ces alertes viennent des operateurs quand le sous-ensemble n'existe pas encore. Aucun controle qualite n'est demande tant que le sous-ensemble n'a pas ete cree puis affecte."),
            ("dashboard.alert_serial", "Numero"),
            ("dashboard.alert_request", "Demande"),
            ("dashboard.alert_operator", "Operateur"),
            ("dashboard.alert_date", "Date"),
            ("dashboard.alert_action", "Action"),
            ("dashboard.assign", "Affecter"),
            ("dashboard.mark_done", "Marquer traite"),
            ("dashboard.product_label", "Sous-ensemble"),
            ("dashboard.status_label", "Statut"),
            ("dashboard.last_update", "Derniere modification"),
            ("dashboard.no_active_product", "Aucun produit actif trouve pour ce numero."),
            ("dashboard.qc_table_serial", "Numero"),
            ("dashboard.qc_table_product", "Sous-ensemble"),
            ("dashboard.qc_table_status", "Etat QC"),
            ("dashboard.qc_table_action", "Action"),
            ("dashboard.progress_eyebrow", "Production"),
            ("dashboard.progress_title", "Produits et avancement"),
            ("dashboard.progress_empty", "Aucun produit en cours a afficher."),
            ("dashboard.progress_status", "Etat"),
            ("dashboard.progress_qc_step", "Avancement QC"),
            ("dashboard.activity_eyebrow", "Activite"),
            ("dashboard.activity_title", "Dernieres actions"),
            ("dashboard.activity_empty", "Aucune action recente."),
            ("dashboard.activity_system", "system"),
        ]),
        ("Interface", [
            ("chrome.version_label", "Version intranet"),
            ("chrome.sync_label", "Etat synchronisation"),
            ("chrome.sidebar_subtitle", "QR intranet qualite"),
        ]),
        ("Personnalisation application", [
            ("customize.inline_toggle", "Personnalisation Application"),
            ("customize.inline_exit", "Quitter personnalisation"),
            ("customize.inline_ready", "Clique sur un libelle pour le renommer. Deplace les colonnes et modules sur la grille par glisser-deposer."),
            ("customize.inline_saved", "Enregistre"),
            ("customize.inline_error", "Erreur de sauvegarde"),
        ]),
        ("Liste produits", [
            ("products.title", "Liste des produits"),
            ("products.import_csv", "Importer CSV"),
            ("products.export_active_csv", "Export actifs XLS"),
            ("products.search_label", "Recherche produit"),
            ("products.search_placeholder", "Serial, sous-ensemble, statut, client, utilisateur..."),
            ("products.family_filter", "Produit"),
            ("products.family_all", "Tous les produits"),
            ("products.type_filter", "Sous-ensemble"),
            ("products.type_all", "Tous les sous-ensembles"),
            ("products.search_button", "Rechercher"),
            ("products.clear_button", "Effacer"),
            ("products.result_suffix", "resultat(s)"),
            ("products.edit_button", "Modifier"),
            ("products.trash_button", "Corbeille"),
            ("products.previous", "Precedent"),
            ("products.next", "Suivant"),
            ("products.table_fields_title", "Colonnes visibles du tableau"),
            ("products.table_fields_help", "Choisis uniquement quelles informations deja existantes doivent apparaitre dans cette liste. Les elements de fiche se creent dans l'onglet Personnalisation fiche produit interne."),
            ("products.customize_badge", "Personnalisation"),
            ("products.visible_column", "Colonne visible"),
            ("products.hidden_column", "Hors tableau"),
            ("products.option_count_suffix", "choix"),
            ("products.field_label", "Nom du champ"),
            ("products.field_order", "Ordre"),
            ("products.field_available_on_sheet", "Disponible sur la fiche produit"),
            ("products.field_show_as_column", "Afficher comme colonne"),
            ("products.yes", "Oui"),
            ("products.field_options_label", "Choix proposes"),
            ("products.remove_choice", "Supprimer"),
            ("products.add_choice_placeholder", "Ajouter un choix, exemple : V4"),
            ("products.field_choices_help", "Chaque choix devient disponible sur la fiche produit. Une saisie libre reste possible si le choix n'existe pas."),
            ("products.save_field_choices", "Enregistrer les choix"),
            ("products.delete_field", "Supprimer le champ"),
            ("products.delete_field_confirm", "Supprimer ce champ si aucun produit ne l'utilise ?"),
            ("products.new_table_field", "Nouveau champ de tableau"),
            ("products.new_field_examples", "Exemple : Version, Couleur, Finition"),
            ("products.new_field_label_placeholder", "Exemple : Version"),
            ("products.new_field_options_label", "Choix a proposer"),
            ("products.new_field_options_placeholder", "V1\nV2\nV3\nV4"),
            ("products.new_field_options_help", "Un choix par ligne. Tu peux laisser vide pour commencer avec une saisie manuelle."),
            ("products.to_add", "A ajouter"),
            ("products.save_table_fields", "Enregistrer l'affichage"),
            ("products.reset_table_fields", "Reinitialiser"),
            ("products.trash_product_confirm", "Mettre ce produit dans la corbeille ?"),
            ("products.pagination_label", "Pagination produits"),
            ("products.column_serial", "Serial"),
            ("products.column_family", "Produit"),
            ("products.column_product", "Sous-ensemble"),
            ("products.column_status", "Statut"),
            ("products.column_client", "Client"),
            ("products.column_date", "Date"),
            ("products.column_updated_by", "Derniere modif par"),
            ("products.column_updated_at", "Derniere modif le"),
            ("products.column_action", "Action"),
        ]),
        ("Creation / fiche produit", [
            ("catalog.title", "Referentiel produits"),
            ("catalog.edit_title", "Modifier la fiche produit"),
            ("catalog.assign_title", "Affecter un numero de serie"),
            ("catalog.intro_catalog", "Configure les Produits, leurs sous-ensembles et les champs proposes aux operateurs."),
            ("catalog.intro_assignment", "Le numero de serie vient de la generation, de la recherche ou du scan. Ici on lui affecte un Produit, un sous-ensemble et ses champs de fiche."),
            ("catalog.reference_title", "Organisation des produits"),
            ("catalog.reference_subtitle", "Lis cet ecran de haut en bas : Produit, sous-ensemble, puis champs de fiche."),
            ("catalog.guide_family_title", "1. Produit"),
            ("catalog.guide_family_help", "L'ensemble complet : Muza, Technopar 4, Eve..."),
            ("catalog.guide_article_title", "2. Sous-ensemble"),
            ("catalog.guide_article_help", "L'element fabrique dans ce Produit : Caisson Muza, Tete Muza..."),
            ("catalog.guide_fields_title", "3. Champs de fiche"),
            ("catalog.guide_fields_help", "Les informations a renseigner : statut, version, couleur, finition..."),
            ("catalog.product_families", "Produits"),
            ("catalog.family_step_help", "Niveau le plus haut. Exemples : Muza, Technopar 4, Eve."),
            ("catalog.step_1", "Etape 1"),
            ("catalog.family_input_aria", "Nom du Produit"),
            ("catalog.delete_family_confirm", "Supprimer ce Produit s'il ne contient aucun sous-ensemble ?"),
            ("catalog.delete_button", "Supprimer"),
            ("catalog.add_family_label", "Ajouter un Produit"),
            ("catalog.add_family_placeholder", "Exemple : Muza, Technopar 4, Eve"),
            ("catalog.save_families", "Enregistrer les Produits"),
            ("catalog.product_subclasses", "Sous-ensembles par Produit"),
            ("catalog.articles_step_help", "Les elements fabriques et controles dans chaque Produit."),
            ("catalog.step_2", "Etape 2"),
            ("catalog.article_input_aria", "Nom du sous-ensemble"),
            ("catalog.family_link_aria", "Produit de rattachement"),
            ("catalog.delete_article_confirm", "Supprimer ce sous-ensemble si aucun numero ne l'utilise ?"),
            ("catalog.no_articles_in_family", "Aucun sous-ensemble rattache a ce Produit pour le moment."),
            ("catalog.unclassified_articles_title", "Sous-ensembles sans Produit"),
            ("catalog.unclassified_articles_help", "A rattacher a un Produit pour que les operateurs aient un choix clair."),
            ("catalog.no_family_option", "Sans Produit"),
            ("catalog.add_article_title", "Ajouter un sous-ensemble"),
            ("catalog.family_label_short", "Produit"),
            ("catalog.choose_family", "Choisir un Produit"),
            ("catalog.new_article_label", "Nom du sous-ensemble"),
            ("catalog.new_article_placeholder", "Exemple : Caisson Muza"),
            ("catalog.family_label", "Produit"),
            ("catalog.product_class", "Produit"),
            ("catalog.save_product_class", "Enregistrer les sous-ensembles"),
            ("catalog.sheet_attributes", "Choix rapides des champs fixes"),
            ("catalog.fixed_fields_help", "Statut, Client et Date restent des champs de fiche, pas des sous-ensembles."),
            ("catalog.sheet_badge", "Fiche produit"),
            ("catalog.add_quick_choice_placeholder", "Ajouter un choix rapide"),
            ("catalog.save_sheet_attributes", "Enregistrer les champs fixes"),
            ("catalog.custom_fields", "Champs complementaires"),
            ("catalog.new_class", "Nouveau champ"),
            ("catalog.save_other_classes", "Enregistrer les champs complementaires"),
            ("catalog.save_subattributes", "Enregistrer les choix"),
            ("catalog.delete_class", "Supprimer le champ"),
            ("catalog.no_product_admin", "Aucun produit actif trouve pour ce numero. Tu peux l'affecter ci-dessous."),
            ("catalog.no_product_operator", "Aucun produit actif trouve pour ce numero. Un administrateur doit d'abord generer ou creer ce numero."),
            ("catalog.quality_invalid_alert", "Controle qualite non valide pour ce produit."),
            ("catalog.serial_readonly_help", "Le numero n'est pas saisi manuellement dans cette fiche."),
            ("catalog.choose_article", "Choisir un sous-ensemble"),
            ("catalog.create_new_article", "Creer un nouveau sous-ensemble"),
            ("catalog.new_article_name", "Nom du nouveau sous-ensemble"),
            ("catalog.not_filled", "Non renseigne"),
            ("catalog.manual_choice", "Autre / saisie libre"),
            ("catalog.manual_placeholder", "Saisie manuelle"),
            ("catalog.internal_comment", "Commentaire interne"),
            ("catalog.traceability_title", "Tracabilite interne"),
            ("catalog.created_by", "Cree par"),
            ("catalog.created_at", "Cree le"),
            ("catalog.updated_by", "Derniere modification par"),
            ("catalog.updated_at", "Derniere modification le"),
            ("catalog.logs_title", "Derniers logs"),
            ("catalog.log_date", "Date"),
            ("catalog.log_action", "Action"),
            ("catalog.log_user", "Utilisateur"),
            ("catalog.save", "Enregistrer"),
            ("catalog.history_product", "Historique produit"),
            ("catalog.quality", "Controle qualite"),
            ("catalog.back_to_sheet", "Retour fiche produit"),
            ("quality.delete_history_one", "Supprimer historique QC"),
            ("quality.delete_history_one_confirm", "Supprimer l historique QC de ce produit ?"),
        ]),
        ("Personnalisation fiche produit interne", [
            # v2.1.1 : libelles de la liste unifiee « Informations de la fiche produit »
            # (fusion des anciens blocs « Champs fixes » + « Classes »). Ce dictionnaire
            # est la SOURCE DE VERITE : un libelle present ici gagne TOUJOURS sur la valeur
            # de repli du template (ui_edit). On liste donc toutes les cles de la page pour
            # qu'aucun ancien libelle ne reapparaisse. Non accentue comme tout le fichier
            # (ASCII pur -> aucun risque de mojibake d'encodage).
            ("attributes.title", "Personnalisation fiche produit interne"),
            ("attributes.subtitle", "Definis les informations qui composent la fiche produit interne. L'affichage en colonnes du tableau se regle dans l'onglet Produits."),
            ("attributes.preview_title", "Apercu de la fiche interne"),
            ("attributes.preview_live", "Mise a jour immediate"),
            ("attributes.preview_eyebrow", "FICHE PRODUIT INTERNE"),
            ("attributes.preview_caption", "Les champs actives sont visibles dans cet ordre sur toutes les fiches. Ce reglage ne modifie pas les donnees deja saisies."),
            ("attributes.fields_title", "Informations standard"),
            ("attributes.fields_help", "Ces informations apparaissent sur la fiche produit interne. L'affichage en colonnes du tableau se regle dans l'onglet Produits."),
            # v2.2.0 : tableau unifie a bascule + apercu (maquette v2).
            ("attributes.list_title", "Champs affiches dans la fiche interne"),
            ("attributes.list_hint", "Active, masque ou reordonne ; l'apercu se met a jour a droite."),
            ("attributes.always_on", "Toujours affiche"),
            ("attributes.configure", "Configurer"),
            ("attributes.quick_choices", "Choix rapides (menu deroulant)"),
            ("attributes.added_help", "Ajoute de nouvelles informations standard sur le meme principe : choisis ou elles se remplissent, ajoute des elements pour un menu deroulant (sinon le champ reste libre)."),
            ("attributes.toggle_visibility", "Afficher sur la fiche interne"),
            ("attributes.drag_hint", "Glisser pour reordonner"),
            ("attributes.save_display", "Enregistrer l'affichage"),
            ("attributes.stage_general_desc", "Information de reference"),
            ("attributes.stage_production_desc", "Renseigne a la fin de fabrication"),
            ("attributes.stage_logistique_desc", "Renseigne a l'etape Logistique"),
            ("attributes.optional_general", "Saisie sur la fiche generale"),
            ("attributes.required_production", "Obligatoire en fin de fabrication"),
            ("attributes.required_logistique", "Obligatoire a l'etape Logistique"),
            ("attributes.required_help", "Logistique ou Fin de fabrication : ce champ devra etre rempli pour valider l'etape (web et mobile)."),
            ("attributes.free_text_hint", "Aucun element = champ libre."),
            # -- Bloc 1 : informations standard (verrouillees) --
            ("attributes.standard_title", "Informations standard"),
            ("attributes.locked_badge", "Toujours presentes"),
            ("attributes.standard_help", "Champs natifs du referentiel, non supprimables : seuls leurs choix rapides et l'etape de saisie sont modifiables."),
            ("attributes.fixed_title", "Informations standard"),
            ("attributes.quick_choice_count", "choix rapide(s)"),
            ("attributes.system_stage_help", "\"Logistique\" affiche ce champ en menu deroulant + saisie libre sur la page Logistique."),
            ("attributes.save_standard", "Enregistrer les informations standard"),
            # -- Bloc 2 : informations complementaires (ajoutables) --
            ("attributes.custom_title", "Informations complementaires"),
            ("attributes.custom_help", "Ajoute des informations sur mesure (ex : Version, Couleur, Finition) et leurs choix. L'operateur choisit un element dans un menu deroulant sur la fiche interne."),
            ("attributes.howto_1_title", "Cree une information"),
            ("attributes.howto_1_help", "Exemple : Couleur, Version, Finition"),
            ("attributes.howto_2_title", "Ajoute des elements"),
            ("attributes.howto_2_help", "Les choix : Rouge, Bleu, V1, V2..."),
            ("attributes.howto_3_title", "Menu deroulant"),
            ("attributes.howto_3_help", "L'operateur choisit sur la fiche interne"),
            ("attributes.new_class", "Ajouter une information"),
            ("attributes.element_count", "element(s)"),
            ("attributes.class_name", "Nom de l'information"),
            ("attributes.elements_label", "Elements (choix du menu deroulant)"),
            ("attributes.add_element_placeholder", "Ajouter un element, ex: V4"),
            ("attributes.new_class_placeholder", "Exemple : Couleur"),
            ("attributes.elements_placeholder", "Rouge\nBleu\nVert"),
            ("attributes.save_elements", "Enregistrer les elements"),
            ("attributes.save_custom", "Enregistrer les informations complementaires"),
            ("attributes.delete_class", "Supprimer l'information"),
            ("attributes.delete_class_confirm", "Supprimer cette information si aucun produit ne l'utilise ?"),
            # -- Etapes de saisie (partagees standard + complementaires) --
            ("attributes.entry_stage", "A remplir dans"),
            ("attributes.stage_general", "Fiche generale"),
            ("attributes.stage_production", "Fin de production"),
            ("attributes.stage_logistique", "Logistique"),
            ("attributes.stage_production_badge", "Fin production"),
            ("attributes.stage_logistique_badge", "Logistique"),
        ]),
        ("Lien QR / synchronisation SQL", [
            ("qr.title", "Configuration du lien QR"),
            ("qr.subtitle", "Choisis l'URL publique encodee dans les numeros de serie generes. Elle doit pointer vers la fiche issue de la base miroir, pas vers l'intranet interne."),
            ("qr.template_label", "Modele de lien"),
            ("qr.template_help", "Placeholders autorises : {mirror_base_url}, {serial}, {serial_url}. Exemple : {mirror_base_url}/product?sn={serial_url}."),
            ("qr.mirror_base_url", "URL publique fiche miroir"),
            ("qr.mirror_base_url_missing", "APSYS_MIRROR_PUBLIC_BASE_URL n'est pas configure dans .env."),
            ("qr.preview", "Apercu"),
            ("qr.save", "Enregistrer le lien QR"),
            ("mirror.title", "Synchronisation SQL miroir"),
            ("mirror.subtitle", "Configure la fiche publique envoyee vers la deuxieme base SQL."),
            ("mirror.enabled", "Activer la synchronisation automatique 24h"),
            ("mirror.datasets", "Champs publics a copier"),
            ("mirror.env_status", "Configuration base cible"),
            ("mirror.env_ready", "Base miroir configuree dans .env"),
            ("mirror.env_missing", "Variables .env de base miroir manquantes"),
            ("mirror.target_type", "Type de cible"),
            ("mirror.target_external", "Base SQL externe"),
            ("mirror.target_internal", "Base SQL locale / Docker"),
            ("mirror.target_host", "Hote"),
            ("mirror.target_port", "Port"),
            ("mirror.target_database", "Base"),
            ("mirror.target_user", "Utilisateur"),
            ("mirror.public_base_url", "URL publique de la fiche miroir"),
            ("mirror.save", "Enregistrer"),
            ("mirror.save_and_run", "Enregistrer et synchroniser maintenant"),
            ("mirror.last_status", "Dernier statut"),
            ("mirror.fixed_fields", "Informations fixes"),
            ("mirror.custom_fields", "Classes (personnalisation fiche interne)"),
            ("mirror.source", "Source SQL"),
            ("mirror.public_preview", "Apercu fiche publique"),
            ("mirror.no_preview_field", "Aucun champ public selectionne."),
            ("mirror.sensitive_warning", "Champ interne : a publier seulement si necessaire."),
            ("mirror.qr_link_section", "Lien QR public"),
            ("mirror.qr_link_help", "Les QR codes pointent vers l'URL publique definie dans l'onglet Fiche publique (sinon la valeur du .env)."),
            ("mirror.qr_link_preview", "Apercu lien QR"),
            ("mirror.public_media", "Elements publics de la fiche"),
            ("mirror.public_media_help", "Ces fichiers sont envoyes uniquement dans la base miroir publique."),
            ("mirror.media_photo", "Photo produit"),
            ("mirror.media_document", "Document technique"),
            ("mirror.media_video", "Video de montage"),
            ("mirror.media_contact", "Bouton contact SAV"),
            ("mirror.media_enabled", "Afficher cet element"),
            ("mirror.media_title", "Libelle public"),
            ("mirror.media_file", "Fichier"),
            ("mirror.media_current", "Fichier actuel"),
            ("mirror.media_contact_url", "Lien contact SAV"),
            ("mirror.media_save", "Enregistrer les elements publics"),
            ("public_sheet.title", "Personnalisation fiche produit public"),
            ("public_sheet.subtitle", "Configure les medias publics affiches selon le Produit scanne."),
            ("public_sheet.mirror_target", "Base publique cible"),
            ("public_sheet.public_url", "URL publique"),
            ("public_sheet.mirror_missing", "Base miroir non configuree dans .env"),
            ("public_sheet.family_select", "Produit a personnaliser"),
            ("public_sheet.load_family", "Charger"),
            ("public_sheet.no_family", "Aucun Produit n'existe encore. Cree d'abord un Produit dans le referentiel."),
            ("public_sheet.current_family", "Produit configure"),
            ("public_sheet.media_enabled", "Afficher cet element sur la fiche publique"),
            ("public_sheet.media_photo", "Photo produit"),
            ("public_sheet.media_document", "Document technique"),
            ("public_sheet.media_video", "Video de montage"),
            ("public_sheet.media_contact", "Bouton contact SAV"),
            ("public_sheet.media_title", "Libelle public"),
            ("public_sheet.media_contact_url", "Lien contact SAV"),
            ("public_sheet.media_contact_email", "Adresse email SAV"),
            ("public_sheet.media_mail_subject", "Objet du mail"),
            ("public_sheet.media_mail_header", "Entete du message"),
            ("public_sheet.media_mail_help", "Variables disponibles : {serial}, {product}, {sous_ensemble}, {date_fab}, {quality_updated_at}."),
            ("public_sheet.media_file", "Fichier public"),
            ("public_sheet.media_current", "Fichier actuel"),
            ("public_sheet.save", "Enregistrer la fiche publique"),
            ("public_sheet.open_sync", "Ouvrir la synchronisation SQL"),
            ("public_sheet.preview_title", "Preview fiche publique"),
            ("public_sheet.preview_help", "La fiche finale affichera uniquement les champs coches dans Sync SQL et les medias de ce Produit."),
        ]),
        ("Controle qualite", [
            ("quality.title", "Controle qualite"),
            ("quality.subtitle", "Affecte le sous-ensemble et le controle qualite sur la meme fiche."),
            ("quality.sheet_title", "Controle qualite a traiter"),
            ("quality.no_pending", "Aucun controle qualite en attente."),
            ("quality.state", "Etat"),
            ("quality.serial", "Numero"),
            ("quality.article_type", "Sous-ensemble"),
            ("quality.result", "Resultat"),
            ("quality.requested_controls", "Controles demandes"),
            ("quality.visual", "Visuel"),
            ("quality.functional", "Fonctionnel"),
            ("quality.label", "Etiquette"),
            ("quality.comment", "Commentaire qualite"),
            ("quality.updated_by", "Saisi / modifie par"),
            ("quality.created_at", "Date saisie"),
            ("quality.updated_at", "Derniere modification"),
            ("quality.history", "Historique"),
            ("quality.save", "Enregistrer sous-ensemble et controle"),
            ("quality.open_manufacturing_finish", "Fin fabrication"),
            ("quality.move_to_stock", "Fiche fin fabrication requise avant stock"),
            ("quality.yes_if_ok", "Oui si OK"),
            ("quality.current_status", "Statut actuel"),
            ("quality.auto_result_help", "Calcule automatiquement avec les controles ci-dessous."),
            ("quality.choose_article", "Choisir un sous-ensemble"),
            ("quality.create_new_subclass", "Creer un nouveau sous-ensemble"),
            ("quality.new_subset_placeholder", "Nouveau sous-ensemble"),
            ("quality.settings_title", "Regles de controle qualite"),
            ("quality.settings_subtitle", "Configure les etapes et controles demandes pour un Produit complet ou pour un sous-ensemble."),
            ("quality.add_control", "Ajouter un controle"),
            ("quality.delete_control", "Supprimer le controle"),
            ("quality.settings_connected", "Connecte"),
            ("quality.settings_role", "role"),
            ("quality.settings_rule_class", "Classe Regle QC"),
            ("quality.settings_logic_help", "La logique est : Produit complet -> Sous-ensemble -> etapes ordonnees -> controles. Les controles du Produit complet s'ajoutent a ceux du sous-ensemble scanne."),
            ("quality.flow_class", "Produit complet"),
            ("quality.flow_class_help", "Exemple : Muza, Technopar 4, Eve."),
            ("quality.flow_product_rule", "Sous-ensemble"),
            ("quality.flow_product_rule_help", "Exemple : Caisson Muza, Tete Muza."),
            ("quality.flow_step", "Etape QC"),
            ("quality.flow_step_help", "Etape 1, etape 2, etape 3..."),
            ("quality.flow_control", "Controle"),
            ("quality.flow_control_help", "Bloquant ou non bloquant."),
            ("quality.no_product_subclass", "Aucun Produit ou sous-ensemble actif."),
            ("quality.product_rule_prefix", "Regle QC du Produit complet"),
            ("quality.subset_rule_prefix", "Regle QC du sous-ensemble"),
            ("quality.product_scope", "Produit complet"),
            ("quality.subset_scope", "Sous-ensemble"),
            ("quality.product_scope_help", "Controle commun a tous les sous-ensembles de ce Produit."),
            ("quality.steps_count_label", "etape(s)"),
            ("quality.controls_count_label", "controle(s)"),
            ("quality.product_badge", "Produit"),
            ("quality.step_prefix", "Etape QC"),
            ("quality.step_label", "Etape"),
            ("quality.step_order_help", "Ordre d'execution"),
            ("quality.step_validation_help", "Le produit passe a l'etape suivante seulement quand cette etape est validee."),
            ("quality.rule_step_order", "Ordre etape"),
            ("quality.rule_step_name", "Nom etape"),
            ("quality.rule_control", "Controle"),
            ("quality.rule_control_order", "Ordre controle"),
            ("quality.rule_blocking", "Bloquant"),
            ("quality.rule_non_blocking", "Non bloquant"),
            ("quality.rule_action", "Action"),
            ("quality.add_step_or_control", "Ajouter un controle ou creer une etape supplementaire"),
            ("quality.add_step_help", "Pour creer une etape 2, mets ordre etape = 2, donne un nom a l'etape, puis ajoute au moins un controle. Meme principe pour les etapes suivantes."),
            ("quality.new_control", "Nouveau controle"),
            ("quality.validation_impact", "Impact validation"),
            ("quality.save_product_rule", "Enregistrer la regle QC"),
            ("quality.delete_history_confirm", "Supprimer l historique QC des produits selectionnes ?"),
            ("quality.delete_history_title", "Nettoyage historique QC de test"),
            ("quality.delete_history_placeholder", "Numeros de serie a nettoyer, separes par espace, virgule ou point-virgule"),
            ("quality.delete_history_button", "Supprimer historique QC"),
            ("quality.delete_all_history_button", "Tout supprimer"),
            ("quality.delete_all_history_confirm", "Supprimer TOUT l historique QC de TOUS les produits ? Cette action est irreversible."),
            ("quality.delete_history_badge", "Admin"),
            ("quality.delete_history_help", "Supprime les fiches controles qualite et les logs de controle_qualite. Le produit revient en Controle qualite pour refaire un test. Le bouton Tout supprimer applique ce nettoyage a tous les produits."),
            ("quality.delete_history_select", "Reset test"),
            ("quality.select_for_reset", "Selectionner"),
        ]),
        ("Fin fabrication", [
            ("manufacturing.title", "Fin fabrication"),
            ("manufacturing.subtitle", "Valide la fiche fin de fabrication apres controle qualite OK, avant toute entree en stock."),
            ("manufacturing.back_quality", "Controle qualite"),
            ("manufacturing.open_logistics", "Logistique"),
            ("manufacturing.pending_count", "Fiches a remplir"),
            ("manufacturing.ready_stock_count", "Prets a entrer en stock"),
            ("manufacturing.empty_pending", "Aucune fiche fin de fabrication a remplir avec ces filtres."),
            ("manufacturing.batch_title", "Valeurs communes au lot"),
            ("manufacturing.order_placeholder", "OF-2026-..."),
            ("manufacturing.save_sheet", "Valider la fiche fin de fabrication"),
            ("manufacturing.stock_title", "Entree en stock"),
            ("manufacturing.stock_subtitle", "Ces produits ont une fiche fin de fabrication validee. Tu peux renseigner les champs logistiques puis les placer en stock."),
            ("manufacturing.empty_stock", "Aucun produit pret a mettre en stock avec ces filtres."),
            ("manufacturing.logistics_batch_title", "Valeurs logistiques communes"),
            ("manufacturing.put_stock", "Mettre en stock"),
            ("manufacturing.pagination_label", "Pagination fin fabrication"),
            ("quality_passed.open_manufacturing_finish", "Remplir les fiches fin fabrication"),
            ("logistique.save_fields", "Enregistrer champs logistique"),
            ("logistique.fields_batch_title", "Valeurs logistiques communes"),
            ("logistique.order_number", "Numero de commande"),
            ("logistique.order_number_ph", "Exemple : CMD-2026-001"),
            ("logistique.bundle_order_number", "Numero de commande"),
            ("bundle.order_number", "Numero de commande"),
        ]),
        ("Generation / corbeille", [
            ("serial.generate_title", "Generateur de numeros de serie"),
            ("serial.generate_subtitle", "Tous les numeros generes sont classes en numero non affecte."),
            ("serial.export_full", "Export complet"),
            ("serial.export_last", "Exporter la derniere generation en XLS"),
            ("serial.active_products", "Produits actifs"),
            ("serial.generate_section", "Generer une serie"),
            ("serial.prefix", "Prefixe"),
            ("serial.start_number", "Numero de depart"),
            ("serial.quantity", "Quantite"),
            ("serial.generate_button", "Generer les numeros"),
            ("serial.result", "Resultat"),
            ("serial.manage_title", "Gestion des numeros / corbeille"),
            ("serial.export_active", "Export actifs"),
            ("serial.export_trash", "Export corbeille"),
        ]),
        ("Utilisateurs", [
            ("users.title", "Gestion utilisateurs"),
            ("users.username", "Nom utilisateur"),
            ("users.password", "Mot de passe"),
            ("users.role", "Role"),
            ("users.save", "Creer / mettre a jour"),
            ("users.list_title", "Utilisateurs"),
            ("users.actions", "Actions"),
            ("users.reset_password", "Reinitialiser le mot de passe"),
            ("users.delete", "Supprimer"),
            ("users.new_password", "Nouveau mot de passe"),
            ("users.confirm_password", "Confirmer le mot de passe"),
            ("password.title", "Changer le mot de passe"),
            ("password.current", "Mot de passe actuel"),
            ("password.new", "Nouveau mot de passe"),
            ("password.confirm", "Confirmer le nouveau mot de passe"),
            ("password.update", "Mettre a jour"),
        ]),
    ]
    MAX_SETTING_LENGTH = 20000
    MAX_LABEL_LENGTH = 60
    MAX_UI_TEXT_LENGTH = 180
    MAX_SYSTEM_OPTIONS = 80
    MAX_SYSTEM_OPTION_LENGTH = 80

    def __init__(self, db: Session) -> None:
        self.db = db

    def get(self, key: str, default: str = "") -> str:
        row = self.db.scalar(select(AppSetting).where(AppSetting.setting_key == key).limit(1))
        if row is None or not row.setting_value:
            return default
        return row.setting_value

    def home_welcome_message(self) -> str:
        return self.get(self.HOME_WELCOME_MESSAGE, self.DEFAULT_HOME_MESSAGE)

    def qr_url_template(self) -> str:
        return self.DEFAULT_QR_URL_TEMPLATE

    def set_qr_url_template(self, template: str, user: User) -> None:
        return None

    def public_base_url(self, env_fallback: str = "") -> str:
        """URL publique des fiches/QR : override saisi en base si present, sinon .env."""
        stored = str(self.get(self.PUBLIC_BASE_URL, "") or "").strip().rstrip("/")
        return stored or str(env_fallback or "").strip().rstrip("/")

    def set_public_base_url(self, value: str, user: User) -> None:
        self.set(self.PUBLIC_BASE_URL, str(value or "").strip().rstrip("/"), user)

    def mirror_sync_settings(self) -> dict[str, Any]:
        settings = dict(self.DEFAULT_MIRROR_SYNC_SETTINGS)
        raw = self.get(self.MIRROR_SYNC_SETTINGS, "")
        if raw:
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError:
                parsed = {}
            if isinstance(parsed, dict):
                settings.update(parsed)
        datasets = settings.get("datasets", [])
        if not isinstance(datasets, list):
            datasets = []
        settings["datasets"] = [str(value) for value in datasets if str(value).strip()]
        settings["enabled"] = bool(settings.get("enabled"))
        counts = settings.get("last_counts", {})
        settings["last_counts"] = counts if isinstance(counts, dict) else {}
        return settings

    def set_mirror_sync_settings(
        self,
        enabled: bool,
        datasets: list[str],
        user: User,
    ) -> dict[str, Any]:
        current = self.mirror_sync_settings()
        current["enabled"] = bool(enabled)
        current["datasets"] = datasets
        self.set(self.MIRROR_SYNC_SETTINGS, json.dumps(current, ensure_ascii=False), user)
        return current

    def set_mirror_sync_result(
        self,
        status: str,
        message: str,
        counts: dict[str, int] | None = None,
        user: User | None = None,
    ) -> None:
        current = self.mirror_sync_settings()
        current["last_run_at"] = utc_now().isoformat()
        current["last_status"] = status[:40]
        current["last_message"] = message[:500]
        current["last_counts"] = counts or {}
        self.set(self.MIRROR_SYNC_SETTINGS, json.dumps(current, ensure_ascii=False), user)

    def public_product_sheet_settings(self) -> dict[str, Any]:
        settings = dict(self.DEFAULT_PUBLIC_PRODUCT_SHEET_SETTINGS)
        raw = self.get(self.PUBLIC_PRODUCT_SHEET_SETTINGS, "")
        if raw:
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError:
                parsed = {}
            if isinstance(parsed, dict):
                settings.update(parsed)

        fields = settings.get("fields", [])
        if isinstance(fields, list):
            settings["fields"] = [
                str(value or "").strip()[:80]
                for value in fields
                if str(value or "").strip()
            ]
        else:
            settings["fields"] = list(self.DEFAULT_PUBLIC_PRODUCT_SHEET_SETTINGS["fields"])

        custom_ids = settings.get("custom_field_ids", [])
        clean_custom_ids: list[int] = []
        if isinstance(custom_ids, list):
            for value in custom_ids:
                try:
                    field_id = int(str(value or "0").strip() or "0")
                except ValueError:
                    field_id = 0
                if field_id > 0 and field_id not in clean_custom_ids:
                    clean_custom_ids.append(field_id)
        settings["custom_field_ids"] = clean_custom_ids
        bundle_fields = settings.get("bundle_fields", [])
        if isinstance(bundle_fields, list):
            settings["bundle_fields"] = [
                str(value or "").strip()[:80]
                for value in bundle_fields
                if str(value or "").strip()
            ]
        else:
            settings["bundle_fields"] = list(
                self.DEFAULT_PUBLIC_PRODUCT_SHEET_SETTINGS["bundle_fields"]
            )
        settings["bundle_show_order_number"] = bool(
            settings.get("bundle_show_order_number", True)
        )
        return settings

    def set_public_product_sheet_settings(
        self,
        fields: list[str],
        custom_field_ids: list[int],
        bundle_fields: list[str],
        user: User,
        bundle_show_order_number: bool = True,
    ) -> None:
        clean_custom_ids: list[int] = []
        for value in custom_field_ids:
            try:
                field_id = int(str(value or "0").strip() or "0")
            except ValueError:
                field_id = 0
            if field_id > 0 and field_id not in clean_custom_ids:
                clean_custom_ids.append(field_id)
        clean = {
            "fields": [
                str(value or "").strip()[:80]
                for value in fields
                if str(value or "").strip()
            ],
            "custom_field_ids": clean_custom_ids,
            "bundle_fields": [
                str(value or "").strip()[:80]
                for value in bundle_fields
                if str(value or "").strip()
            ],
            "bundle_show_order_number": bool(bundle_show_order_number),
        }
        self.set(self.PUBLIC_PRODUCT_SHEET_SETTINGS, json.dumps(clean, ensure_ascii=False), user)

    @classmethod
    def default_ui_texts(cls) -> dict[str, str]:
        values: dict[str, str] = {}
        for _group, items in cls.DEFAULT_UI_TEXT_GROUPS:
            for key, default in items:
                values[key] = default
        return values

    @classmethod
    def ui_text_groups(cls, values: dict[str, str] | None = None) -> list[dict[str, Any]]:
        text_values = values or cls.default_ui_texts()
        return [
            {
                "name": group_name,
                "items": [
                    {
                        "key": key,
                        "default": default,
                        "value": text_values.get(key, default),
                    }
                    for key, default in items
                ],
            }
            for group_name, items in cls.DEFAULT_UI_TEXT_GROUPS
        ]

    def ui_texts(self) -> dict[str, str]:
        now = monotonic()
        with self._ui_texts_lock:
            if self._ui_texts_cache is not None and now < self._ui_texts_cache_until:
                return dict(self._ui_texts_cache)
        texts = self._ui_texts_uncached()
        with self._ui_texts_lock:
            self.__class__._ui_texts_cache = dict(texts)
            self.__class__._ui_texts_cache_until = now + self.UI_TEXT_CACHE_TTL_SECONDS
        return texts

    @classmethod
    def invalidate_ui_texts_cache(cls) -> None:
        # Purge la base globale ET le cache de cascade (rôle/utilisateur) : une
        # écriture de libellé, à n'importe quel niveau, doit redevenir visible.
        with cls._ui_texts_lock:
            cls._ui_texts_cache = None
            cls._ui_texts_cache_until = 0.0
            cls._resolved_ui_texts_cache = {}

    def _ui_texts_uncached(self) -> dict[str, str]:
        texts = self.default_ui_texts()
        raw = self.get(self.UI_TEXTS, "")
        if raw:
            try:
                stored = json.loads(raw)
            except json.JSONDecodeError:
                stored = {}
            if isinstance(stored, dict):
                for key, value in stored.items():
                    clean_key = str(key).strip()[:120]
                    clean_value = str(value or "").strip()[: self.MAX_UI_TEXT_LENGTH]
                    if clean_key and clean_value:
                        texts[clean_key] = clean_value
        return texts

    def set_ui_texts(self, values: dict[str, str], user: User) -> None:
        defaults = self.default_ui_texts()
        clean: dict[str, str] = {}
        for key, default in defaults.items():
            value = str(values.get(key, "")).strip()[: self.MAX_UI_TEXT_LENGTH]
            clean[key] = value or default
        self.set(self.UI_TEXTS, json.dumps(clean, ensure_ascii=False), user)
        self.invalidate_ui_texts_cache()

    def set_ui_text(self, key: str, value: str, user: User) -> tuple[bool, str]:
        defaults = self.default_ui_texts()
        clean_key = str(key or "").strip()
        if clean_key not in defaults:
            return False, ""
        clean_value = str(value or "").strip()[: self.MAX_UI_TEXT_LENGTH] or defaults[clean_key]
        texts = self.ui_texts()
        texts[clean_key] = clean_value
        self.set(self.UI_TEXTS, json.dumps(texts, ensure_ascii=False), user)
        self.invalidate_ui_texts_cache()
        return True, clean_value

    # --- Surcouches de libellés : rôle et utilisateur (hiérarchie §5) --- #
    def _role_ui_texts_raw(self, role: str) -> dict[str, str]:
        """Surcouche de libellés propre à un rôle (nettoyée), ou dict vide."""

        clean_role = str(role or "").strip()
        if not clean_role:
            return {}
        raw = self.get(f"{self.UI_TEXTS_ROLE_PREFIX}{clean_role}", "")
        if not raw:
            return {}
        try:
            stored = json.loads(raw)
        except json.JSONDecodeError:
            return {}
        return ui_texts_resolver.clean_overlay(stored, self.default_ui_texts().keys())

    def set_role_ui_texts(self, role: str, values: dict[str, str], user: User) -> None:
        """Enregistre les libellés d'un rôle (clés inconnues ignorées). Effet de
        bord : écrit un app_setting et purge le cache de cascade."""

        clean_role = str(role or "").strip()
        if not clean_role:
            return
        cleaned = ui_texts_resolver.clean_overlay(values, self.default_ui_texts().keys())
        self.set(
            f"{self.UI_TEXTS_ROLE_PREFIX}{clean_role}",
            json.dumps(cleaned, ensure_ascii=False),
            user,
        )
        self.invalidate_ui_texts_cache()

    def _user_ui_texts_raw(self, user_id: int) -> dict[str, str]:
        """Surcouche de libellés propre à un utilisateur (nettoyée), ou dict vide.

        Stockée dans la table partagée ``user_dashboard_layouts`` (page dédiée),
        donc sans table ni migration supplémentaire.
        """

        if not user_id:
            return {}
        row = self.db.scalar(
            select(UserDashboardLayout)
            .where(
                UserDashboardLayout.user_id == user_id,
                UserDashboardLayout.page_name == self.USER_UI_TEXTS_PAGE,
            )
            .limit(1)
        )
        if row is None:
            return {}
        try:
            stored = json.loads(row.layout_json)
        except json.JSONDecodeError:
            return {}
        return ui_texts_resolver.clean_overlay(stored, self.default_ui_texts().keys())

    def set_user_ui_texts(self, user_id: int, values: dict[str, str]) -> None:
        """Enregistre les libellés personnels d'un utilisateur (upsert).

        Clés inconnues ignorées, valeurs bornées. Purge le cache de cascade.
        """

        cleaned = ui_texts_resolver.clean_overlay(values, self.default_ui_texts().keys())
        stmt = mysql_insert(UserDashboardLayout).values(
            user_id=user_id,
            page_name=self.USER_UI_TEXTS_PAGE,
            layout_json=json.dumps(cleaned, ensure_ascii=False),
            updated_at=func.now(),
        )
        stmt = stmt.on_duplicate_key_update(
            layout_json=stmt.inserted.layout_json,
            updated_at=func.now(),
        )
        self.db.execute(stmt)
        self.invalidate_ui_texts_cache()

    def reset_user_ui_texts(self, user_id: int) -> None:
        """Supprime les libellés personnels : l'utilisateur hérite de nouveau."""

        self.db.execute(
            delete(UserDashboardLayout).where(
                UserDashboardLayout.user_id == user_id,
                UserDashboardLayout.page_name == self.USER_UI_TEXTS_PAGE,
            )
        )
        self.invalidate_ui_texts_cache()

    def resolved_ui_texts(self, user_id: int | None, role: str | None) -> dict[str, str]:
        """Libellés résolus en cascade défaut < global < rôle < utilisateur.

        Résultat mis en cache par couple (rôle, user_id) avec le même TTL que la
        base globale ; le cache est purgé à toute écriture de libellé. C'est le
        chemin chaud (appelé à chaque rendu) : un hit cache évite tout accès DB.
        """

        clean_role = str(role or "").strip()
        cache_key = (clean_role, int(user_id or 0))
        now = monotonic()
        with self._ui_texts_lock:
            cached = self._resolved_ui_texts_cache.get(cache_key)
            if cached is not None and now < cached[1]:
                return dict(cached[0])

        # Cache miss : on reconstruit la cascade. ``ui_texts()`` (base = défaut +
        # global) a son propre cache ; les surcouches sont de petites lectures.
        base = self.ui_texts()
        role_overlay = self._role_ui_texts_raw(clean_role) if clean_role else {}
        user_overlay = self._user_ui_texts_raw(int(user_id)) if user_id else {}
        resolved = ui_texts_resolver.resolve(base, role_overlay, user_overlay)

        with self._ui_texts_lock:
            if len(self._resolved_ui_texts_cache) >= self._RESOLVED_CACHE_MAX:
                self._resolved_ui_texts_cache = {}
            self._resolved_ui_texts_cache[cache_key] = (
                dict(resolved),
                now + self.UI_TEXT_CACHE_TTL_SECONDS,
            )
        return resolved

    def inherited_ui_texts(self, role: str | None) -> dict[str, str]:
        """Libellés hérités (défaut < global < rôle), SANS la couche utilisateur.

        Sert de valeur « par défaut affichée » sur la page de libellés personnels :
        ce que verrait l'utilisateur s'il effaçait sa personnalisation.
        """

        clean_role = str(role or "").strip()
        base = self.ui_texts()
        role_overlay = self._role_ui_texts_raw(clean_role) if clean_role else {}
        return ui_texts_resolver.resolve(base, role_overlay)

    def user_ui_texts(self, user_id: int) -> dict[str, str]:
        """Surcouche de libellés PROPRE à l'utilisateur (ses overrides seuls)."""

        return self._user_ui_texts_raw(int(user_id)) if user_id else {}

    def role_ui_texts(self, role: str) -> dict[str, str]:
        """Surcouche de libellés PROPRE à un rôle (ses overrides seuls)."""

        return self._role_ui_texts_raw(str(role or ""))

    def product_field_labels(self) -> dict[str, str]:
        raw = self.get(self.PRODUCT_FIELD_LABELS, "")
        labels = dict(self.DEFAULT_PRODUCT_FIELD_LABELS)
        if raw:
            try:
                stored = json.loads(raw)
            except json.JSONDecodeError:
                stored = {}
            if isinstance(stored, dict):
                for key in labels:
                    value = str(stored.get(key, "")).strip()
                    if value:
                        labels[key] = value[: self.MAX_LABEL_LENGTH]
        return labels

    def product_system_field_options(self) -> dict[str, list[str]]:
        raw = self.get(self.PRODUCT_SYSTEM_FIELD_OPTIONS, "")
        parsed: Any = {}
        if raw:
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError:
                parsed = {}
        options: dict[str, list[str]] = {}
        for key in self.SYSTEM_ATTRIBUTE_KEYS:
            default = self.DEFAULT_SYSTEM_FIELD_OPTIONS.get(key, [])
            raw_values = parsed.get(key, default) if isinstance(parsed, dict) else default
            options[key] = self._clean_option_values(raw_values)
        return options

    def set_product_system_field_options(self, options: dict[str, Any], user: User) -> None:
        clean = {
            key: self._clean_option_values(options.get(key, []))
            for key in self.SYSTEM_ATTRIBUTE_KEYS
        }
        self.set(self.PRODUCT_SYSTEM_FIELD_OPTIONS, json.dumps(clean, ensure_ascii=False), user)

    def product_system_field_stages(self) -> dict[str, str]:
        """Etape de saisie ("general"/"production"/"logistique") de chaque champ fixe."""
        raw = self.get(self.PRODUCT_SYSTEM_FIELD_STAGES, "")
        parsed: Any = {}
        if raw:
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError:
                parsed = {}
        stages: dict[str, str] = {}
        for key in self.SYSTEM_ATTRIBUTE_KEYS:
            default = self.DEFAULT_SYSTEM_FIELD_STAGES.get(key, "general")
            value = parsed.get(key, default) if isinstance(parsed, dict) else default
            stages[key] = value if value in self.SYSTEM_FIELD_STAGES else default
        return stages

    def set_product_system_field_stages(self, stages: dict[str, Any], user: User) -> None:
        clean: dict[str, str] = {}
        for key in self.SYSTEM_ATTRIBUTE_KEYS:
            default = self.DEFAULT_SYSTEM_FIELD_STAGES.get(key, "general")
            value = str(stages.get(key, default)).strip()
            clean[key] = value if value in self.SYSTEM_FIELD_STAGES else default
        self.set(self.PRODUCT_SYSTEM_FIELD_STAGES, json.dumps(clean, ensure_ascii=False), user)

    def cms_public_hidden_serials(self) -> list[str]:
        """Numeros de serie masques de la publication publique (CMS site public)."""
        raw = self.get(self.CMS_PUBLIC_HIDDEN_SERIALS, "")
        if not raw:
            return []
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return []
        if not isinstance(parsed, list):
            return []
        seen: list[str] = []
        for value in parsed:
            serial = str(value or "").strip().upper()
            if serial and serial not in seen:
                seen.append(serial)
        return seen

    def set_cms_public_hidden_serials(self, serials: list[str], user: User) -> None:
        clean: list[str] = []
        for value in serials:
            serial = str(value or "").strip().upper()
            if serial and serial not in clean:
                clean.append(serial)
        self.set(self.CMS_PUBLIC_HIDDEN_SERIALS, json.dumps(clean, ensure_ascii=False), user)

    def toggle_cms_public_hidden_serial(self, serial: str, user: User) -> bool:
        """Bascule la visibilite publique d'un numero. Retourne True si masque."""
        clean_serial = str(serial or "").strip().upper()
        if not clean_serial:
            return False
        hidden = self.cms_public_hidden_serials()
        if clean_serial in hidden:
            hidden = [s for s in hidden if s != clean_serial]
            self.set_cms_public_hidden_serials(hidden, user)
            return False
        hidden.append(clean_serial)
        self.set_cms_public_hidden_serials(hidden, user)
        return True

    def set_product_field_labels(self, labels: dict[str, str], user: User) -> None:
        clean: dict[str, str] = {}
        for key, default in self.DEFAULT_PRODUCT_FIELD_LABELS.items():
            value = str(labels.get(key, "")).strip()
            clean[key] = (value or default)[: self.MAX_LABEL_LENGTH]
        self.set(self.PRODUCT_FIELD_LABELS, json.dumps(clean, ensure_ascii=False), user)

    def _clean_option_values(self, raw_values: Any) -> list[str]:
        if isinstance(raw_values, str):
            chunks = re.split(r"[\n,;]+", raw_values)
        elif isinstance(raw_values, list):
            chunks = raw_values
        else:
            chunks = []
        values: list[str] = []
        seen: set[str] = set()
        for raw_value in chunks:
            value = str(raw_value or "").strip()[: self.MAX_SYSTEM_OPTION_LENGTH]
            key = value.casefold()
            if value and key not in seen:
                values.append(value)
                seen.add(key)
            if len(values) >= self.MAX_SYSTEM_OPTIONS:
                break
        return values

    def set(self, key: str, value: str, user: User | None) -> None:
        clean_value = value.strip()[: self.MAX_SETTING_LENGTH]
        stmt = mysql_insert(AppSetting).values(
            setting_key=key,
            setting_value=clean_value,
            updated_by_user_id=user.id if user else None,
            updated_by_username=user.username if user else None,
            updated_at=func.now(),
        )
        stmt = stmt.on_duplicate_key_update(
            setting_value=stmt.inserted.setting_value,
            updated_by_user_id=stmt.inserted.updated_by_user_id,
            updated_by_username=stmt.inserted.updated_by_username,
            updated_at=func.now(),
        )
        self.db.execute(stmt)
