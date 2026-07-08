package com.apsystech.qrscanner.ui

import android.widget.EditText
import com.apsystech.qrscanner.MobileManufacturingResponse
import com.apsystech.qrscanner.format.MobileDateFormatter

/**
 * Construit l'écran de fin de fabrication : fiches à valider (fin de fab) et produits à
 * entrer en stock (+ création de bundle), à partir d'un [MobileManufacturingResponse].
 *
 * Rôle : sortir de `MainActivity` le rendu, riche mais purement UI, de l'écran manufacturing,
 * à comportement strictement identique.
 * Couche : présentation (front mobile).
 *
 * Dépendances :
 * - [host] : primitives UI partagées (voir [NativeUiHost]) ;
 * - [onSaveFinish] / [onSaveStock] / [onSaveBundle] : actions métier déclenchées par les
 *   boutons (elles restent dans l'`Activity` : réseau + état de session + re-rendu).
 *
 * Effets de bord : uniquement l'ajout de vues ; les appels réseau sont dans les callbacks.
 */
class ManufacturingScreenRenderer(
    private val host: NativeUiHost,
    private val onSaveFinish: (
        editors: List<ManufacturingFinishEditor>,
        batchDateInput: EditText,
        batchOrderInput: EditText,
        batchCustomEditors: List<CustomFieldEditor>,
        batchSerials: List<String>,
    ) -> Unit,
    private val onSaveStock: (
        editors: List<ManufacturingStockEditor>,
        batchCustomEditors: List<CustomFieldEditor>,
        batchSerials: List<String>,
    ) -> Unit,
    private val onSaveBundle: (
        editors: List<ManufacturingStockEditor>,
        batchCustomEditors: List<CustomFieldEditor>,
        batchSerials: List<String>,
        label: String,
    ) -> Unit,
) {
    private val root get() = host.uiContentRoot

    /** Rendu complet de l'écran manufacturing (le conteneur est supposé déjà vidé en amont). */
    fun render(response: MobileManufacturingResponse, batchSerials: List<String>) {
        response.message?.takeIf { it.isNotBlank() }?.let { host.uiText(it, root, 15f, true) }
        response.errors.orEmpty().forEach { host.uiText(it, root, 13f, true) }

        val pendingProducts = response.pendingProducts.orEmpty()
        val readyStockProducts = response.readyStockProducts.orEmpty()
        host.uiStatStrip(
            listOf(
                "Fiches a remplir" to pendingProducts.size,
                "Prets stock" to readyStockProducts.size,
            ),
        )

        if (pendingProducts.isNotEmpty()) {
            host.uiSection("Fiches fin fabrication", root)
            val batchDateInput = host.uiInput("Date fabrication pour le lot", MobileDateFormatter.todayForProduct(), root)
            val batchOrderInput = host.uiInput("Ordre fabrication pour le lot", "", root)
            val batchCustomEditors = response.productionFields.orEmpty().map { field ->
                host.uiCustomFieldEditor(field, "", root, "Lot - ")
            }
            val editors = mutableListOf<ManufacturingFinishEditor>()
            val defaultChecked = batchSerials.isNotEmpty() || pendingProducts.size == 1
            pendingProducts.forEach { product ->
                val card = host.uiCard(root)
                val serial = product.serial.orEmpty()
                val productLabel = listOf(product.productFamily.orEmpty(), product.produit.orEmpty())
                    .filter { it.isNotBlank() }
                    .joinToString(" / ")
                host.uiText(serial, card, 15f, true)
                host.uiText(productLabel.ifBlank { "Produit non renseigne" }, card, 13f, false)
                host.uiText("Statut : ${product.statut.orEmpty()}", card, 13f, false)
                val selectedInput = host.uiCheckBox("Selectionner pour validation", defaultChecked, card)
                val dateInput = host.uiInput("Date fabrication", product.dateFab.orEmpty().ifBlank { MobileDateFormatter.todayForProduct() }, card)
                val orderInput = host.uiInput("Ordre fabrication", product.ordreFabrication.orEmpty(), card)
                val values = response.customValues?.get(serial).orEmpty()
                val customEditors = host.uiCustomFieldsForItem(
                    response.productionFields,
                    response.specificProductionFieldsBySerial?.get(serial),
                ).map { field ->
                    host.uiCustomFieldEditor(field, values[field.id.toString()].orEmpty(), card, "")
                }
                editors.add(
                    ManufacturingFinishEditor(
                        serial = serial,
                        selectedInput = selectedInput,
                        dateInput = dateInput,
                        orderInput = orderInput,
                        customEditors = customEditors,
                    ),
                )
            }
            host.uiButton("Valider les fiches selectionnees", root, true) {
                onSaveFinish(editors, batchDateInput, batchOrderInput, batchCustomEditors, batchSerials)
            }
        } else {
            host.uiText("Aucune fiche fin fabrication a remplir.", root, 14f, true)
        }

        if (readyStockProducts.isNotEmpty()) {
            host.uiSection("Entree en stock", root)
            val batchLogistiqueEditors = response.logistiqueFields.orEmpty().map { field ->
                host.uiCustomFieldEditor(field, "", root, "Lot - ")
            }
            val stockEditors = mutableListOf<ManufacturingStockEditor>()
            val defaultChecked = batchSerials.isNotEmpty() || readyStockProducts.size == 1
            readyStockProducts.forEach { product ->
                val card = host.uiCard(root)
                val serial = product.serial.orEmpty()
                val productLabel = listOf(product.productFamily.orEmpty(), product.produit.orEmpty())
                    .filter { it.isNotBlank() }
                    .joinToString(" / ")
                host.uiText(serial, card, 15f, true)
                host.uiText(productLabel.ifBlank { "Produit non renseigne" }, card, 13f, false)
                host.uiText("Date : ${product.dateFab.orEmpty()}  |  OF : ${product.ordreFabrication.orEmpty()}", card, 13f, false)
                val selectedInput = host.uiCheckBox("Selectionner pour entree stock", defaultChecked, card)
                val values = response.customValues?.get(serial).orEmpty()
                val customEditors = host.uiCustomFieldsForItem(
                    response.logistiqueFields,
                    response.specificLogistiqueFieldsBySerial?.get(serial),
                ).map { field ->
                    host.uiCustomFieldEditor(field, values[field.id.toString()].orEmpty(), card, "")
                }
                stockEditors.add(
                    ManufacturingStockEditor(
                        serial = serial,
                        selectedInput = selectedInput,
                        customEditors = customEditors,
                    ),
                )
            }
            host.uiButton("Mettre en stock les selectionnes", root, true) {
                onSaveStock(stockEditors, batchLogistiqueEditors, batchSerials)
            }
            // v2.53.0 : creer un bundle en fin de fab (regroupe + met en stock, n'expedie pas).
            val bundleLabelInput = host.uiInput("Libelle du bundle (optionnel)", "", root)
            host.uiButton("Creer un bundle", root, false) {
                onSaveBundle(
                    stockEditors,
                    batchLogistiqueEditors,
                    batchSerials,
                    bundleLabelInput.text?.toString().orEmpty().trim(),
                )
            }
        } else {
            host.uiText("Aucun produit pret a entrer en stock.", root, 14f, true)
        }
    }
}
