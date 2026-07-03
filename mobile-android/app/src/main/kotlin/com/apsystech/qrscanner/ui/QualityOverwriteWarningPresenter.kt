package com.apsystech.qrscanner.ui

import android.content.Context
import androidx.appcompat.app.AlertDialog

/**
 * Presentation de l'avertissement avant reecriture d'un controle qualite.
 *
 * La regle metier reste cote serveur : ce presenter affiche uniquement les
 * avertissements deja fournis par l'API mobile.
 */
data class QualityOverwriteWarning(
  val serial: String,
  val reason: String
)

class QualityOverwriteWarningPresenter(
  private val context: Context
) {
  fun confirmIfNeeded(
    warnings: Collection<QualityOverwriteWarning>,
    onConfirm: () -> Unit
  ) {
    if (warnings.isEmpty()) {
      onConfirm()
      return
    }

    val details = warnings.joinToString("\n") { warning ->
      "${warning.serial} : ${warning.reason}"
    }
    AlertDialog.Builder(context)
      .setTitle("Attention controle qualite")
      .setMessage(
        "Attention, vous allez modifier les QC de ce/ces produit(s), etes-vous sur ?\n\n" +
          "$details\n\nContinuer ?"
      )
      .setNegativeButton("Annuler", null)
      .setPositiveButton("Confirmer") { _, _ -> onConfirm() }
      .show()
  }

  companion object {
    const val DEFAULT_REASON = "Controle qualite deja enregistre"
  }
}
