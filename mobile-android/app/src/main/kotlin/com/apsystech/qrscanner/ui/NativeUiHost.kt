package com.apsystech.qrscanner.ui

import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.Spinner
import android.widget.TextView
import com.apsystech.qrscanner.CustomFieldDto
import com.google.android.material.button.MaterialButton

/**
 * Contrat des primitives de construction d'UI programmatique, partagé par les renderers
 * d'écrans métier (fin de fabrication, qualité, logistique, fiche produit…).
 *
 * Rôle : exposer aux renderers le strict nécessaire pour empiler des vues, sans leur donner
 * accès à toute l'`Activity`. L'implémentation concrète (MainActivity) délègue chaque méthode
 * à ses primitives internes, inchangées (leurs ~100 appelants internes ne sont pas touchés).
 * Couche : présentation (front mobile).
 *
 * Les méthodes sont préfixées `ui…` pour éviter toute collision avec les primitives privées
 * homonymes de l'`Activity` (qui gardent leurs valeurs par défaut de paramètres).
 */
interface NativeUiHost {
    /** Conteneur racine où empiler les vues de niveau écran (= `nativeContent`). */
    val uiContentRoot: LinearLayout

    /** Conversion dp → pixels. */
    fun uiDp(value: Int): Int

    /** Libellé texte ajouté à [parent]. */
    fun uiText(text: String, parent: LinearLayout, textSize: Float, bold: Boolean): TextView

    /** Carte vide ajoutée à [parent], retournée pour y empiler du contenu. */
    fun uiCard(parent: LinearLayout): LinearLayout

    /** Bouton ajouté à [parent]. */
    fun uiButton(label: String, parent: LinearLayout, primary: Boolean, onClick: () -> Unit): MaterialButton

    /** Champ de saisie (prérempli avec [value], [lines] lignes, [password] masqué) ajouté à [parent]. */
    fun uiInput(
        label: String,
        value: String,
        parent: LinearLayout,
        lines: Int = 1,
        password: Boolean = false,
    ): EditText

    /** Liste déroulante ([values], présélection [selectedValue]) ajoutée à [parent]. */
    fun uiSpinner(
        label: String,
        values: List<String>,
        selectedValue: String,
        parent: LinearLayout,
    ): Spinner

    /** Valeur actuellement sélectionnée d'un spinner (chaîne vide si aucune). */
    fun uiSelected(spinner: Spinner): String

    /** Remplace les items d'un spinner par [values]. */
    fun uiSetSpinnerItems(spinner: Spinner, values: List<String>)

    /** Sélectionne [value] dans un spinner si cette valeur y est présente. */
    fun uiSetSpinnerSelection(spinner: Spinner, value: String)

    /** Case à cocher ajoutée à [parent]. */
    fun uiCheckBox(label: String, checked: Boolean, parent: LinearLayout): CheckBox

    /** Intitulé de section ajouté à [parent]. */
    fun uiSection(title: String, parent: LinearLayout)

    /** Bande de statistiques (paires libellé/valeur) ajoutée au conteneur racine. */
    fun uiStatStrip(items: List<Pair<String, Int>>)

    /** Boîte de confirmation ([onConfirm] exécuté si l'utilisateur valide). */
    fun uiConfirm(title: String, message: String, onConfirm: () -> Unit)

    /** Éditeur de champ personnalisé (select → spinner, sinon input) ajouté à [parent]. */
    fun uiCustomFieldEditor(
        field: CustomFieldDto,
        currentValue: String,
        parent: LinearLayout,
        labelPrefix: String,
    ): CustomFieldEditor

    /** Fusion (sans doublon d'id) des champs communs + spécifiques applicables à un article. */
    fun uiCustomFieldsForItem(
        commonFields: List<CustomFieldDto>?,
        specificFields: List<CustomFieldDto>?,
    ): List<CustomFieldDto>
}
