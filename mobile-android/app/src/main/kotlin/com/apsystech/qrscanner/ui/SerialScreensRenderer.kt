package com.apsystech.qrscanner.ui

import com.apsystech.qrscanner.MobileGenerateConfigResponse
import com.apsystech.qrscanner.MobileManageResponse
import com.apsystech.qrscanner.SerialActionRequest

/**
 * Construit les écrans d'administration des numéros de série : génération (prefixe/depart/
 * quantité + exports) et corbeille (mise en corbeille par numéro/préfixe/catégorie/plage,
 * restauration, vidage, liste de la corbeille).
 *
 * Rôle : sortir de `MainActivity` le rendu, purement UI, de ces deux écrans admin, à
 * comportement strictement identique.
 * Couche : présentation (front mobile).
 *
 * Dépendances : [host] (primitives UI + confirmation), [csrfToken] (jeton courant pour bâtir
 * les requêtes), et des callbacks vers l'`Activity` pour les actions réseau qui restent là :
 * [onGenerate], [onSerialAction] (= `postSerialAction`), [onExportSerials], [onExportLast].
 * Effets de bord : uniquement l'ajout de vues ; le réseau est dans les callbacks.
 */
class SerialScreensRenderer(
    private val host: NativeUiHost,
    private val csrfToken: () -> String,
    private val onGenerate: (prefix: String, start: String, quantity: Int) -> Unit,
    private val onSerialAction: (SerialActionRequest) -> Unit,
    private val onExportSerials: (trash: Boolean, unassigned: Boolean) -> Unit,
    private val onExportLast: () -> Unit,
) {
    private val root get() = host.uiContentRoot

    /** Écran de génération de numéros (le conteneur est supposé déjà vidé en amont). */
    fun renderGenerate(response: MobileGenerateConfigResponse) {
        host.uiText("Actifs: ${response.totalActifs}  |  Corbeille: ${response.totalCorbeille}", root, 14f, false)
        val lastSerial = response.nextSerialPreview?.takeIf { it.isNotBlank() } ?: "aucun"
        host.uiText("Dernier numero genere: $lastSerial", root, 15f, true)
        val prefixInput = host.uiInput("Prefixe", "", root)
        val startInput = host.uiInput("Numero de depart", "", root)
        val quantityInput = host.uiInput("Quantite", "", root)
        host.uiButton("Generer les numeros", root, true) {
            onGenerate(
                prefixInput.text?.toString().orEmpty(),
                startInput.text?.toString().orEmpty(),
                quantityInput.text?.toString()?.toIntOrNull() ?: 0,
            )
        }
        host.uiButton("Exporter les actifs XLS", root, false) { onExportSerials(false, false) }
        if (response.lastCount > 0) {
            host.uiButton("Exporter la derniere generation XLS (${response.lastCount})", root, false) { onExportLast() }
        }
    }

    /** Écran de gestion de la corbeille (le conteneur est supposé déjà vidé en amont). */
    fun renderManage(response: MobileManageResponse) {
        response.message?.takeIf { it.isNotBlank() }?.let { host.uiText(it, root, 15f, true) }
        host.uiText("Actifs: ${response.totalActifs}  |  Corbeille: ${response.totalCorbeille}", root, 14f, false)
        host.uiButton("Exporter corbeille XLS", root, false) { onExportSerials(true, false) }

        host.uiSection("Mettre en corbeille", root)
        val serialInput = host.uiInput("Numero precis", "", root)
        host.uiButton("Mettre ce numero en corbeille", root, false) {
            host.uiConfirm("Corbeille", "Deplacer ce numero dans la corbeille ?") {
                onSerialAction(SerialActionRequest(csrfToken(), "delete_serial", serial = serialInput.text?.toString().orEmpty()))
            }
        }
        val prefixInput = host.uiInput("Prefixe", "", root)
        host.uiButton("Mettre un prefixe en corbeille", root, false) {
            host.uiConfirm("Corbeille", "Deplacer tous les produits avec ce prefixe ?") {
                onSerialAction(SerialActionRequest(csrfToken(), "delete_prefixe", deletePrefixe = prefixInput.text?.toString().orEmpty()))
            }
        }
        val categorySpinner = host.uiSpinner("Categorie", response.categories.orEmpty(), "", root)
        host.uiButton("Mettre une categorie en corbeille", root, false) {
            host.uiConfirm("Corbeille", "Deplacer cette categorie dans la corbeille ?") {
                onSerialAction(SerialActionRequest(csrfToken(), "delete_categorie", deleteCategorie = host.uiSelected(categorySpinner)))
            }
        }
        val rangePrefix = host.uiInput("Prefixe plage", "", root)
        val rangeStart = host.uiInput("Debut plage", "", root)
        val rangeEnd = host.uiInput("Fin plage", "", root)
        host.uiButton("Mettre une plage en corbeille", root, false) {
            host.uiConfirm("Corbeille", "Deplacer cette plage dans la corbeille ?") {
                onSerialAction(
                    SerialActionRequest(
                        csrfToken(),
                        "delete_plage",
                        plagePrefixe = rangePrefix.text?.toString().orEmpty(),
                        plageDebut = rangeStart.text?.toString().orEmpty(),
                        plageFin = rangeEnd.text?.toString().orEmpty(),
                    ),
                )
            }
        }

        host.uiSection("Corbeille", root)
        host.uiButton("Restaurer toute la corbeille", root, true) {
            host.uiConfirm("Restaurer", "Restaurer toute la corbeille ?") {
                onSerialAction(SerialActionRequest(csrfToken(), "restore_all"))
            }
        }
        host.uiButton("Vider definitivement", root, true) {
            host.uiConfirm("Suppression definitive", "Supprimer definitivement toute la corbeille ?") {
                onSerialAction(SerialActionRequest(csrfToken(), "empty_trash"))
            }
        }
        response.trashRows.orEmpty().forEach { row ->
            val card = host.uiCard(root)
            host.uiText(row.serial.orEmpty(), card, 15f, true)
            host.uiText("${row.produit.orEmpty()} - ${row.statut.orEmpty()}", card, 14f, false)
            host.uiText("Supprime le: ${row.deletedAt.orEmpty()}", card, 12f, false)
            host.uiButton("Restaurer", card, false) {
                onSerialAction(SerialActionRequest(csrfToken(), "restore_serial", serial = row.serial.orEmpty()))
            }
        }
    }
}
