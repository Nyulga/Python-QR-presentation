package com.apsystech.qrscanner.format

import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * Formats de date utilises par l'application mobile.
 *
 * Les patterns restent identiques a ceux de l'activite historique pour ne pas
 * modifier les exports, les fiches fabrication ou les noms de fichiers.
 */
object MobileDateFormatter {
  fun timestampForCsv(): String {
    return SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.FRANCE).format(Date())
  }

  fun todayForProduct(): String {
    return SimpleDateFormat("yyyy-MM-dd", Locale.FRANCE).format(Date())
  }

  fun fileTimestamp(): String {
    return SimpleDateFormat("yyyyMMdd_HHmmss", Locale.FRANCE).format(Date())
  }
}
