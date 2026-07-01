package com.apsystech.qrscanner.customfields

/**
 * Construit les valeurs de champs personnalises envoyees aux endpoints mobiles.
 *
 * Couche application Android : cette classe ne connait ni les vues Android ni Retrofit.
 * Elle garde la regle de compatibilite historique : les payloads logistique
 * ignorent les valeurs vides, tandis que les payloads de fabrication conservent
 * les cles de la ligne pour laisser le serveur appliquer ses validations.
 */
object CustomFieldPayloadBuilder {
  fun nonBlankValues(valuesByFieldId: Map<Int, String>): Map<String, String> {
    return valuesByFieldId
      .mapValues { it.value.trim() }
      .filterValues { it.isNotBlank() }
      .mapKeys { it.key.toString() }
  }

  fun mergeBatchValuesIntoRow(
    batchValuesByFieldId: Map<Int, String>,
    rowValuesByFieldId: Map<Int, String>
  ): Map<String, String> {
    val cleanBatchValues = batchValuesByFieldId.mapValues { it.value.trim() }
    return rowValuesByFieldId.map { (fieldId, rowValue) ->
      val batchValue = cleanBatchValues[fieldId].orEmpty()
      fieldId.toString() to batchValue.ifBlank { rowValue.trim() }
    }.toMap()
  }
}
