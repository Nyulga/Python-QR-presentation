package com.apsystech.qrscanner.ui

import android.content.Context
import androidx.appcompat.app.AlertDialog

/**
 * Presentation des decisions affichees apres une sauvegarde qualite par lot.
 *
 * Le calcul du resultat qualite reste cote serveur puis dans l'orchestration
 * de l'activite. Ce presenter affiche seulement l'issue deja determinee.
 */
class QualityFlowDialogPresenter(
  private val context: Context
) {
  fun showNonConformingLot(
    message: String,
    onQuit: () -> Unit,
    onResumeQuality: () -> Unit
  ) {
    showDecision(
      title = "Lot non conforme",
      message = message,
      positiveLabel = "Reprendre",
      onQuit = onQuit,
      onPositive = onResumeQuality
    )
  }

  fun showQualityOk(
    message: String,
    onQuit: () -> Unit,
    onOpenManufacturing: () -> Unit
  ) {
    showDecision(
      title = "Controle qualite OK",
      message = message,
      positiveLabel = "Fiche fin fabrication",
      onQuit = onQuit,
      onPositive = onOpenManufacturing
    )
  }

  fun showNextStepAvailable(
    message: String,
    onQuit: () -> Unit,
    onOpenNextStep: () -> Unit
  ) {
    showDecision(
      title = "Etape enregistree",
      message = message,
      positiveLabel = "Controle suivant",
      onQuit = onQuit,
      onPositive = onOpenNextStep
    )
  }

  fun showQualitySaved(
    message: String,
    onQuit: () -> Unit,
    onResumeQuality: () -> Unit
  ) {
    showDecision(
      title = "Controle enregistre",
      message = message,
      positiveLabel = "Reprendre",
      onQuit = onQuit,
      onPositive = onResumeQuality
    )
  }

  private fun showDecision(
    title: String,
    message: String,
    positiveLabel: String,
    onQuit: () -> Unit,
    onPositive: () -> Unit
  ) {
    AlertDialog.Builder(context)
      .setTitle(title)
      .setMessage(message)
      .setNegativeButton("Quitter") { _, _ -> onQuit() }
      .setPositiveButton(positiveLabel) { _, _ -> onPositive() }
      .show()
  }
}
