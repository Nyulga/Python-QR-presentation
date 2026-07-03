package com.apsystech.qrscanner.quality

import com.apsystech.qrscanner.QualityPlanDto
import org.junit.Assert.assertEquals
import org.junit.Test

/**
 * Filet M17 : verrouille la traduction des plans qualite serveur en issue de lot. C'est la
 * logique qui aiguille l'operateur vers non-conforme / fin de fab / etape suivante.
 */
class QualityBatchOutcomeTest {

  private fun plan(
    allOk: Boolean = false,
    hasFailed: Boolean = false,
    total: Int? = 1,
    completed: Int? = 0,
  ) = QualityPlanDto(allOk = allOk, hasFailed = hasFailed, totalSteps = total, completedSteps = completed)

  @Test
  fun failed_takes_priority_even_if_another_is_ok() {
    val out = QualityBatchOutcome.decide(
      listOf("A", "B"),
      mapOf("A" to plan(hasFailed = true), "B" to plan(allOk = true))
    )
    assertEquals(QualityBatchOutcome.FAILED, out)
  }

  @Test
  fun all_ok_when_every_relevant_serial_ok() {
    val out = QualityBatchOutcome.decide(
      listOf("A", "B"),
      mapOf("A" to plan(allOk = true), "B" to plan(allOk = true))
    )
    assertEquals(QualityBatchOutcome.ALL_OK, out)
  }

  @Test
  fun next_step_when_multi_step_and_can_continue() {
    val out = QualityBatchOutcome.decide(
      listOf("A"),
      mapOf("A" to plan(total = 3, completed = 1))
    )
    assertEquals(QualityBatchOutcome.NEXT_STEP, out)
  }

  @Test
  fun saved_when_single_step_neither_ok_nor_failed() {
    val out = QualityBatchOutcome.decide(
      listOf("A"),
      mapOf("A" to plan(total = 1, completed = 1))
    )
    assertEquals(QualityBatchOutcome.SAVED, out)
  }

  @Test
  fun empty_relevant_serials_is_saved_not_all_ok() {
    val out = QualityBatchOutcome.decide(emptyList(), emptyMap())
    assertEquals(QualityBatchOutcome.SAVED, out)
  }
}
