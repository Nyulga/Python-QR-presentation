"""F7 — un champ interne marqué ``sensitive`` (le ``commentaire`` interne) ne doit
JAMAIS être publié vers le miroir public, même si un superadmin l'a sélectionné
dans les réglages. L'exclusion est imposée côté serveur dans les filtres
``clean_public_fields`` (fiches) et ``clean_public_bundle_fields`` (bundles).

Tests purs : ces filtres sont des ``classmethod`` sans accès base de données.
"""

from app.domain.mirror_sync import MirrorSyncService


def test_commentaire_exclu_de_la_fiche_meme_si_selectionne():
    clean = MirrorSyncService.clean_public_fields(["serial", "statut", "client", "commentaire"])
    assert "commentaire" not in clean, "le commentaire interne ne doit jamais être publié"
    # Les champs non sensibles sélectionnés restent publiés (choix superadmin).
    assert "statut" in clean
    assert "client" in clean
    assert "serial" in clean


def test_commentaire_exclu_du_bundle_meme_si_selectionne():
    clean = MirrorSyncService.clean_public_bundle_fields(["product_serial", "client", "commentaire"])
    assert "commentaire" not in clean
    assert "client" in clean
    assert "product_serial" in clean


def test_commentaire_est_bien_marque_sensitive():
    # Garde-fou : si le flag ``sensitive`` disparaissait, le filtre ne protégerait
    # plus rien — ce test casse alors volontairement.
    assert MirrorSyncService.PUBLIC_FIELDS["commentaire"].get("sensitive") is True
    assert MirrorSyncService.PUBLIC_BUNDLE_FIELDS["commentaire"].get("sensitive") is True
