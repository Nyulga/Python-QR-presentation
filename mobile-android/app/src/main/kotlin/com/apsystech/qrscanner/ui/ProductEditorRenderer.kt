package com.apsystech.qrscanner.ui

import android.view.View
import android.widget.AdapterView
import android.widget.Spinner
import com.apsystech.qrscanner.MobileDashboardResponse
import com.apsystech.qrscanner.MobileReferenceDto
import com.apsystech.qrscanner.ProductCategoryDto
import com.apsystech.qrscanner.ProductDto
import com.apsystech.qrscanner.ProductFamilyDto
import com.apsystech.qrscanner.product.ProductAssignmentPayloadBuilder

/**
 * Construit la fiche produit / éditeur d'affectation : numéro de série, cascade
 * Produit → Sous-ensemble → Référence (M20), statut, champs admin, champs personnalisés,
 * puis les actions (enregistrer, historique, contrôle qualité, derniers logs).
 *
 * Rôle : sortir de `MainActivity` le rendu de l'unique écran vraiment interactif, à
 * comportement strictement identique. C'est l'extraction la plus sensible : la cascade
 * Référence (garde-fou « référence obligatoire », point c M20) repose sur des closures
 * locales (`refreshReferences`/`updateReferenceDesignation`) et un `var referenceOptions`
 * capturé par les listeners ET le bouton Enregistrer — tout ce bloc reste local à [render].
 * Couche : présentation (front mobile).
 *
 * Dépendances : [host] (primitives UI + spinner), et des callbacks vers l'`Activity` pour les
 * helpers partagés avec l'écran d'affectation de lot ([categoryIdForName],
 * [productCategoryOptions], [productFamilyOptions], [bindProductCategorySpinners]), l'action de
 * sauvegarde ([onSave], réseau + état) et la navigation ([onHistory], [onQuality]).
 * Effets de bord : uniquement l'ajout de vues ; le réseau est dans [onSave].
 */
