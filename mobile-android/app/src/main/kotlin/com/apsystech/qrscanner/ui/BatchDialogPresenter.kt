package com.apsystech.qrscanner.ui

import android.content.Context
import androidx.appcompat.app.AlertDialog

/**
 * Presentation des dialogues lies au travail par lot.
 *
 * Les decisions de workflow restent dans l'activite appelante. Ce presenter
 * garde uniquement le rendu Android et les libelles visibles par l'operateur.
 */
class BatchDialogPresenter(
  private val context: Context
) {
  fun showUnavailableProducts(
    reasons: Collection<String>,
    canContinueToLogistics: Boolean,
    onContinueToLogistics: () -> Unit
  ) {
    val dialog = AlertDialog.Builder(context)
      .setTitle("Produits non disponibles")
      .setMessage(reasons.joinToString("\n"))

    if (canContinueToLogistics) {
      dialog
        .setNegativeButton("Voir liste", null)
        .setPositiveButton("Actions logistique") { _, _ -> onContinueToLogistics() }
    } else {
      dialog.setPositiveButton("OK", null)
    }
    dialog.show()
  }

  fun showRejectedSerials(serials: List<String>) {
    AlertDialog.Builder(context)
      .setTitle("Numeros ecartes")
      .setMessage(serials.joinToString("\n"))
      .setPositiveButton("OK", null)
      .show()
  }

  fun showAssignmentCompleted(
    message: String,
    canStartQuality: Boolean,
    onReturnToScanner: () -> Unit,
    onQuit: () -> Unit,
    onStartQuality: () -> Unit
  ) {
    val dialog = AlertDialog.Builder(context)
      .setTitle("Affectation terminee")

    if (canStartQuality) {
      dialog
        .setMessage("$message\nPasser au controle qualite etape 1 ?")
        .setNegativeButton("Quitter") { _, _ -> onQuit() }
        .setPositiveButton("Controle etape 1") { _, _ -> onStartQuality() }
    } else {
      dialog
        .setMessage(message)
        .setPositiveButton("Retour scanner") { _, _ -> onReturnToScanner() }
    }
    dialog.show()
  }

  fun showLocationChoice(
    statuses: List<String>,
    defaultStatus: String,
    onQuit: () -> Unit,
    onValidate: (String) -> Unit
  ) {
    var selectedIndex = statuses.indexOf(defaultStatus).takeIf { it >= 0 } ?: 0
    AlertDialog.Builder(context)
      .setTitle("Situer les produits")
      .setMessage("Tous les controles sont OK. Choisis ou placer le lot.")
      .setSingleChoiceItems(statuses.toTypedArray(), selectedIndex) { _, which ->
        selectedIndex = which
      }
      .setNegativeButton("Quitter") { _, _ -> onQuit() }
      .setPositiveButton("Valider") { _, _ -> onValidate(statuses[selectedIndex]) }
      .show()
  }

  fun showLotFinished(
    message: String,
    onQuit: () -> Unit
  ) {
    AlertDialog.Builder(context)
      .setTitle("Lot termine")
      .setMessage(message)
      .setPositiveButton("Quitter") { _, _ -> onQuit() }
      .show()
  }
}
