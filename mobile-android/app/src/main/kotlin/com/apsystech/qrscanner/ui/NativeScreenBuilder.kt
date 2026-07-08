package com.apsystech.qrscanner.ui

import android.content.Context
import android.content.res.ColorStateList
import android.graphics.Typeface
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.ArrayAdapter
import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.Spinner
import android.widget.TextView
import androidx.core.content.ContextCompat
import com.apsystech.qrscanner.R
import com.google.android.material.button.MaterialButton

/**
 * Fabrique des primitives d'UI programmatique (cartes, textes, sections, champs, listes
 * déroulantes, cases à cocher, boutons, bandeau de statistiques) empilées dans un conteneur
 * vertical.
 *
 * Rôle : regrouper hors de `MainActivity` la construction, purement graphique et sans état, des
 * briques de base des écrans natifs. `MainActivity` conserve des méthodes privées homonymes qui
 * délèguent ici (leurs ~100 appelants internes et les renderers ne sont pas touchés).
 * Couche : présentation (front mobile).
 *
 * Dépendances : [context] (thème/couleurs/densité) et [rootProvider] (conteneur racine courant,
 * = `nativeContent`, lu paresseusement car il est initialisé après `onCreate`). Comportement
 * strictement identique aux primitives d'origine (mêmes marges, tailles, couleurs, styles).
 */
