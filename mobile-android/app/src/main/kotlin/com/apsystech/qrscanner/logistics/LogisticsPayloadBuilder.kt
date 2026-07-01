package com.apsystech.qrscanner.logistics

import com.apsystech.qrscanner.MobileLogisticsItem

/**
 * Fabrique la partie par-produit des payloads bundle/expedition.
 *
 * Les champs du lot s'appliquent a tous les produits, puis les champs saisis
 * sur la carte du produit prennent le dessus pour le meme identifiant.
 */
object LogisticsPayloadBuilder {
  fun items(
    serials: List<String>,
    batchCustomFields: Map<String, String>,
    rowCustomFieldsBySerial: Map<String, Map<String, String>>
  ): List<MobileLogisticsItem> {
    return serials.map { serial ->
      MobileLogisticsItem(
        serial = serial,
        customFields = batchCustomFields + rowCustomFieldsBySerial[serial].orEmpty()
      )
    }
  }
}
