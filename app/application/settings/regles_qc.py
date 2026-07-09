"""Cas d'usage : administration des règles de contrôle qualité (réglages).

Couche : application. Module métier : réglages — règles QC.
Portent la transaction de l'enregistrement/suppression des règles QC et de la
procédure PDF attachée. La validation de la cible (produit/sous-ensemble/référence)
et la lecture async du PDF uploadé restent en présentation (route) : ici la cible
est déjà validée et le contenu du PDF déjà lu.

Effets de bord : écritures BD (règles QC, journal) + commit/rollback.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.domain.repositories import ProductLogger, QualityControlRuleRepository


def garantir_regles_qc_par_defaut(db: Session, product_categories: list, user) -> bool:  # type: ignore[no-untyped-def]
    """Crée les règles QC par défaut manquantes pour les sous-ensembles donnés.

    Appelé à l'affichage de l'écran Règles QC (initialisation paresseuse). Commit
    uniquement si des règles ont été créées. Retour : ``True`` si créées.
    """
    created = bool(QualityControlRuleRepository(db).ensure_defaults_for_products(product_categories, user))
    if created:
        db.commit()
    return created


def enregistrer_regles_qc(db: Session, form, user, product_name: str) -> int:  # type: ignore[no-untyped-def]
    """Applique les modifications de règles QC de la cible ``product_name`` (déjà validée).

    Met à jour les règles existantes, ajoute les nouveaux contrôles par étape et
    l'éventuelle nouvelle étape, journalise, puis commit. Retour : nombre de
    modifications appliquées.
    """
    rules_repo = QualityControlRuleRepository(db)
    updated = 0
    for raw_id in form.getlist("rule_id[]"):
        try:
            rule_id = int(str(raw_id or "0"))
        except ValueError:
            rule_id = 0
        if not rule_id:
            continue
        label = str(form.get(f"rule_label_{rule_id}", "")).strip()
        try:
            sort_order = int(str(form.get(f"rule_order_{rule_id}", "0") or "0"))
        except ValueError:
            sort_order = 0
        try:
            step_order = int(str(form.get(f"rule_step_order_{rule_id}", "1") or "1"))
        except ValueError:
            step_order = 1
        step_name = str(form.get(f"rule_step_name_{rule_id}", "")).strip()
        is_blocking = str(form.get(f"rule_blocking_{rule_id}", "")).strip() == "1"
        help_text = str(form.get(f"rule_help_{rule_id}", "")).strip()
        if rules_repo.update_rule(
            rule_id, label, sort_order, step_order, step_name, is_blocking, help_text=help_text
        ):
            updated += 1

    # Nouveaux contrôles ajoutés dans des étapes existantes (un par étape, refonte
    # design : « + Ajouter un contrôle » dans chaque carte d'étape). Noms uniques
    # par étape (add_ctrl_*__<ordre_étape>) pour éviter toute collision de champ.
    seen_add: set[str] = set()
    for key in form.keys():
        if not key.startswith("add_ctrl_label__") or key in seen_add:
            continue
        seen_add.add(key)
        suffix = key[len("add_ctrl_label__"):]
        ctrl_label = str(form.get(key, "")).strip()
        if not ctrl_label:
            continue
        try:
            ctrl_step_order = int(suffix)
        except ValueError:
            ctrl_step_order = 1
        try:
            ctrl_order = int(str(form.get(f"add_ctrl_order__{suffix}", "0") or "0"))
        except ValueError:
            ctrl_order = 0
        ctrl_step_name = str(form.get(f"add_ctrl_stepname__{suffix}", "")).strip()
        ctrl_blocking = str(form.get(f"add_ctrl_blocking__{suffix}", "")).strip() == "1"
        if rules_repo.add_rule(
            product_name, ctrl_label, ctrl_order, user, ctrl_step_order, ctrl_step_name, ctrl_blocking
        ):
            updated += 1

    # Nouvelle étape QC (« + Ajouter une étape QC ») : crée son premier contrôle.
    new_step_label = str(form.get("add_step_label", "")).strip()
    if new_step_label:
        try:
            ns_order = int(str(form.get("add_step_order", "1") or "1"))
        except ValueError:
            ns_order = 1
        ns_name = str(form.get("add_step_name", "")).strip()
        ns_blocking = str(form.get("add_step_blocking", "")).strip() == "1"
        if rules_repo.add_rule(product_name, new_step_label, 1, user, ns_order, ns_name, ns_blocking):
            updated += 1

    # Contrôles / étapes ajoutés « en direct » côté client (JS, même principe que
    # l'éditeur de valeurs Réf/Désignation) : chaque entrée nc_<uid> devient une
    # règle. Repli sans JS : ces champs sont absents, add_ctrl_*/add_step_* prennent
    # le relais ci-dessus. Noms uniques par identifiant client (aucune collision).
    added_live = 0
    for raw_uid in form.getlist("nc_ids[]"):
        uid = str(raw_uid or "").strip()
        if not uid:
            continue
        nc_label = str(form.get(f"nc_label_{uid}", "")).strip()
        if not nc_label:
            continue
        try:
            nc_step_order = int(str(form.get(f"nc_step_order_{uid}", "1") or "1"))
        except ValueError:
            nc_step_order = 1
        nc_step_name = str(form.get(f"nc_step_name_{uid}", "")).strip()
        try:
            nc_order = int(str(form.get(f"nc_order_{uid}", "0") or "0"))
        except ValueError:
            nc_order = 0
        nc_blocking = str(form.get(f"nc_blocking_{uid}", "")).strip() == "1"
        if rules_repo.add_rule(
            product_name, nc_label, nc_order, user, nc_step_order, nc_step_name, nc_blocking
        ):
            updated += 1
            added_live += 1

    ProductLogger(db).log(
        user,
        "*",
        "quality_rules_updated",
        None,
        {
            "product": product_name,
            "changed": updated,
            "new_rule": bool(new_step_label) or added_live > 0,
        },
    )
    db.commit()
    return updated


def supprimer_regle_qc(db: Session, form, user) -> tuple[bool, str]:  # type: ignore[no-untyped-def]
    """Supprime (désactive) une règle QC ; commit si supprimée, rollback sinon.

    Retour : ``(deleted, label)`` pour le message de la route.
    """
    try:
        rule_id = int(str(form.get("rule_id", "0") or "0"))
    except ValueError:
        rule_id = 0
    deleted, label = QualityControlRuleRepository(db).delete_rule(rule_id)
    if deleted:
        ProductLogger(db).log(user, "*", "quality_rule_deleted", {"label": label}, None)
        db.commit()
    else:
        db.rollback()
    return deleted, label


def definir_procedure_pdf(
    db: Session, user, rule_id: int, filename: str, content: bytes
) -> tuple[bool, str]:
    """Attache un PDF de procédure à une règle (contenu déjà lu par la route).

    Retour : ``(ok, message)``. Commit si ok, rollback sinon.
    """
    ok, message = QualityControlRuleRepository(db).set_procedure_pdf(rule_id, filename, content)
    if ok:
        ProductLogger(db).log(user, "*", "qc_procedure_pdf_set", None, {"rule_id": rule_id})
        db.commit()
    else:
        db.rollback()
    return ok, message


def supprimer_procedure_pdf(db: Session, user, rule_id: int) -> bool:  # type: ignore[no-untyped-def]
    """Retire le PDF de procédure d'une règle ; commit si retiré, rollback sinon."""
    if QualityControlRuleRepository(db).clear_procedure_pdf(rule_id):
        ProductLogger(db).log(user, "*", "qc_procedure_pdf_cleared", None, {"rule_id": rule_id})
        db.commit()
        return True
    db.rollback()
    return False
