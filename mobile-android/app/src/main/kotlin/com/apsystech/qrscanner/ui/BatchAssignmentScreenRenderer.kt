package com.apsystech.qrscanner.ui

import android.view.View
import android.widget.AdapterView
import com.apsystech.qrscanner.MobileDashboardResponse
import com.apsystech.qrscanner.ProductCategoryDto

/**
 * Construit l'écran « Affectation sous-ensemble / référence » du flux de lot : un sélecteur
 * applicable à tout le lot, puis une carte par numéro de série, et les actions (enregistrer,
 * retour scanner).
 *
 * Alignement mobile ↔ web : on **affecte par sous-ensemble** ; la **famille produit est
 * dérivée** du sous-ensemble (affichée en lecture seule, jamais saisie) ; une fois le
 * sous-ensemble choisi, l'opérateur choisit une **référence** parmi celles du sous-ensemble
 * (code + désignation), et le QC résout alors les règles propres à cette référence. La
 * référence est **obligatoire** dès que le sous-ensemble en propose (garde-fou identique à
 * l'éditeur produit ; le serveur reste juge).
 * Couche : présentation (front mobile).
 *
 * Dépendances : [host] (primitives UI), [productCategoryOptions] (catalogue sous-ensembles),
 * [onSaveAssignments] (réseau + état) et [onBackToScanner] (navigation).
 * Effets de bord : uniquement l'ajout de vues ; le réseau est dans [onSaveAssignments].
 */
class BatchAssignmentScreenRenderer(
    private val host: NativeUiHost,
    private val productCategoryOptions: (MobileDashboardResponse) -> List<ProductCategoryDto>,
    private val onSaveAssignments: (
        editors: Map<String, ProductAssignmentEditor>,
        categories: List<ProductCategoryDto>,
    ) -> Unit,
    private val onBackToScanner: () -> Unit,
) {
    private val root get() = host.uiContentRoot

    /** Écran d'affectation (le conteneur est supposé déjà vidé en amont). */
    fun render(response: MobileDashboardResponse, cleanSerials: List<String>) {
        host.uiText("Affecte les numeros non definis avant de lancer le controle qualite.", root, 15f, true)
        val categories = productCategoryOptions(response)
        val referenceTree = response.referenceTree.orEmpty()
        // Alignement : on liste TOUS les sous-ensembles (la famille se déduit du choix).
        val sousEnsembleChoices = listOf("") + categories.map { it.nom }
        val editors = linkedMapOf<String, ProductAssignmentEditor>()

        // --- Sélecteur applicable à tout le lot ---
        val lotSpinner = host.uiSpinner("Sous-ensemble pour tout le lot", sousEnsembleChoices, "", root)
        val lotFamily = host.uiText("", root, 13f, false)
        val lotReference = ReferenceSelector(host, root, referenceTree, categories) { host.uiSelected(lotSpinner) }
        lotSpinner.onItemSelectedListener = onSousEnsembleChanged {
            lotFamily.text = derivedFamilyLabel(categories, host.uiSelected(lotSpinner))
            lotReference.refresh()
        }
        lotReference.refresh()

        host.uiButton("Appliquer a toute la liste", root, true) {
            val lotSousEnsemble = host.uiSelected(lotSpinner)
            if (lotSousEnsemble.isBlank()) {
                host.uiText("Choisis d'abord un sous-ensemble pour le lot.", root, 15f, true)
                return@uiButton
            }
            val lotReferenceCode = lotReference.selectedReferenceCode()
            editors.values.forEach { editor ->
                // Sélectionner le sous-ensemble déclenche le listener de la carte
                // (famille dérivée + références rechargées), puis on propage la référence.
                host.uiSetSpinnerSelection(editor.productSpinner, lotSousEnsemble)
                if (lotReferenceCode.isNotBlank()) editor.referenceSelector.selectByCode(lotReferenceCode)
            }
        }

        // --- Une carte par numéro de série ---
        cleanSerials.forEach { serial ->
            val card = host.uiCard(root)
            host.uiText(serial, card, 16f, true)
            val productSpinner = host.uiSpinner("Sous-ensemble", sousEnsembleChoices, "", card)
            val family = host.uiText("", card, 13f, false)
            val referenceSelector =
                ReferenceSelector(host, card, referenceTree, categories) { host.uiSelected(productSpinner) }
            productSpinner.onItemSelectedListener = onSousEnsembleChanged {
                family.text = derivedFamilyLabel(categories, host.uiSelected(productSpinner))
                referenceSelector.refresh()
            }
            referenceSelector.refresh()
            editors[serial] = ProductAssignmentEditor(productSpinner, referenceSelector)
        }

        host.uiButton("Enregistrer les affectations", root, true) {
            val missingSousEnsemble = editors
                .filter { (_, editor) -> host.uiSelected(editor.productSpinner).isBlank() }
                .keys
            if (missingSousEnsemble.isNotEmpty()) {
                host.uiText(
                    "Renseigne le sous-ensemble pour : ${missingSousEnsemble.joinToString(", ")}",
                    root,
                    15f,
                    true,
                )
                return@uiButton
            }
            // Garde-fou « référence obligatoire » (aligné sur l'éditeur produit / le web) :
            // quand le sous-ensemble propose des références, il faut en choisir une.
            val missingReference = editors
                .filter { (_, editor) ->
                    editor.referenceSelector.hasOptions() && editor.referenceSelector.selectedReferenceId() == null
                }
                .keys
            if (missingReference.isNotEmpty()) {
                host.uiText("Reference obligatoire pour : ${missingReference.joinToString(", ")}", root, 15f, true)
                return@uiButton
            }
            onSaveAssignments(editors, categories)
        }
        host.uiButton("Retour scanner", root, false) { onBackToScanner() }
    }

    /** Libellé « Famille : X » déduit du sous-ensemble (vide si inconnu). */
    private fun derivedFamilyLabel(categories: List<ProductCategoryDto>, sousEnsembleName: String): String {
        val family = categories.firstOrNull { it.nom == sousEnsembleName }?.familyName.orEmpty()
        return if (family.isBlank()) "" else "Famille : $family"
    }

    /** Fabrique un listener de spinner qui exécute [action] à chaque (dé)sélection. */
    private fun onSousEnsembleChanged(action: () -> Unit) = object : AdapterView.OnItemSelectedListener {
        override fun onItemSelected(parent: AdapterView<*>?, view: View?, position: Int, id: Long) = action()
        override fun onNothingSelected(parent: AdapterView<*>?) = action()
    }
}
