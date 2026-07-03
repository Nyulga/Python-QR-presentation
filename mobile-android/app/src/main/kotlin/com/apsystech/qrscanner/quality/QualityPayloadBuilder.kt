package com.apsystech.qrscanner.quality

import com.apsystech.qrscanner.QualityCheckValueDto
import com.apsystech.qrscanner.QualitySaveItem

/**
 * Construit le payload `quality/save` a partir de valeurs deja lues cote UI (lot M17).
 *
 * Couche application : cette classe ne connait ni les vues Android ni Retrofit. MainActivity
 * lit l'etat des vues (valeur du spinner, commentaire, case « mise en stock ») et fournit des
 * [ItemInput]/[CheckInput] purs ; le builder applique **exactement** les memes regles de
 * repli (rule_id de secours, step_order/step_name par defaut, mapping des trois controles
 * historiques) que l'ancien code inline, sans recalculer aucune regle metier serveur.
 */
object QualityPayloadBuilder {

  /** Metadonnees d'un controle + valeur deja resolue depuis le spinner (cote UI). */
  data class CheckInput(
    val ruleId: Int?,
    val label: String?,
    val stepOrder: Int?,
    val stepName: String?,
    val isBlocking: Boolean,
    val value: String,
  )

  /** Un produit a enregistrer : metadonnees + valeurs deja lues depuis les vues. */
  data class ItemInput(
    val serial: String,
    val qualityStep: Int,
    val comment: String,
    val moveToStock: Boolean,
    val checks: List<CheckInput>,
  )

  fun buildChecks(checks: List<CheckInput>, qualityStep: Int): List<QualityCheckValueDto> =
    checks.mapIndexed { index, check ->
      QualityCheckValueDto(
        ruleId = check.ruleId?.toString().orEmpty().ifBlank { "default_$index" },
        label = check.label.orEmpty(),
        stepOrder = check.stepOrder ?: qualityStep,
        stepName = check.stepName ?: "Etape $qualityStep",
        isBlocking = check.isBlocking,
        value = check.value,
      )
    }

  fun buildItem(item: ItemInput): QualitySaveItem {
    val checks = buildChecks(item.checks, item.qualityStep)
    return QualitySaveItem(
      serial = item.serial,
      resultat = "en_attente",
      controleVisuel = checks.getOrNull(0)?.value ?: "en_attente",
      controleFonctionnel = checks.getOrNull(1)?.value ?: "en_attente",
      controleEtiquette = checks.getOrNull(2)?.value ?: "en_attente",
      commentaire = item.comment,
      checks = checks,
      qualityStep = item.qualityStep,
      moveToStock = item.moveToStock,
    )
  }

  fun buildItems(items: List<ItemInput>): List<QualitySaveItem> = items.map(::buildItem)
}
