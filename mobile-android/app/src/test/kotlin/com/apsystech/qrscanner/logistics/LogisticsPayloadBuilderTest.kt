package com.apsystech.qrscanner.logistics

import org.junit.Assert.assertEquals
import org.junit.Test

/**
 * Filet M21 : verrouille la fusion champs-de-lot / champs-par-produit des payloads
 * bundle/expedition. Regle : les champs du lot s'appliquent a tous, puis les champs
 * saisis sur la carte produit prennent le dessus pour le meme identifiant.
 */
class LogisticsPayloadBuilderTest {

  @Test
  fun items_apply_batch_fields_then_row_overrides_per_serial() {
    val result = LogisticsPayloadBuilder.items(
      serials = listOf("A", "B"),
      batchCustomFields = mapOf("c" to "batch"),
      rowCustomFieldsBySerial = mapOf("A" to mapOf("c" to "rowA", "d" to "dA"))
    )

    assertEquals(2, result.size)

    // A : le champ "c" de la ligne ecrase celui du lot ; "d" (ligne) s'ajoute.
    assertEquals("A", result[0].serial)
    assertEquals(mapOf("c" to "rowA", "d" to "dA"), result[0].customFields)

    // B : aucune saisie ligne -> uniquement les champs du lot.
    assertEquals("B", result[1].serial)
    assertEquals(mapOf("c" to "batch"), result[1].customFields)
  }

  @Test
  fun items_empty_serials_gives_empty_list() {
    val result = LogisticsPayloadBuilder.items(
      serials = emptyList(),
      batchCustomFields = mapOf("c" to "batch"),
      rowCustomFieldsBySerial = emptyMap()
    )
    assertEquals(0, result.size)
  }
}
