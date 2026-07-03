package com.apsystech.qrscanner.manufacturing

import com.apsystech.qrscanner.ManufacturingSaveItem
import com.apsystech.qrscanner.ManufacturingStockItem

/**
 * Construit les payloads `manufacturing/save` (fin de fabrication) et
 * `manufacturing/stock` (mise en stock) a partir de valeurs deja lues cote UI (lot M18).
 *
 * Couche application : ne connait ni les vues Android ni Retrofit. MainActivity lit l'etat
 * des vues (dates, ordre de fabrication, champs personnalises) et fournit des entrees pures.
 * Le builder applique **exactement** les memes regles que l'ancien code inline :
 * - la date / l'ordre de fabrication du lot priment ; a defaut on prend la valeur de la ligne ;
 * - les champs personnalises (globaux + specifiques par serial) sont fournis deja fusionnes
 *   (via CustomFieldPayloadBuilder) et transmis tels quels ;
 * - on ne perd aucun champ ; les valeurs vides restent vides pour laisser le serveur valider.
 */
object ManufacturingPayloadBuilder {

  /** Entree fin de fabrication : valeurs de la ligne (avant repli sur le lot). */
  data class FinishInput(
    val serial: String,
    val rowDate: String,
    val rowOrder: String,
    val customFields: Map<String, String>,
  )

  /** Entree mise en stock. */
  data class StockInput(
    val serial: String,
    val customFields: Map<String, String>,
  )

  /**
   * @param batchDate date de fabrication du lot (deja trimmee cote appelant), prioritaire.
   * @param batchOrder ordre de fabrication du lot (deja trimme cote appelant), prioritaire.
   */
  fun finishItems(
    batchDate: String,
    batchOrder: String,
    inputs: List<FinishInput>,
  ): List<ManufacturingSaveItem> =
    inputs.map { input ->
      ManufacturingSaveItem(
        serial = input.serial,
        dateFab = batchDate.ifBlank { input.rowDate.trim() },
        ordreFabrication = batchOrder.ifBlank { input.rowOrder.trim() },
        customFields = input.customFields,
      )
    }

  fun stockItems(inputs: List<StockInput>): List<ManufacturingStockItem> =
    inputs.map { ManufacturingStockItem(serial = it.serial, customFields = it.customFields) }

  /** Serials dont la date OU l'ordre de fabrication est vide (validation bloquante avant envoi). */
  fun invalidFinishSerials(items: List<ManufacturingSaveItem>): List<String> =
    items.filter { it.dateFab.isBlank() || it.ordreFabrication.isBlank() }.map { it.serial }
}
