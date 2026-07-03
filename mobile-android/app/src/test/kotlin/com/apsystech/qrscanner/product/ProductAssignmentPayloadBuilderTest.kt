package com.apsystech.qrscanner.product

import org.junit.Assert.assertEquals
import org.junit.Test

/**
 * Filet M19 : verrouille la construction du payload `product/save`. Points sensibles :
 * traduction du choix « nouveau sous-ensemble » vers la valeur API, et emplacement derive
 * du statut (« produit fabrique » -> stock, sinon vide).
 */
class ProductAssignmentPayloadBuilderTest {

  @Test
  fun apiProductValue_maps_new_subset_choice_to_api_value() {
    assertEquals(
      "Creer un nouvel article",
      ProductAssignmentPayloadBuilder.apiProductValue("Creer un nouveau sous-ensemble")
    )
  }

  @Test
  fun apiProductValue_passes_through_normal_choices() {
    assertEquals("Module X", ProductAssignmentPayloadBuilder.apiProductValue("Module X"))
    assertEquals("", ProductAssignmentPayloadBuilder.apiProductValue(""))
  }

  @Test
  fun build_places_in_stock_when_status_is_finished_manufacturing() {
    val req = ProductAssignmentPayloadBuilder.build(
      csrfToken = "t", serial = "S1", product = "Module", newProduct = "",
      status = "Produit fabrique", client = "C", dateFab = "2026-01-01",
      ordreFabrication = "OF", comment = "c",
      productFamilyId = 3, sousEnsembleId = 7, customFields = mapOf("1" to "x"),
      finishedManufacturingStatus = "Produit fabrique", stockLocation = "Stock",
    )
    assertEquals("Stock", req.emplacement)
    assertEquals("S1", req.serial)
    assertEquals("Module", req.produit)
    assertEquals("Module", req.produitSelect)
    assertEquals(3, req.productFamilyId)
    assertEquals(7, req.sousEnsembleId)
    assertEquals(mapOf("1" to "x"), req.customFields)
  }

  @Test
  fun build_leaves_emplacement_blank_for_other_status() {
    val req = ProductAssignmentPayloadBuilder.build(
      csrfToken = "t", serial = "S1", product = "Module", newProduct = "",
      status = "Controle qualite en cours", client = "", dateFab = "",
      ordreFabrication = "", comment = "",
      productFamilyId = null, sousEnsembleId = null, customFields = emptyMap(),
      finishedManufacturingStatus = "Produit fabrique", stockLocation = "Stock",
    )
    assertEquals("", req.emplacement)
  }

  @Test
  fun build_passes_reference_id_when_provided_and_null_by_default() {
    // M20 : reference_id facultatif — transmis si fourni, null sinon (serveur conserve).
    val withRef = ProductAssignmentPayloadBuilder.build(
      csrfToken = "t", serial = "S1", product = "Module", newProduct = "",
      status = "", client = "", dateFab = "", ordreFabrication = "", comment = "",
      productFamilyId = null, sousEnsembleId = 2, customFields = emptyMap(),
      finishedManufacturingStatus = "Produit fabrique", stockLocation = "Stock",
      referenceId = 9,
    )
    assertEquals(9, withRef.referenceId)

    val withoutRef = ProductAssignmentPayloadBuilder.build(
      csrfToken = "t", serial = "S1", product = "Module", newProduct = "",
      status = "", client = "", dateFab = "", ordreFabrication = "", comment = "",
      productFamilyId = null, sousEnsembleId = 2, customFields = emptyMap(),
      finishedManufacturingStatus = "Produit fabrique", stockLocation = "Stock",
    )
    assertEquals(null, withoutRef.referenceId)
  }
}