class NativeScreenBuilder(
    private val context: Context,
    private val rootProvider: () -> LinearLayout,
) {
    private val root: LinearLayout get() = rootProvider()

    /** Conversion dp → pixels. */
    fun dp(value: Int): Int {
        return (value * context.resources.displayMetrics.density).toInt()
    }

    /** Carte vide ajoutée à [parent], retournée pour y empiler du contenu. */
    fun addCard(parent: LinearLayout = root): LinearLayout {
        val card = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(16), dp(14), dp(16), dp(14))
            setBackgroundResource(R.drawable.atelier_card_background)
        }
        parent.addView(
            card,
            LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            ).apply {
                topMargin = dp(8)
                bottomMargin = dp(4)
            }
        )
        return card
    }

    /** Libellé texte ajouté à [parent]. */
    fun addText(
        text: String,
        parent: LinearLayout = root,
        textSize: Float = 14f,
        bold: Boolean = false
    ): TextView {
        val view = TextView(context).apply {
            this.text = text
            this.textSize = textSize
            setTextColor(ContextCompat.getColor(context, R.color.apsys_text))
            if (bold) {
                setTypeface(typeface, Typeface.BOLD)
            }
            setLineSpacing(0f, 1.08f)
            setPadding(0, dp(3), 0, dp(3))
        }
        parent.addView(
            view,
            LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            )
        )
        return view
    }

    /** Intitulé de section ajouté à [parent]. */
    fun addSection(title: String, parent: LinearLayout = root) {
        addText(title, parent, 21f, true).apply {
            setPadding(0, dp(20), 0, dp(8))
            setTextColor(ContextCompat.getColor(context, R.color.apsys_blue))
        }
    }

    /** Champ de saisie (prérempli avec [value], [lines] lignes, [password] masqué) ajouté à [parent]. */
    fun addInput(
        label: String,
        value: String = "",
        parent: LinearLayout = root,
        lines: Int = 1,
        password: Boolean = false
    ): EditText {
        addText(label, parent, 13f, true)
        val input = EditText(context).apply {
            setText(value)
            setTextColor(ContextCompat.getColor(context, R.color.apsys_text))
            setHintTextColor(ContextCompat.getColor(context, R.color.apsys_muted))
            setBackgroundResource(R.drawable.control_background)
            setPadding(dp(12), 0, dp(12), 0)
            minHeight = dp(if (lines > 1) 86 else 48)
            if (password) {
                inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
            } else {
                inputType = InputType.TYPE_CLASS_TEXT
            }
            if (lines > 1) {
                minLines = lines
                gravity = Gravity.TOP or Gravity.START
                setSingleLine(false)
            } else {
                setSingleLine(true)
            }
        }
        parent.addView(
            input,
            LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            ).apply {
                topMargin = dp(4)
                bottomMargin = dp(8)
            }
        )
        return input
    }

    /** Liste déroulante ([values], présélection [selectedValue]) ajoutée à [parent]. */
    fun addSpinner(
        label: String,
        values: List<String>,
        selectedValue: String = "",
        parent: LinearLayout = root
    ): Spinner {
        addText(label, parent, 13f, true)
        val spinner = Spinner(context).apply {
            adapter = createSpinnerAdapter(values.ifEmpty { listOf("") })
            setBackgroundResource(R.drawable.control_background)
            setPadding(dp(10), 0, dp(10), 0)
        }
        val index = values.indexOf(selectedValue)
        if (index >= 0) {
            spinner.setSelection(index)
        }
        parent.addView(
            spinner,
            LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                dp(48)
            ).apply {
                topMargin = dp(4)
                bottomMargin = dp(8)
            }
        )
        return spinner
    }

    /** Case à cocher ajoutée à [parent]. */
    fun addCheckBox(
        label: String,
        checked: Boolean = false,
        parent: LinearLayout = root
    ): CheckBox {
        val checkBox = CheckBox(context).apply {
            text = label
            isChecked = checked
            setTextColor(ContextCompat.getColor(context, R.color.apsys_text))
            buttonTintList = ColorStateList.valueOf(ContextCompat.getColor(context, R.color.apsys_taupe))
            setPadding(0, dp(6), 0, dp(6))
        }
        parent.addView(
            checkBox,
            LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            ).apply {
                topMargin = dp(6)
                bottomMargin = dp(6)
            }
        )
        return checkBox
    }

    /** Bouton ajouté à [parent]. */
    fun addButton(
        label: String,
        parent: LinearLayout = root,
        primary: Boolean = false,
        onClick: () -> Unit
    ): MaterialButton {
        val button = MaterialButton(context).apply {
            text = label
            isAllCaps = false
            textSize = 14f
            letterSpacing = 0f
            minHeight = dp(52)
            minimumHeight = dp(52)
            cornerRadius = dp(7)
            setPadding(dp(12), dp(7), dp(12), dp(7))
            maxLines = 2
            setTextColor(ContextCompat.getColor(context, if (primary) android.R.color.white else R.color.apsys_blue))
            backgroundTintList = ColorStateList.valueOf(ContextCompat.getColor(context, if (primary) R.color.apsys_blue else android.R.color.white))
            strokeWidth = if (primary) 0 else dp(1)
            strokeColor = ColorStateList.valueOf(ContextCompat.getColor(context, R.color.apsys_taupe))
            setOnClickListener { onClick() }
        }
        parent.addView(
            button,
            LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            ).apply {
                topMargin = dp(8)
                bottomMargin = dp(4)
            }
        )
        return button
    }

    /** Bande de statistiques (paires libellé/valeur) ajoutée au conteneur racine. */
    fun addStatStrip(items: List<Pair<String, Int>>) {
        val container = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(12), dp(12), dp(12), dp(12))
            setBackgroundResource(R.drawable.atelier_soft_panel)
        }
        root.addView(
            container,
            LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT
            ).apply {
                topMargin = dp(8)
                bottomMargin = dp(8)
            }
        )

        items.chunked(2).forEachIndexed { rowIndex, rowItems ->
            val row = LinearLayout(context).apply {
                orientation = LinearLayout.HORIZONTAL
            }
            container.addView(
                row,
                LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT
                ).apply {
                    if (rowIndex > 0) topMargin = dp(10)
                }
            )
            rowItems.forEachIndexed { index, item ->
                row.addView(
                    statCell(item.first, item.second),
                    LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f).apply {
                        if (index > 0) leftMargin = dp(10)
                    }
                )
            }
            if (rowItems.size == 1) {
                row.addView(View(context), LinearLayout.LayoutParams(0, 1, 1f).apply { leftMargin = dp(10) })
            }
        }
    }

    private fun statCell(label: String, value: Int): LinearLayout {
        return LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            minimumHeight = dp(82)
            setPadding(dp(12), dp(10), dp(12), dp(10))
            setBackgroundResource(R.drawable.atelier_card_background)
            addView(TextView(context).apply {
                text = value.toString()
                textSize = 31f
                setTypeface(typeface, Typeface.BOLD)
                setTextColor(ContextCompat.getColor(context, R.color.apsys_blue))
            })
            addView(TextView(context).apply {
                text = label
                textSize = 14f
                setTextColor(ContextCompat.getColor(context, R.color.apsys_muted))
            })
        }
    }

    /** Remplace les items d'un spinner par [values]. */
    fun setSpinnerItems(spinner: Spinner, values: List<String>) {
        spinner.adapter = createSpinnerAdapter(values)
    }

    private fun createSpinnerAdapter(values: List<String>): ArrayAdapter<String> {
        return ArrayAdapter(context, R.layout.spinner_item, values).also {
            it.setDropDownViewResource(R.layout.spinner_dropdown_item)
        }
    }

    /** Valeur actuellement sélectionnée d'un spinner (chaîne vide si aucune). */
    fun selected(spinner: Spinner): String {
        return spinner.selectedItem?.toString().orEmpty()
    }

    /** Sélectionne [value] dans un spinner si cette valeur y est présente. */
    fun setSpinnerSelection(spinner: Spinner, value: String) {
        val index = (0 until spinner.count).firstOrNull {
            spinner.getItemAtPosition(it).toString() == value
        }
        if (index != null) spinner.setSelection(index)
    }
}
