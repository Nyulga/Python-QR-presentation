package com.apsystech.qrscanner.ui

import android.content.Context
import androidx.appcompat.app.AlertDialog

/**
 * Presentation centralisee des dialogues d'action simples.
 *
 * Les decisions de workflow restent dans l'activite appelante ; ce presenter ne
 * porte que le rendu Android et le branchement des boutons.
 */
class ActionDialogPresenter(
  private val context: Context
) {
  fun confirm(
    title: String,
    message: String,
    negativeLabel: String = "Annuler",
    positiveLabel: String = "Confirmer",
    onCancel: (() -> Unit)? = null,
    onConfirm: () -> Unit
  ) {
    AlertDialog.Builder(context)
      .setTitle(title)
      .setMessage(message)
      .setNegativeButton(negativeLabel) { _, _ -> onCancel?.invoke() }
      .setPositiveButton(positiveLabel) { _, _ -> onConfirm() }
      .show()
  }

  fun choose(
    title: String,
    options: List<ActionChoice>
  ) {
    AlertDialog.Builder(context)
      .setTitle(title)
      .setItems(options.map { it.label }.toTypedArray()) { _, which ->
        options.getOrNull(which)?.onSelected?.invoke()
      }
      .show()
  }
}

data class ActionChoice(
  val label: String,
  val onSelected: () -> Unit
)
