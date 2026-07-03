package com.apsystech.qrscanner.ui

import android.view.Gravity
import android.view.ViewGroup
import android.widget.LinearLayout
import android.widget.TextView
import com.apsystech.qrscanner.R

/**
 * Rendu du tableau des numeros scannes (grille a 2 colonnes).
 *
 * Responsabilite unique : disposer une liste de cellules **deja calculees** dans une
 * grille a 2 colonnes. Toute la logique metier (quel texte, quelle couleur selon le
 * statut / le mode de scan) reste dans MainActivity, qui fournit des cellules pretes a
 * afficher. Ce renderer ne connait ni les scans, ni le mode, ni les produits : il ne
 * fait que du placement de vues. Extrait de MainActivity.renderSerialTable (lot M16).
 */
class SerialTableRenderer(private val container: LinearLayout) {

  /** Une cellule prete a afficher : texte + couleur de texte + taille de police (sp). */
  data class Cell(val text: String, val textColor: Int, val textSizeSp: Float)

  private fun dp(value: Int): Int =
    (value * container.context.resources.displayMetrics.density).toInt()

  /**
   * Dispose [cells] en grille de 2 colonnes. Les emplacements manquants de la derniere
   * ligne sont combles par [placeholder] (comportement identique a l'ancien rendu, ou
   * une cellule sans scan affichait « - »). Rend toujours au moins une ligne.
   */
  fun render(cells: List<Cell>, placeholder: Cell) {
    container.removeAllViews()
    val columns = 2
    val rowCount = maxOf(1, (cells.size + columns - 1) / columns)

    for (rowIndex in 0 until rowCount) {
      val row = LinearLayout(container.context).apply {
        orientation = LinearLayout.HORIZONTAL
        layoutParams = LinearLayout.LayoutParams(
          ViewGroup.LayoutParams.MATCH_PARENT,
          ViewGroup.LayoutParams.WRAP_CONTENT
        ).apply {
          topMargin = if (rowIndex == 0) 0 else dp(6)
        }
      }

      for (columnIndex in 0 until columns) {
        val cellIndex = rowIndex * columns + columnIndex
        val cell = cells.getOrNull(cellIndex) ?: placeholder
        val view = TextView(container.context).apply {
          text = cell.text
          gravity = Gravity.CENTER
          minHeight = dp(42)
          setTextColor(cell.textColor)
          textSize = cell.textSizeSp
          setBackgroundResource(R.drawable.control_background)
          layoutParams = LinearLayout.LayoutParams(
            0,
            ViewGroup.LayoutParams.WRAP_CONTENT,
            1f
          ).apply {
            if (columnIndex == 1) {
              marginStart = dp(6)
            }
          }
        }
        row.addView(view)
      }

      container.addView(row)
    }
  }
}
