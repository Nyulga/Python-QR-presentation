package com.apsystech.qrscanner.demo

import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import com.apsystech.qrscanner.ProductDto
import com.apsystech.qrscanner.format.MobileDateFormatter
import com.google.android.material.button.MaterialButton

/**
 * Contrat d'hôte pour les écrans du mode démo (ultra debug).
 *
 * Rôle : exposer au [DemoScreenPresenter] le strict minimum dont il a besoin pour
 * construire ses écrans, sans lui donner accès à toute l'`Activity`.
 * Couche : présentation (front mobile).
 *
 * L'implémentation concrète (MainActivity) se contente de déléguer chaque méthode à ses
 * primitives UI internes (`addCard`, `addText`…) et à la commutation de panneaux
 * (`showDemoNativeScreen`). Aucune règle métier ici : le mode démo n'appelle jamais le NAS
 * ni l'API distante.
 */
interface DemoScreenHost {
    /** Conteneur racine où les écrans démo empilent leurs vues (= `nativeContent`). */
    val demoContentRoot: LinearLayout

    /** Prépare l'écran natif démo (panneaux, titre, reset du contenu) puis exécute [render]. */
    fun demoScreen(title: String, reload: () -> Unit, render: () -> Unit)

    /** Ajoute un intitulé de section dans [parent]. */
    fun demoSection(title: String, parent: LinearLayout)

    /** Ajoute une carte vide dans [parent] et la retourne pour y empiler du contenu. */
    fun demoCard(parent: LinearLayout): LinearLayout

    /** Ajoute un libellé texte dans [parent] et le retourne. */
    fun demoText(text: String, parent: LinearLayout, textSize: Float, bold: Boolean): TextView

    /** Ajoute un bouton dans [parent] et le retourne. */
    fun demoButton(
        label: String,
        parent: LinearLayout,
        primary: Boolean,
        onClick: () -> Unit,
    ): MaterialButton

    /** Ajoute un champ de saisie (prérempli avec [value]) dans [parent] et le retourne. */
    fun demoInput(label: String, value: String, parent: LinearLayout): EditText

    /** Ajoute la bande de statistiques (paires libellé/valeur) dans le conteneur racine. */
    fun demoStatStrip(items: List<Pair<String, Int>>)

    /** Retourne à l'écran d'accueil atelier. */
    fun openAtelierHome()
}

/**
 * Construit les écrans du MODE DÉMO (ultra debug) : produits, fiche produit, fin de
 * fabrication, contrôle qualité, logistique et « Plus ».
 *
 * Rôle : sortir de `MainActivity` le rendu des écrans purement locaux (aucun réseau) du
 * build `OFFLINE_DEMO`, à comportement strictement identique.
 * Couche : présentation (front mobile).
 * Dépendances : [DemoScreenHost] (primitives UI + navigation), [OfflineDemoData] (données
 * simulées, déjà pures), et les libellés de statut/emplacement partagés avec l'`Activity`.
 * Effets de bord : uniquement l'ajout de vues à l'écran ; aucune écriture serveur ni fichier.
 */
