package com.apsystech.qrscanner.ui

import android.widget.Button
import android.widget.TextView
import com.apsystech.qrscanner.scan.BatchStage
import com.apsystech.qrscanner.scan.ScannerMode

/**
 * Rendu de l'en-tete de la liste de scans : compteur, libelles des deux boutons
 * d'action, etat active/desactive, et titre « dernier numero ».
 *
 * Responsabilite unique : traduire l'etat du lot (mode + etape + comptes) en textes et
 * etats de vues. Aucune logique de scan, de reseau ni de stockage : MainActivity fournit
 * les comptes bruts, le renderer decide de l'affichage. Extrait de
 * MainActivity.renderScans (lot M16). Le tableau des numeros lui-meme est rendu a part
 * par [SerialTableRenderer].
 */
class ScanListRenderer(
  private val countText: TextView,
  private val updateLastButton: Button,
  private val exportSiteButton: Button,
  private val lastSerialText: TextView,
) {

  /**
   * @param lastSerial dernier numero scanne, ou null si la liste est vide.
   */
  fun render(
    mode: ScannerMode,
    stage: BatchStage,
    scanCount: Int,
    validCount: Int,
    rejectedCount: Int,
    lastSerial: String?,
  ) {
    val logistics = mode == ScannerMode.LOGISTICS

    countText.text = if (logistics) {
      when {
        stage == BatchStage.SCANNING -> "$scanCount scan(s) logistique"
        rejectedCount > 0 -> "$validCount en stock / $rejectedCount ecarte(s)"
        else -> "$validCount en stock"
      }
    } else {
      when {
        stage == BatchStage.SCANNING -> if (scanCount <= 1) "$scanCount scan" else "$scanCount scans"
        rejectedCount > 0 -> "$validCount valide(s) / $rejectedCount ecarte(s)"
        else -> "$validCount valide(s)"
      }
    }

    updateLastButton.isEnabled = scanCount > 0
    exportSiteButton.isEnabled = if (logistics) scanCount > 0 else stage != BatchStage.SCANNING

    if (logistics) {
      when (stage) {
        BatchStage.SCANNING -> {
          updateLastButton.text = "Verifier stock"
          exportSiteButton.text = "Quitter lot"
        }
        BatchStage.VERIFIED,
        BatchStage.ASSIGNED -> {
          updateLastButton.text = "Creer / expedier"
          exportSiteButton.text = "Quitter lot"
        }
      }
    } else {
      when (stage) {
        BatchStage.SCANNING -> {
          updateLastButton.text = "Verifier la liste"
          exportSiteButton.text = "Quitter lot"
        }
        BatchStage.VERIFIED -> {
          updateLastButton.text = "Continuer"
          exportSiteButton.text = "Quitter lot"
        }
        BatchStage.ASSIGNED -> {
          updateLastButton.text = "Controle qualite"
          exportSiteButton.text = "Quitter lot"
        }
      }
    }

    val title = if (logistics) "Lot logistique" else "Tableau des numeros"
    lastSerialText.text = if (lastSerial == null) title else "$title - dernier : $lastSerial"
  }
}
