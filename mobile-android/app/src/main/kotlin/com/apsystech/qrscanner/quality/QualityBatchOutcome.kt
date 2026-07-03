package com.apsystech.qrscanner.quality

import com.apsystech.qrscanner.QualityPlanDto

/**
 * Decision de feedback apres l'enregistrement d'un controle qualite par lot (lot M17).
 *
 * Regle **serveur** : c'est le plan qualite renvoye par le serveur (all_ok / has_failed /
 * total_steps / completed_steps) qui decide de la suite. Cette fonction ne fait que
 * traduire ces plans en une issue ; l'APK ne recalcule aucune regle metier. Le choix du
 * dialogue et des actions reste dans MainActivity, qui se contente d'un `when` sur l'issue.
 */
enum class QualityBatchOutcome {
  /** Au moins un controle bloquant est KO -> produits en non conforme. */
  FAILED,
  /** Tous les produits pertinents sont OK -> fin de fabrication. */
  ALL_OK,
  /** Une etape de controle supplementaire est disponible pour le lot. */
  NEXT_STEP,
  /** Le lot reste en controle qualite (rien de plus a faire pour l'instant). */
  SAVED;

  companion object {
    /**
     * @param relevantSerials serials du lot effectivement presents dans la reponse serveur.
     * @param plans plan qualite par serial renvoye par le serveur.
     */
    fun decide(
      relevantSerials: List<String>,
      plans: Map<String, QualityPlanDto>,
    ): QualityBatchOutcome {
      val failed = relevantSerials.any { plans[it]?.hasFailed == true }
      val allOk = relevantSerials.isNotEmpty() && relevantSerials.all { plans[it]?.allOk == true }
      val canContinue = relevantSerials.any {
        val plan = plans[it]
        plan != null && !plan.allOk && !plan.hasFailed &&
          (plan.totalSteps ?: 1) > (plan.completedSteps ?: 0)
      }
      val hasMultipleSteps = relevantSerials.any { (plans[it]?.totalSteps ?: 1) > 1 }

      return when {
        failed -> FAILED
        allOk -> ALL_OK
        hasMultipleSteps && canContinue -> NEXT_STEP
        else -> SAVED
      }
    }
  }
}
