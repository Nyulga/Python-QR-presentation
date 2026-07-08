package com.apsystech.qrscanner.ui

import com.apsystech.qrscanner.MobileQualityResponse
import com.apsystech.qrscanner.QualityRuleDto

/**
 * Construit l'écran de contrôle qualité : par produit, l'étape courante, les contrôles
 * (spinner par règle) et le commentaire, à partir d'un [MobileQualityResponse].
 *
 * Rôle : sortir de `MainActivity` le rendu, purement UI, de l'écran qualité, à comportement
 * strictement identique.
 * Couche : présentation (front mobile).
 *
 * Dépendances :
 * - [host] : primitives UI partagées (voir [NativeUiHost]) ;
 * - [onRenderFeedback] : rendu du bandeau de retour serveur (reste dans l'`Activity` car
 *   `qualityFeedbackLines` est aussi utilisé par les messages de dialogue de sauvegarde) ;
 * - [onSaveQuality] : action métier du bouton (réseau + état + re-rendu), reste dans l'`Activity` ;
 * - [onOpenProcedure] : ouverture de la procédure PDF d'un contrôle (réseau + viewer), reste
 *   dans l'`Activity` — l'APK est en lecture seule sur la procédure (backend v2.61.0).
 *
 * Les helpers purs `qualityOptions` / `qualityLabel` / `defaultQualityRules` sont ici car ils
 * ne servaient qu'au rendu. `qualityValue` (inverse de `qualityLabel`) reste dans l'`Activity`
 * (utilisé à la sauvegarde). Effets de bord : uniquement l'ajout de vues.
 */
class QualityScreenRenderer(
    private val host: NativeUiHost,
    private val onRenderFeedback: (MobileQualityResponse) -> Unit,
    private val onSaveQuality: (editors: List<QualityEditor>, batchSerials: List<String>) -> Unit,
    private val onOpenProcedure: (ruleId: Int) -> Unit,
) {
    private val root get() = host.uiContentRoot

    /** Rendu complet de l'écran qualité (le conteneur est supposé déjà vidé en amont). */
    fun render(
        response: MobileQualityResponse,
        feedback: MobileQualityResponse?,
        batchSerials: List<String>,
    ) {
        onRenderFeedback(feedback ?: response)
        val editors = mutableListOf<QualityEditor>()
        val options = qualityOptions(response.qualityLabels)
        response.products.orEmpty().forEach { product ->
            val card = host.uiCard(root)
            val productLabel = listOf(product.productFamily.orEmpty(), product.produit.orEmpty())
                .filter { it.isNotBlank() }
                .joinToString(" / ")
            host.uiText("${product.serial.orEmpty()} - $productLabel", card, 15f, true)
            host.uiText("Statut : ${product.statut.orEmpty()}", card, 13f, false)
            val quality = response.qualityBySerial?.get(product.serial.orEmpty())
            val plan = response.qualityPlanBySerial?.get(product.serial.orEmpty())
            val currentStep = plan?.currentStep ?: quality?.currentStep ?: 1
            val currentStepName = plan?.currentStepName.orEmpty().ifBlank { "Etape $currentStep" }
            host.uiText(
                "$currentStepName - ${(plan?.completedSteps ?: quality?.completedSteps ?: 0)} / ${(plan?.totalSteps ?: quality?.totalSteps ?: 1)} etape(s) validee(s)",
                card,
                13f,
                true,
            )
            val rules = plan?.currentRules
                .orEmpty()
                .ifEmpty {
                    response.qualityRulesByProduct
                        ?.get(product.produit.orEmpty())
                        .orEmpty()
                        .filter { (it.stepOrder ?: 1) == currentStep }
                }
                .ifEmpty { defaultQualityRules(product.produit.orEmpty(), currentStep, currentStepName) }
            val savedByLabel = quality?.checks.orEmpty().associateBy { it.label }
            val checkEditors = rules.mapIndexed { index, rule ->
                val label = rule.label.orEmpty().ifBlank { "Controle ${index + 1}" }
                val displayLabel = if (rule.isBlocking) "$label (bloquant)" else "$label (non bloquant)"
                val saved = savedByLabel[label]?.value ?: "en_attente"
                val editor = QualityCheckEditor(
                    rule = rule,
                    spinner = host.uiSpinner(displayLabel, options.map { it.second }, qualityLabel(options, saved), card),
                )
                // v0.9.63 : aide + procédure PDF par contrôle (affichés seulement si présents).
                rule.helpText?.takeIf { it.isNotBlank() }?.let { host.uiText(it, card, 12f, false) }
                if (rule.hasProcedurePdf) {
                    rule.id?.let { ruleId -> host.uiButton("Procedure", card, false) { onOpenProcedure(ruleId) } }
                }
                editor
            }
            val commentInput = host.uiInput("Commentaire qualite", quality?.commentaire.orEmpty(), card, 2)
            val moveToStockInput = host.uiCheckBox("Fiche fin fabrication requise avant stock", false, card)
            moveToStockInput.isEnabled = false
            editors.add(
                QualityEditor(
                    serial = product.serial.orEmpty(),
                    checkEditors = checkEditors,
                    commentInput = commentInput,
                    moveToStockInput = moveToStockInput,
                    options = options,
                    qualityStep = currentStep,
                ),
            )
        }
        if (editors.isEmpty()) {
            host.uiText("Aucun controle qualite en attente.", root, 15f, true)
        } else {
            host.uiButton("Enregistrer le controle qualite", root, true) {
                onSaveQuality(editors, batchSerials)
            }
        }
    }

    /** Options d'état QC (valeur interne → libellé affiché), avec repli par défaut. */
    private fun qualityOptions(labels: Map<String, String>?): List<Pair<String, String>> {
        val source = labels ?: mapOf(
            "en_attente" to "A controler",
            "ok" to "Controle OK",
            "ko" to "Non conforme",
        )
        return listOf("en_attente", "ok", "ko").map { value -> value to (source[value] ?: value) }
    }

    /** Libellé affiché pour une valeur d'état (repli sur la 1re option). */
    private fun qualityLabel(options: List<Pair<String, String>>, value: String?): String {
        return options.firstOrNull { it.first == value }?.second ?: options.first().second
    }

    /** Règles QC par défaut (visuel/fonctionnel/étiquette) quand aucune n'est configurée. */
    private fun defaultQualityRules(productName: String, stepOrder: Int, stepName: String): List<QualityRuleDto> {
        return listOf(
            QualityRuleDto(productName = productName, label = "Controle visuel", stepOrder = stepOrder, stepName = stepName, sortOrder = 1, isDefault = true),
            QualityRuleDto(productName = productName, label = "Controle fonctionnel", stepOrder = stepOrder, stepName = stepName, sortOrder = 2, isDefault = true),
            QualityRuleDto(productName = productName, label = "Controle etiquette", stepOrder = stepOrder, stepName = stepName, sortOrder = 3, isDefault = true),
        )
    }
}
