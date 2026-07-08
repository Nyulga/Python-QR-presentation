package com.apsystech.qrscanner.ui

import android.widget.Spinner
import com.apsystech.qrscanner.MobileDashboardResponse
import com.apsystech.qrscanner.ProductCategoryDto
import com.apsystech.qrscanner.ProductFamilyDto

/**
 * Construit l'écran « Affectation Produit / sous-ensemble » du flux de lot : un sélecteur
 * Produit/Sous-ensemble applicable à tout le lot, puis une carte par numéro de série à affecter,
 * et les actions (enregistrer les affectations, retour scanner).
 *
 * Rôle : sortir de `MainActivity` le rendu, purement UI, de cet écran à comportement strictement
 * identique. Les coordinateurs du flux de lot (enregistrement réseau + état du scanner) restent
 * dans l'`Activity` et sont injectés en callbacks.
 * Couche : présentation (front mobile).
 *
 * Dépendances : [host] (primitives UI + spinner) et des callbacks vers l'`Activity` pour les
 * helpers partagés avec la fiche produit ([productCategoryOptions], [productFamilyOptions],
 * [bindProductCategorySpinners]), l'enregistrement ([onSaveAssignments], réseau + état) et la
 * navigation ([onBackToScanner]).
 * Effets de bord : uniquement l'ajout de vues ; le réseau est dans [onSaveAssignments].
 */
class BatchAssignmentScreenRenderer(
    private val host: NativeUiHost,
    private val productCategoryOptions: (MobileDashboardResponse) -> List<ProductCategoryDto>,
    private val productFamilyOptions: (MobileDashboardResponse, List<ProductCategoryDto>) -> List<ProductFamilyDto>,
    private val bindProductCategorySpinners: (
        familySpinner: Spinner,
        productSpinner: Spinner,
        families: List<ProductFamilyDto>,
        categories: List<ProductCategoryDto>,
        selectedProduct: String,
    ) -> Unit,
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
        val families = productFamilyOptions(response, categories)
        val familyChoices = listOf("") + families.map { it.name }
        val editors = linkedMapOf<String, ProductAssignmentEditor>()
        val lotFamilySpinner = host.uiSpinner("Produit pour tout le lot", familyChoices, "", root)
        val lotSpinner = host.uiSpinner("Sous-ensemble pour tout le lot", listOf(""), "", root)
        bindProductCategorySpinners(lotFamilySpinner, lotSpinner, families, categories, "")
        host.uiButton("Appliquer a toute la liste", root, true) {
            val lotProduct = host.uiSelected(lotSpinner)
            if (lotProduct.isBlank()) {
                host.uiText("Choisis d'abord un sous-ensemble pour le lot.", root, 15f, true)
                return@uiButton
            }
            val category = categories.firstOrNull { it.nom == lotProduct }
            editors.values.forEach { editor ->
                category?.familyId?.let { familyId ->
                    val familyName = families.firstOrNull { it.id == familyId }?.name.orEmpty()
                    host.uiSetSpinnerSelection(editor.familySpinner, familyName)
                }
                host.uiSetSpinnerSelection(editor.productSpinner, lotProduct)
            }
        }
        cleanSerials.forEach { serial ->
            val card = host.uiCard(root)
            host.uiText(serial, card, 16f, true)
            val familySpinner = host.uiSpinner("Produit", familyChoices, "", card)
            val productSpinner = host.uiSpinner("Sous-ensemble", listOf(""), "", card)
            bindProductCategorySpinners(familySpinner, productSpinner, families, categories, "")
            editors[serial] = ProductAssignmentEditor(familySpinner, productSpinner)
        }
        host.uiButton("Enregistrer les affectations", root, true) {
            onSaveAssignments(editors, categories)
        }
        host.uiButton("Retour scanner", root, false) { onBackToScanner() }
    }
}
