package com.apsystech.qrscanner.customfields

import org.junit.Assert.assertEquals
import org.junit.Test

/**
 * Filet M21 : verrouille les regles de construction des valeurs de champs personnalises.
 * Ces regles (trim, suppression des vides, priorite batch/ligne) sont exactement le genre
 * de logique que les futurs builders qualite/fabrication (M17/M18) doivent preserver.
 */
class CustomFieldPayloadBuilderTest {

  @Test
  fun nonBlankValues_trims_values_drops_blanks_and_stringifies_keys() {
    val result = CustomFieldPayloadBuilder.nonBlankValues(
      mapOf(1 to " a ", 2 to "   ", 3 to "b")
    )
    assertEquals(mapOf("1" to "a", "3" to "b"), result)
  }

  @Test
  fun nonBlankValues_empty_input_gives_empty() {
    assertEquals(emptyMap<String, String>(), CustomFieldPayloadBuilder.nonBlankValues(emptyMap()))
  }

  @Test
  fun mergeBatch_batch_value_wins_when_present() {
    val result = CustomFieldPayloadBuilder.mergeBatchValuesIntoRow(
      batchValuesByFieldId = mapOf(1 to " b1 "),
      rowValuesByFieldId = mapOf(1 to "r1", 2 to "r2")
    )
    // Champ 1 : valeur de lot (trim) prioritaire ; champ 2 : pas de valeur de lot -> ligne.
    assertEquals(mapOf("1" to "b1", "2" to "r2"), result)
  }

  @Test
  fun mergeBatch_blank_batch_falls_back_to_row_trimmed() {
    val result = CustomFieldPayloadBuilder.mergeBatchValuesIntoRow(
      batchValuesByFieldId = mapOf(1 to "   "),
      rowValuesByFieldId = mapOf(1 to " r1 ")
    )
    assertEquals(mapOf("1" to "r1"), result)
  }

  @Test
  fun mergeBatch_iterates_row_keys_only_ignores_batch_only_keys() {
    val result = CustomFieldPayloadBuilder.mergeBatchValuesIntoRow(
      batchValuesByFieldId = mapOf(9 to "orphan"),
      rowValuesByFieldId = mapOf(1 to "r1")
    )
    assertEquals(mapOf("1" to "r1"), result)
  }
}
