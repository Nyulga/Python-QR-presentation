package com.apsystech.qrscanner.quality

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Filet M17 : verrouille la construction du payload `quality/save`. Un champ perdu ou une
 * regle de repli modifiee ici enverrait un controle qualite silencieusement faux au serveur.
 */
class QualityPayloadBuilderTest {

  @Test
  fun buildChecks_uses_rule_metadata_when_present() {
    val checks = QualityPayloadBuilder.buildChecks(
      listOf(
        QualityPayloadBuilder.CheckInput(
          ruleId = 7, label = "Visuel", stepOrder = 2, stepName = "Etape 2",
          isBlocking = true, value = "ok"
        )
      ),
      qualityStep = 1
    )
    assertEquals(1, checks.size)
    val c = checks[0]
    assertEquals("7", c.ruleId)
    assertEquals("Visuel", c.label)
    assertEquals(2, c.stepOrder)
    assertEquals("Etape 2", c.stepName)
    assertTrue(c.isBlocking)
    assertEquals("ok", c.value)
  }

  @Test
  fun buildChecks_falls_back_on_index_and_step_when_metadata_missing() {
    val checks = QualityPayloadBuilder.buildChecks(
      listOf(
        QualityPayloadBuilder.CheckInput(
          ruleId = null, label = null, stepOrder = null, stepName = null,
          isBlocking = false, value = "ko"
        )
      ),
      qualityStep = 3
    )
    val c = checks[0]
    assertEquals("default_0", c.ruleId)
    assertEquals("", c.label)
    assertEquals(3, c.stepOrder)
    assertEquals("Etape 3", c.stepName)
    assertFalse(c.isBlocking)
    assertEquals("ko", c.value)
  }

  @Test
  fun buildItem_maps_three_historic_controls_and_keeps_defaults() {
    val item = QualityPayloadBuilder.buildItem(
      QualityPayloadBuilder.ItemInput(
        serial = "S1", qualityStep = 1, comment = "ras", moveToStock = true,
        checks = listOf(
          QualityPayloadBuilder.CheckInput(1, "V", 1, "E1", true, "ok"),
          QualityPayloadBuilder.CheckInput(2, "F", 1, "E1", true, "ko"),
          QualityPayloadBuilder.CheckInput(3, "Et", 1, "E1", false, "na"),
        )
      )
    )
    assertEquals("S1", item.serial)
    // resultat reste "en_attente" : c'est le serveur qui calcule le verdict.
    assertEquals("en_attente", item.resultat)
    assertEquals("ok", item.controleVisuel)
    assertEquals("ko", item.controleFonctionnel)
    assertEquals("na", item.controleEtiquette)
    assertEquals("ras", item.commentaire)
    assertTrue(item.moveToStock)
    assertEquals(3, item.checks.size)
  }

  @Test
  fun buildItem_missing_controls_default_to_en_attente() {
    val item = QualityPayloadBuilder.buildItem(
      QualityPayloadBuilder.ItemInput(
        serial = "S2", qualityStep = 1, comment = "", moveToStock = false, checks = emptyList()
      )
    )
    assertEquals("en_attente", item.controleVisuel)
    assertEquals("en_attente", item.controleFonctionnel)
    assertEquals("en_attente", item.controleEtiquette)
    assertEquals(0, item.checks.size)
  }
}
