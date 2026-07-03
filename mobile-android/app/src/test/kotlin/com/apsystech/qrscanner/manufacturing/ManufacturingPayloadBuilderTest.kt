package com.apsystech.qrscanner.manufacturing

import org.junit.Assert.assertEquals
import org.junit.Test

/**
 * Filet M18 : verrouille la construction des payloads fin de fabrication / mise en stock.
 * Points sensibles : priorite date/OF du lot sur la ligne, aucun champ personnalise perdu,
 * validation des lignes sans date ou sans ordre de fabrication.
 */
class ManufacturingPayloadBuilderTest {

  @Test
  fun finishItems_batch_date_and_order_take_priority_over_row() {
    val items = ManufacturingPayloadBuilder.finishItems(
      batchDate = "2026-07-02",
      batchOrder = "OF-1",
      inputs = listOf(
        ManufacturingPayloadBuilder.FinishInput(
          serial = "A", rowDate = " 2000-01-01 ", rowOrder = " OF-ROW ",
          customFields = mapOf("1" to "x")
        )
      )
    )
    assertEquals(1, items.size)
    assertEquals("A", items[0].serial)
    assertEquals("2026-07-02", items[0].dateFab)
    assertEquals("OF-1", items[0].ordreFabrication)
    assertEquals(mapOf("1" to "x"), items[0].customFields)
  }

  @Test
  fun finishItems_fall_back_to_trimmed_row_when_batch_blank() {
    val items = ManufacturingPayloadBuilder.finishItems(
      batchDate = "",
      batchOrder = "",
      inputs = listOf(
        ManufacturingPayloadBuilder.FinishInput(
          serial = "A", rowDate = " 2026-01-05 ", rowOrder = " OF-9 ",
          customFields = emptyMap()
        )
      )
    )
    assertEquals("2026-01-05", items[0].dateFab)
    assertEquals("OF-9", items[0].ordreFabrication)
  }

  @Test
  fun invalidFinishSerials_flags_blank_date_or_order() {
    val items = ManufacturingPayloadBuilder.finishItems(
      batchDate = "",
      batchOrder = "",
      inputs = listOf(
        ManufacturingPayloadBuilder.FinishInput("OK", " 2026-01-01 ", " OF-1 ", emptyMap()),
        ManufacturingPayloadBuilder.FinishInput("NODATE", "", " OF-2 ", emptyMap()),
        ManufacturingPayloadBuilder.FinishInput("NOORDER", " 2026-01-02 ", "", emptyMap()),
      )
    )
    assertEquals(listOf("NODATE", "NOORDER"), ManufacturingPayloadBuilder.invalidFinishSerials(items))
  }

  @Test
  fun stockItems_keep_serial_and_custom_fields() {
    val items = ManufacturingPayloadBuilder.stockItems(
      listOf(ManufacturingPayloadBuilder.StockInput("A", mapOf("2" to "v")))
    )
    assertEquals(1, items.size)
    assertEquals("A", items[0].serial)
    assertEquals(mapOf("2" to "v"), items[0].customFields)
  }
}
