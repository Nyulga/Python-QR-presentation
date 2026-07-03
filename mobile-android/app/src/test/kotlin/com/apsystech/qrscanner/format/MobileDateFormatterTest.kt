package com.apsystech.qrscanner.format

import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Filet M21 : verrouille la *forme* des formats de date (pas la valeur, dependante de
 * l'horloge). Ces patterns servent aux exports CSV, aux fiches et aux noms de fichiers ;
 * un changement silencieux casserait ces sorties.
 */
class MobileDateFormatterTest {

  @Test
  fun todayForProduct_is_iso_date() {
    val value = MobileDateFormatter.todayForProduct()
    assertTrue("attendu yyyy-MM-dd, obtenu $value", Regex("""\d{4}-\d{2}-\d{2}""").matches(value))
  }

  @Test
  fun timestampForCsv_is_iso_datetime() {
    val value = MobileDateFormatter.timestampForCsv()
    assertTrue(
      "attendu yyyy-MM-dd HH:mm:ss, obtenu $value",
      Regex("""\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}""").matches(value)
    )
  }

  @Test
  fun fileTimestamp_is_compact() {
    val value = MobileDateFormatter.fileTimestamp()
    assertTrue("attendu yyyyMMdd_HHmmss, obtenu $value", Regex("""\d{8}_\d{6}""").matches(value))
  }
}
