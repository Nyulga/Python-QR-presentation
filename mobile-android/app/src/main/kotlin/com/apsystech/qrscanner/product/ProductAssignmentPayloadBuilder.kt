package com.apsystech.qrscanner.product

import com.apsystech.qrscanner.SaveProductRequest

/**
 * Construit le payload `product/save` (affectation / edition produit) — lot M19.
 *
 * Couche application : ne connait ni les vues Android ni Retrofit. MainActivity lit l'etat
 * de l'ecran d'edition et fournit des valeurs simples ; le builder applique **exactement**
 * les memes regles que l'ancien code inline (traduction du choix « nouveau sous-ensemble »,
 * emplacement derive du statut, aucun champ perdu). C'est aussi le point d'insertion prevu
 * pour `reference_id` a l'arrivee du backend References (lot M20).
 */
object ProductAssignmentPayloadBuilder {

  /** Choix UI d'admin pour creer un sous-ensemble a la volee. */
  const val NEW_SUBSET_UI_CHOICE = "Creer un nouveau sous-ensemble"
  private const val NEW_ARTICLE_API_VALUE = "Creer un nouvel article"

  /** Traduit le choix UI « Creer un nouveau sous-ensemble » vers la valeur attendue par l'API. */
  fun apiProductValue(selectedProduct: String): String =
    if (selectedProduct == NEW_SUBSET_UI_CHOICE) NEW_ARTICLE_API_VALUE else selectedProduct

  /**
   * Regle metier conservee : un produit passe au statut « produit fabrique » est place en
   * stock ; sinon l'emplacement reste vide (le serveur decide). Aucun champ perdu par rapport
   * a l'ancien code inline.
   */
  fun build(
    csrfToken: String,
    serial: String,
    product: String,
    newProduct: String,
    status: String,
    client: String,
    dateFab: String,
    ordreFabrication: String,
    comment: String,
    productFamilyId: Int?,
    sousEnsembleId: Int?,
    customFields: Map<String, String>,
    finishedManufacturingStatus: String,
    stockLocation: String,
    referenceId: Int? = null,
  ): SaveProductRequest = SaveProductRequest(
    csrfToken = csrfToken,
    serial = serial,
    produit = product,
    produitSelect = product,
    produitNew = newProduct,
    productFamilyId = productFamilyId,
    sousEnsembleId = sousEnsembleId,
    statut = status,
    emplacement = if (status == finishedManufacturingStatus) stockLocation else "",
    client = client,
    dateFab = dateFab,
    ordreFabrication = ordreFabrication,
    commentaire = comment,
    customFields = customFields,
    // M20 : reference choisie (facultatif ; null = le serveur conserve l'ancienne).
    referenceId = referenceId,
  )
}