class ProductEditorRenderer(
    private val host: NativeUiHost,
    private val categoryIdForName: (List<ProductCategoryDto>, String) -> Int?,
    private val productCategoryOptions: (MobileDashboardResponse) -> List<ProductCategoryDto>,
    private val productFamilyOptions: (MobileDashboardResponse, List<ProductCategoryDto>) -> List<ProductFamilyDto>,
    private val bindProductCategorySpinners: (
        familySpinner: Spinner,
        productSpinner: Spinner,
        families: List<ProductFamilyDto>,
        categories: List<ProductCategoryDto>,
        selectedProduct: String,
        extraOptions: List<String>,
    ) -> Unit,
    private val onSave: (
        serial: String,
        product: String,
        newProduct: String,
        status: String,
        client: String,
        dateFab: String,
        ordreFabrication: String,
        comment: String,
        productFamilyId: Int?,
        sousEnsembleId: Int?,
        customFields: Map<String, String>,
        referenceId: Int?,
    ) -> Unit,
    private val onHistory: (String) -> Unit,
    private val onQuality: (String) -> Unit,
) {
    private val root get() = host.uiContentRoot

    /** Rendu complet de la fiche produit (le conteneur est supposé déjà vidé en amont). */
    fun render(response: MobileDashboardResponse, product: ProductDto?, fallbackSerial: String) {
        val isAdmin = response.isAdmin
        val serialValue = product?.serial ?: fallbackSerial
        if (fallbackSerial.isNotBlank() && product == null) {
            host.uiText("Aucun produit actif trouve pour ce numero. Tu peux le creer ci-dessous.", root, 13f, true)
        }

        val serialInput = host.uiInput("Numero de serie", serialValue, root)
        val categories = productCategoryOptions(response)
        val families = productFamilyOptions(response, categories)
        val familyChoices = listOf("") + families.map { it.name }
        val productFamilySpinner = host.uiSpinner("Produit", familyChoices, product?.productFamily.orEmpty(), root)
        val productChoices = listOf("") + categories.map { it.nom } + if (isAdmin) listOf("Creer un nouveau sous-ensemble") else emptyList()
        val productSpinner = host.uiSpinner("Sous-ensemble", productChoices, product?.produit.orEmpty(), root)
        bindProductCategorySpinners(
            productFamilySpinner,
            productSpinner,
            families,
            categories,
            product?.produit.orEmpty(),
            if (isAdmin) listOf("Creer un nouveau sous-ensemble") else emptyList(),
        )
        // M20 : cascade Reference (Famille -> Sous-ensemble -> Reference). L'operateur choisit
        // une reference du sous-ensemble scanne ; la designation s'affiche en lecture seule.
        // L'operateur ne cree jamais de reference. Si le backend ne renvoie pas de references
        // (ancien serveur), la liste reste vide -> flux 2 niveaux inchange (reference_id null =
        // le serveur conserve l'ancienne valeur).
        val referenceTree = response.referenceTree.orEmpty()
        var referenceOptions: List<MobileReferenceDto> = emptyList()
        val referenceSpinner = host.uiSpinner("Reference", listOf(""), "", root)
        val referenceDesignationText = host.uiText("", root, 13f, false)
        fun updateReferenceDesignation() {
            val code = host.uiSelected(referenceSpinner)
            referenceDesignationText.text =
                referenceOptions.firstOrNull { it.code == code }?.designation.orEmpty()
        }
        fun refreshReferences(preselectCode: String = "") {
            val catId = categoryIdForName(categories, host.uiSelected(productSpinner))
            referenceOptions = referenceTree[catId?.toString()].orEmpty().filter { it.isActive }
            host.uiSetSpinnerItems(referenceSpinner, listOf("") + referenceOptions.map { it.code })
            if (preselectCode.isNotBlank()) host.uiSetSpinnerSelection(referenceSpinner, preselectCode)
            updateReferenceDesignation()
        }
        refreshReferences(product?.referenceCode.orEmpty())
        productSpinner.onItemSelectedListener = object : AdapterView.OnItemSelectedListener {
            override fun onItemSelected(parent: AdapterView<*>?, view: View?, position: Int, id: Long) {
                refreshReferences()
            }

            override fun onNothingSelected(parent: AdapterView<*>?) {
                refreshReferences()
            }
        }
        referenceSpinner.onItemSelectedListener = object : AdapterView.OnItemSelectedListener {
            override fun onItemSelected(parent: AdapterView<*>?, view: View?, position: Int, id: Long) {
                updateReferenceDesignation()
            }

            override fun onNothingSelected(parent: AdapterView<*>?) {
                updateReferenceDesignation()
            }
        }
        val newProductInput = if (isAdmin) {
            host.uiInput("Nouveau sous-ensemble", "", root)
        } else {
            null
        }
        val statusSpinner = host.uiSpinner("Statut", response.statuses.orEmpty(), product?.statut.orEmpty(), root)
        val clientInput = if (isAdmin) host.uiInput("Client", product?.client.orEmpty(), root) else null
        val dateFabInput = if (isAdmin) host.uiInput("Date fabrication", product?.dateFab.orEmpty(), root) else null
        val ordreFabricationInput = if (isAdmin) host.uiInput("Ordre fabrication", product?.ordreFabrication.orEmpty(), root) else null
        val commentInput = host.uiInput("Commentaire", product?.commentaire.orEmpty(), root, 3)
        val customEditors = mutableListOf<CustomFieldEditor>()
        response.customFields.orEmpty().forEach { field ->
            val fieldId = field.id
            val currentValue = response.customValues?.get(fieldId.toString()).orEmpty()
            val label = field.label.orEmpty().ifBlank { "Champ $fieldId" }
            if (field.fieldType == "select" && !field.options.isNullOrEmpty()) {
                val options = listOf("") + field.options.orEmpty()
                customEditors.add(CustomFieldEditor(fieldId, spinner = host.uiSpinner(label, options, currentValue, root)))
            } else {
                customEditors.add(CustomFieldEditor(fieldId, input = host.uiInput(label, currentValue, root)))
            }
        }

        host.uiButton("Enregistrer", root, true) {
            val selectedProduct = host.uiSelected(productSpinner)
            // M19 : traduction du choix UI vers la valeur API centralisee dans le builder.
            val apiProduct = ProductAssignmentPayloadBuilder.apiProductValue(selectedProduct)
            // M20 : reference choisie (null si aucune -> le serveur conserve l'ancienne).
            val selectedReferenceId =
                referenceOptions.firstOrNull { it.code == host.uiSelected(referenceSpinner) }?.id
            // M20 point c : reference obligatoire quand le sous-ensemble en propose. Garde-fou
            // UX (retour immediat) ; le serveur reste la source de verite (400/409). Si le
            // sous-ensemble n'a aucune reference, on laisse passer (le serveur tranchera).
            if (referenceOptions.isNotEmpty() && selectedReferenceId == null) {
                host.uiText(
                    "Reference obligatoire : choisis une reference pour ce sous-ensemble.",
                    root,
                    15f,
                    true,
                )
            } else onSave(
                serialInput.text?.toString().orEmpty(),
                apiProduct,
                newProductInput?.text?.toString().orEmpty(),
                host.uiSelected(statusSpinner),
                clientInput?.text?.toString().orEmpty(),
                dateFabInput?.text?.toString().orEmpty(),
                ordreFabricationInput?.text?.toString().orEmpty(),
                commentInput.text?.toString().orEmpty(),
                families.firstOrNull { it.name == host.uiSelected(productFamilySpinner) }?.id,
                categoryIdForName(categories, selectedProduct),
                customEditors.associate { editor ->
                    editor.fieldId.toString() to (
                        editor.spinner?.let { host.uiSelected(it) }
                            ?: editor.input?.text?.toString().orEmpty()
                        )
                },
                selectedReferenceId,
            )
        }

        if (product != null) {
            host.uiButton("Historique produit", root, false) { onHistory(product.serial.orEmpty()) }
            host.uiButton("Controle qualite", root, false) { onQuality(product.serial.orEmpty()) }
            val logs = response.productLogs.orEmpty()
            if (logs.isNotEmpty()) {
                host.uiSection("Derniers logs", root)
                logs.forEach { log ->
                    host.uiText("${log.createdAt.orEmpty()} - ${log.action.orEmpty()} - ${log.username ?: "system"}", root, 14f, false)
                }
            }
        }
    }
}
