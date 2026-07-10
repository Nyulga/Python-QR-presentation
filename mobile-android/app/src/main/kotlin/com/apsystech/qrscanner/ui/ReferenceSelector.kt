package com.apsystech.qrscanner.ui

import android.view.View
import android.widget.AdapterView
import android.widget.LinearLayout
import android.widget.Spinner
import android.widget.TextView
import com.apsystech.qrscanner.MobileReferenceDto
import com.apsystech.qrscanner.ProductCategoryDto

/**
 * Sélecteur de référence réutilisable (alignement mobile ↔ web) : un spinner « Reference »
 * suivi de la désignation en lecture seule, alimenté par le `reference_tree` du serveur
 * selon le sous-ensemble sélectionné.
 *
 * Rôle : centraliser (SRP) la cascade « sous-ensemble → références » aujourd'hui dupliquée,
 * pour la partager (DRY) entre l'éditeur produit (`ProductEditorRenderer`) et l'écran
 * d'affectation de lot (`BatchAssignmentScreenRenderer`). L'opérateur **ne crée jamais** de
 * référence : la liste vient du serveur ; si le sous-ensemble n'en propose aucune, la liste
 * reste vide (flux 2 niveaux historique, `reference_id` null → le serveur conserve l'ancienne).
 * Couche : présentation (front mobile).
 *
 * L'appelant garde la maîtrise du câblage : il appelle [refresh] depuis son propre listener
 * de sous-ensemble (le composant ne s'approprie aucun listener externe — ISP).
 */
class ReferenceSelector(
    private val host: NativeUiHost,
    parent: LinearLayout,
    private val referenceTree: Map<String, List<MobileReferenceDto>>,
    private val categories: List<ProductCategoryDto>,
    private val currentSousEnsembleName: () -> String,
) {
    private var options: List<MobileReferenceDto> = emptyList()
    private val spinner: Spinner = host.uiSpinner("Reference", listOf(""), "", parent)
    private val designation: TextView = host.uiText("", parent, 13f, false)

    init {
        spinner.onItemSelectedListener = object : AdapterView.OnItemSelectedListener {
            override fun onItemSelected(parent: AdapterView<*>?, view: View?, position: Int, id: Long) =
                updateDesignation()

            override fun onNothingSelected(parent: AdapterView<*>?) = updateDesignation()
        }
    }

    /**
     * Recharge les références actives du sous-ensemble courant et présélectionne
     * [preselectCode] s'il est fourni. À appeler à l'initialisation puis à chaque changement
     * de sous-ensemble.
     */
    fun refresh(preselectCode: String = "") {
        val categoryId = categories.firstOrNull { it.nom == currentSousEnsembleName() }?.id?.takeIf { it > 0 }
        options = referenceTree[categoryId?.toString()].orEmpty().filter { it.isActive }
        host.uiSetSpinnerItems(spinner, listOf("") + options.map { it.code })
        if (preselectCode.isNotBlank()) host.uiSetSpinnerSelection(spinner, preselectCode)
        updateDesignation()
    }

    /** true si le sous-ensemble courant propose au moins une référence (⇒ choix obligatoire). */
    fun hasOptions(): Boolean = options.isNotEmpty()

    /** Identifiant de la référence choisie, ou null si aucune (le serveur reste juge). */
    fun selectedReferenceId(): Int? =
        options.firstOrNull { it.code == host.uiSelected(spinner) }?.id

    /** Code de la référence choisie (chaîne vide si aucune). */
    fun selectedReferenceCode(): String = host.uiSelected(spinner)

    /** Présélectionne une référence par son code (propagation « appliquer à tout le lot »). */
    fun selectByCode(code: String) {
        host.uiSetSpinnerSelection(spinner, code)
        updateDesignation()
    }

    private fun updateDesignation() {
        val code = host.uiSelected(spinner)
        designation.text = options.firstOrNull { it.code == code }?.designation.orEmpty()
    }
}