class DemoScreenPresenter(
    private val host: DemoScreenHost,
    private val demoData: OfflineDemoData,
    private val finishedManufacturingStatus: String,
    private val qualityInProgressStatus: String,
    private val stockLocation: String,
) {
    private val root: LinearLayout get() = host.demoContentRoot

    /** Liste des produits démo, chacun ouvrant sa fiche. */
    fun showProducts() {
        host.demoScreen("Produits", { showProducts() }) {
            host.demoSection("Liste produits demo", root)
            demoData.products().forEach { product ->
                val card = host.demoCard(root)
                host.demoText(product.serial.orEmpty(), card, 16f, true)
                host.demoText("${product.produit.orEmpty()} - ${product.statut.orEmpty()}", card, 13f, false)
                host.demoText(
                    "Emplacement : ${product.emplacement.orEmpty().ifBlank { "non renseigne" }}",
                    card,
                    12f,
                    false,
                )
                host.demoButton("Ouvrir la fiche", card, true) { showProductDetail(product.serial.orEmpty()) }
            }
        }
    }

    /** Fiche d'un produit démo (statut/emplacement + actions QC et logistique simulées). */
    fun showProductDetail(serial: String) {
        val product = demoData.product(serial)
            ?: ProductDto(
                serial = serial,
                produit = "Produit demo",
                statut = finishedManufacturingStatus,
                emplacement = stockLocation,
            )
        host.demoScreen("Fiche produit", { showProductDetail(serial) }) {
            val card = host.demoCard(root)
            host.demoText(product.serial.orEmpty(), card, 22f, true)
            host.demoText(product.produit.orEmpty().ifBlank { "Produit non renseigne" }, card, 15f, true)
            host.demoText(
                "Statut : ${product.statut.orEmpty()} | Emplacement : ${product.emplacement.orEmpty()}",
                card,
                13f,
                false,
            )
            host.demoText("Client : ${product.client.orEmpty().ifBlank { "non renseigne" }}", card, 13f, false)
            host.demoButton("Mouvement de stock", root, true) {
                host.demoText("Mouvement simule en ultra debug.", root, 14f, true)
            }
            host.demoButton("Controle qualite", root, false) { showQuality(serial) }
            host.demoButton("Actions logistique", root, false) { showLogistics(listOf(product.serial.orEmpty())) }
        }
    }

    /** Écran de fin de fabrication démo (lot atelier simulé + mise en stock simulée). */
    fun showManufacturing() {
        host.demoScreen("Fin fabrication", { showManufacturing() }) {
            host.demoStatStrip(listOf("Fiches a remplir" to 2, "Prets stock" to 2))
            host.demoSection("Lot atelier demo", root)
            listOf("T4-0004821", "T4-0004822").forEach { serial ->
                val card = host.demoCard(root)
                host.demoText(serial, card, 16f, true)
                host.demoText(
                    "Date fabrication : ${MobileDateFormatter.todayForProduct()} | OF : OF-2406",
                    card,
                    13f,
                    false,
                )
                host.demoButton("Mettre en stock", card, true) {
                    host.demoText("$serial passe en stock dans la simulation.", root, 14f, true)
                }
            }
        }
    }

    /** Écran de contrôle qualité démo (produits en QC ou un numéro précis). */
    fun showQuality(serial: String = "") {
        host.demoScreen("Controle qualite", { showQuality(serial) }) {
            val products = if (serial.isBlank()) {
                demoData.products().filter { it.statut == qualityInProgressStatus }
            } else {
                listOfNotNull(demoData.product(serial))
            }
            if (products.isEmpty()) {
                host.demoText("Aucun controle qualite demo en attente.", root, 15f, true)
            }
            products.forEach { product ->
                val card = host.demoCard(root)
                host.demoText(product.serial.orEmpty(), card, 18f, true)
                host.demoText("${product.produit.orEmpty()} - etape 2 / 5", card, 13f, false)
                host.demoText("Aspect visuel : OK", card, 13f, false)
                host.demoText("Intensite LED : 4980", card, 13f, false)
                host.demoText("Test tactile : a controler", card, 13f, true)
                host.demoButton("Valider etape demo", card, true) {
                    host.demoText("Etape QC simulee : serveur non appele.", root, 14f, true)
                }
            }
        }
    }

    /** Écran logistique démo (produits stock acceptés + création de bundle/expédition simulée). */
    fun showLogistics(serials: List<String> = listOf("T4-0004821", "T4-0004822")) {
        host.demoScreen("Logistique", { showLogistics(serials) }) {
            val accepted = serials.mapNotNull { demoData.product(it) }
                .filter { it.statut == finishedManufacturingStatus && it.emplacement == stockLocation }
            host.demoText("${accepted.size} produit(s) stock acceptes pour expedition.", root, 16f, true)
            accepted.forEach { product ->
                val card = host.demoCard(root)
                host.demoText(product.serial.orEmpty(), card, 15f, true)
                host.demoText(product.produit.orEmpty(), card, 13f, false)
            }
            val clientInput = host.demoInput("Client", "Hotel Neptune", root)
            val orderInput = host.demoInput("Commande", "CMD-8742", root)
            host.demoInput("Bon de livraison", "BL-2026-0627", root)
            host.demoInput("Transporteur", "Colissimo", root)
            host.demoButton("Creer bundle + expedier", root, true) {
                host.demoText(
                    "Bundle demo cree pour ${clientInput.text} / ${orderInput.text}. Aucun serveur appele.",
                    root,
                    14f,
                    true,
                )
            }
            host.demoButton("Expedier sans bundle", root, false) {
                host.demoText("Expedition demo simulee sans bundle.", root, 14f, true)
            }
        }
    }

    /** Écran « Plus » démo (fonctions annexes simulées + retour accueil). */
    fun showPlus() {
        host.demoScreen("Plus", { showPlus() }) {
            host.demoSection("Fonctions conservees", root)
            host.demoButton("Generer numeros demo", root, true) {
                host.demoText("25 numeros demo generes localement.", root, 14f, true)
            }
            host.demoButton("Exports demo", root, false) {
                host.demoText("Export demo pret, sans ecriture serveur.", root, 14f, true)
            }
            host.demoButton("Utilisateurs demo", root, false) {
                host.demoText("operateur / admin / superadmin visibles en simulation.", root, 14f, true)
            }
            host.demoButton("Mot de passe demo", root, false) {
                host.demoText("Changement de mot de passe non envoye en ultra debug.", root, 14f, true)
            }
            host.demoButton("Retour accueil", root, false) { host.openAtelierHome() }
        }
    }
}
