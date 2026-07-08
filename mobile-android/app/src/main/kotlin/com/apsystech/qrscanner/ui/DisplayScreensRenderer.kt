package com.apsystech.qrscanner.ui

import com.apsystech.qrscanner.MobileHistoryResponse
import com.apsystech.qrscanner.MobileProductsResponse
import com.apsystech.qrscanner.MobileUsersResponse

/**
 * Construit les écrans d'affichage « simples » du menu : liste des produits, historique d'un
 * produit, gestion des utilisateurs et changement de mot de passe.
 *
 * Rôle : sortir de `MainActivity` le rendu, purement UI, de ces écrans à comportement
 * strictement identique. Aucune logique réseau ici : les actions (export, édition, corbeille,
 * enregistrement utilisateur, mise à jour du mot de passe) restent dans l'`Activity` et sont
 * injectées en callbacks.
 * Couche : présentation (front mobile).
 *
 * Dépendances : [host] (primitives UI + confirmation) et les callbacks d'action.
 * Effets de bord : uniquement l'ajout de vues ; le réseau est dans les callbacks.
 */
class DisplayScreensRenderer(
    private val host: NativeUiHost,
    private val onExportSerials: (trash: Boolean, unassigned: Boolean) -> Unit,
    private val onEditProduct: (serial: String) -> Unit,
    private val onHistory: (serial: String) -> Unit,
    private val onTrashProduct: (serial: String) -> Unit,
    private val onSaveUser: (username: String, password: String, role: String) -> Unit,
    private val onUpdatePassword: (current: String, next: String, confirm: String) -> Unit,
) {
    private val root get() = host.uiContentRoot

    /** Écran « Produits » : exports admin + liste (modifier / historique / corbeille). */
    fun renderProducts(response: MobileProductsResponse) {
        response.message?.takeIf { it.isNotBlank() }?.let { host.uiText(it, root, 15f, true) }
        if (response.isAdmin) {
            host.uiButton("Exporter les actifs XLS", root, false) { onExportSerials(false, false) }
            host.uiButton("Exporter les non affectes XLS", root, false) { onExportSerials(false, true) }
        }
        host.uiSection("Liste des produits", root)
        response.products.orEmpty().forEach { product ->
            val card = host.uiCard(root)
            host.uiText(product.serial.orEmpty(), card, 15f, true)
            val productLabel = listOf(product.productFamily.orEmpty(), product.produit.orEmpty())
                .filter { it.isNotBlank() }
                .joinToString(" / ")
            host.uiText("$productLabel - ${product.statut.orEmpty()}", card, 14f, false)
            host.uiText(
                "Client: ${product.client.orEmpty()}  |  Date: ${product.dateFab.orEmpty()}  |  OF: ${product.ordreFabrication.orEmpty()}",
                card,
                13f,
                false,
            )
            host.uiText("Derniere modif: ${product.updatedBy.orEmpty()} ${product.updatedAt.orEmpty()}", card, 12f, false)
            host.uiButton("Modifier", card, true) { onEditProduct(product.serial.orEmpty()) }
            host.uiButton("Historique", card, false) { onHistory(product.serial.orEmpty()) }
            if (response.isAdmin) {
                host.uiButton("Mettre en corbeille", card, false) {
                    host.uiConfirm("Corbeille", "Mettre ${product.serial} dans la corbeille ?") {
                        onTrashProduct(product.serial.orEmpty())
                    }
                }
            }
        }
    }

    /** Écran « Historique » : entête produit + journal des actions. */
    fun renderHistory(response: MobileHistoryResponse) {
        val product = response.product
        if (product != null) {
            host.uiSection(product.serial.orEmpty(), root)
            val productLabel = listOf(product.productFamily.orEmpty(), product.produit.orEmpty())
                .filter { it.isNotBlank() }
                .joinToString(" / ")
            host.uiText("$productLabel - ${product.statut.orEmpty()}", root, 14f, false)
            host.uiText("Cree par: ${product.createdByUsername ?: "system"} le ${product.createdAt.orEmpty()}", root, 14f, false)
            host.uiText(
                "Modifie par: ${product.updatedByUsername ?: product.updatedBy ?: "system"} le ${product.updatedAt.orEmpty()}",
                root,
                14f,
                false,
            )
        }
        host.uiSection("Logs", root)
        response.logs.orEmpty().forEach { log ->
            val card = host.uiCard(root)
            host.uiText("${log.createdAt.orEmpty()} - ${log.action.orEmpty()}", card, 14f, true)
            host.uiText("${log.username ?: "system"} - ${log.role.orEmpty()}", card, 13f, false)
            if (!log.ancienneValeur.isNullOrBlank()) host.uiText("Avant: ${log.ancienneValeur}", card, 12f, false)
            if (!log.nouvelleValeur.isNullOrBlank()) host.uiText("Apres: ${log.nouvelleValeur}", card, 12f, false)
        }
    }

    /** Écran « Utilisateurs » : formulaire création/mise à jour + liste. */
    fun renderUsers(response: MobileUsersResponse) {
        response.message?.takeIf { it.isNotBlank() }?.let { host.uiText(it, root, 15f, true) }
        val usernameInput = host.uiInput("Nom utilisateur", "", root)
        val passwordInput = host.uiInput("Mot de passe", "", root, password = true)
        val roleSpinner = host.uiSpinner("Role", listOf("admin", "operateur", "superadmin"), "operateur", root)
        host.uiButton("Creer / mettre a jour", root, true) {
            onSaveUser(
                usernameInput.text?.toString().orEmpty(),
                passwordInput.text?.toString().orEmpty(),
                host.uiSelected(roleSpinner),
            )
        }
        host.uiSection("Utilisateurs", root)
        response.users.orEmpty().forEach { user ->
            host.uiText("${user.username} - ${user.role}", root, 14f, false)
        }
    }

    /** Formulaire « Mot de passe » (le conteneur est supposé déjà vidé en amont). */
    fun renderPasswordForm() {
        val currentInput = host.uiInput("Mot de passe actuel", "", root, password = true)
        val newInput = host.uiInput("Nouveau mot de passe", "", root, password = true)
        val confirmInput = host.uiInput("Confirmer le nouveau mot de passe", "", root, password = true)
        host.uiButton("Mettre a jour", root, true) {
            onUpdatePassword(
                currentInput.text?.toString().orEmpty(),
                newInput.text?.toString().orEmpty(),
                confirmInput.text?.toString().orEmpty(),
            )
        }
    }
}
