package com.apsystech.qrscanner.ui

import com.apsystech.qrscanner.MobileLogisticsContextResponse
import com.apsystech.qrscanner.ProductDto
import com.apsystech.qrscanner.SystemFieldDto

/**
 * Construit l'écran d'actions logistiques (préparation d'un bon de livraison) : par produit
 * en stock, ses champs logistiques spécifiques, puis les champs du lot (système + perso),
 * le numéro de commande, la sélection de bundles expédiables et les boutons d'action.
 *
 * Rôle : sortir de `MainActivity` le rendu, purement UI, de l'écran logistique, à comportement
 * strictement identique.
 * Couche : présentation (front mobile).
 *
 * C'est l'écran le plus couplé à l'état de l'`Activity` (produits du lot, options client,
 * conversion des éditeurs en payload). Ces morceaux « stateful » restent dans l'`Activity` et
 * sont injectés en callbacks :
 * - [productBySerial] : produit du lot pour un numéro (= `batchProducts[it]`) ;
 * - [clientOptions] : options client pour le champ système « client » de repli ;
 * - [buildSystemEditor] : construction d'un éditeur de champ système (= `addSystemFieldEditor`,
 *   qui lit l'état et applique les règles d'options) ;
 * - [commonCustomValueFor] : valeur commune d'un champ perso sur le lot ;
 * - [onShip] : action « bon de livraison » (conversion éditeurs → payload + réseau, côté `Activity`) ;
 * - [onBackToScanner] : retour au scanner logistique.
 *
 * Effets de bord : uniquement l'ajout de vues ; le réseau est dans [onShip].
 */
class LogisticsActionsRenderer(
    private val host: NativeUiHost,
    private val productBySerial: (String) -> ProductDto?,
    private val clientOptions: () -> List<String>,
    private val buildSystemEditor: (SystemFieldDto, List<String>, MobileLogisticsContextResponse) -> SystemFieldEditor,
    private val commonCustomValueFor: (List<String>, Int, MobileLogisticsContextResponse) -> String,
    private val onShip: (
        systemEditors: List<SystemFieldEditor>,
        customEditors: List<CustomFieldEditor>,
        orderNumber: String,
        serials: List<String>,
        itemCustomEditorsBySerial: Map<String, List<CustomFieldEditor>>,
        bundleSerials: List<String>,
    ) -> Unit,
    private val onBackToScanner: () -> Unit,
) {
    private val root get() = host.uiContentRoot

    /** Rendu complet de l'écran logistique (le conteneur est supposé déjà vidé en amont). */
    fun render(serials: List<String>, context: MobileLogisticsContextResponse) {
        host.uiText("${serials.size} produit(s) en stock selectionne(s).", root, 16f, true)
        val itemCustomEditorsBySerial = mutableMapOf<String, List<CustomFieldEditor>>()
        serials.forEach { serial ->
            val product = productBySerial(serial)
            val card = host.uiCard(root)
            host.uiText(serial, card, 15f, true)
            val productLabel = listOf(product?.productFamily.orEmpty(), product?.produit.orEmpty())
                .filter { it.isNotBlank() }
                .joinToString(" / ")
            host.uiText(productLabel.ifBlank { "Produit non renseigne" }, card, 13f, false)
            host.uiText("Client : ${product?.client.orEmpty().ifBlank { "non renseigne" }}", card, 13f, false)
            host.uiText("Date : ${product?.dateFab.orEmpty()}  |  OF : ${product?.ordreFabrication.orEmpty()}", card, 13f, false)

            val specificFields = context.specificLogistiqueFieldsBySerial?.get(serial).orEmpty()
            if (specificFields.isNotEmpty()) {
                host.uiText("Champs logistique du produit", card, 13f, true)
            }
            val values = context.customValues?.get(serial).orEmpty()
            itemCustomEditorsBySerial[serial] = specificFields.map { field ->
                host.uiCustomFieldEditor(field, values[field.id.toString()].orEmpty(), card, "")
            }
        }

        host.uiSection("Champs logistique du lot", root)
        val systemFields = context.logistiqueSystemFields.orEmpty().ifEmpty {
            listOf(SystemFieldDto("client", "Client", clientOptions()))
        }
        val systemEditors = systemFields.map { field -> buildSystemEditor(field, serials, context) }
        val customEditors = context.logistiqueFields.orEmpty().map { field ->
            host.uiCustomFieldEditor(field, commonCustomValueFor(serials, field.id, context), root, "Lot - ")
        }
        val orderNumberInput = host.uiInput("Numero de commande", "", root)

        // v2.53.0 : selecteur de bundles expediables — le bon de livraison peut inclure des
        // produits libres (scannes) ET/OU des bundles entiers.
        val stockBundles = context.stockBundles.orEmpty()
        val bundleChecks = if (stockBundles.isNotEmpty()) {
            host.uiSection("Bundles a expedier (optionnel)", root)
            stockBundles.map { bundle ->
                val label = bundle.serial +
                    (if (bundle.label.isNotBlank()) " — ${bundle.label}" else "") +
                    " (${bundle.count} produit(s))"
                bundle.serial to host.uiCheckBox(label, false, root)
            }
        } else {
            emptyList()
        }

        // v2.53.0 : action unique « bon de livraison » (remplace bundle + expedier).
        host.uiButton("Creer un bon de livraison", root, true) {
            onShip(
                systemEditors,
                customEditors,
                orderNumberInput.text?.toString().orEmpty(),
                serials,
                itemCustomEditorsBySerial,
                bundleChecks.filter { it.second.isChecked }.map { it.first },
            )
        }
        host.uiButton("Retour scanner", root, false) { onBackToScanner() }
    }
}
