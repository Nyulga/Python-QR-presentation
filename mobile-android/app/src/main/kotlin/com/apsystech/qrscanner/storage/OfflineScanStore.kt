package com.apsystech.qrscanner.storage

import android.content.SharedPreferences
import com.apsystech.qrscanner.scan.OfflineScan
import com.google.gson.Gson
import com.google.gson.reflect.TypeToken

/**
 * Role du fichier :
 * - Porter la persistance JSON des scans hors ligne.
 * - Garder MainActivity concentree sur l'etat UI et les actions terrain.
 *
 * Le format JSON existant et la deduplication par numero de serie sont conserves
 * pour ne pas casser les donnees deja stockees sur les telephones.
 */
class OfflineScanStore(
  private val prefs: SharedPreferences,
  private val gson: Gson
) {
  fun load(): List<OfflineScan> {
    val json = prefs.getString(KEY_SCANS, null) ?: return emptyList()
    val type = object : TypeToken<List<OfflineScan>>() {}.type

    return runCatching {
      gson.fromJson<List<OfflineScan>>(json, type)
    }.getOrNull()
      .orEmpty()
      .distinctBy { it.serial }
  }

  fun save(scans: List<OfflineScan>) {
    prefs.edit().putString(KEY_SCANS, gson.toJson(scans)).apply()
  }

  private companion object {
    const val KEY_SCANS = "scans"
  }
}