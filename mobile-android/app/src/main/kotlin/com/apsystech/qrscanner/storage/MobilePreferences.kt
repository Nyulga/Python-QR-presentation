package com.apsystech.qrscanner.storage

import android.content.SharedPreferences

/**
 * Role du fichier :
 * - Encapsuler les cles SharedPreferences propres a l'application mobile.
 * - Eviter que l'activite Android manipule directement les cles de session locale.
 *
 * Les scans hors ligne restent encore geres dans MainActivity pour garder ce lot
 * court ; ils seront extraits separement avec le modele OfflineScan.
 */
class MobilePreferences(
  private val prefs: SharedPreferences
) {
  fun scannerZoomRatio(): Float {
    return prefs.getFloat(KEY_SCANNER_ZOOM_RATIO, 0f)
  }

  fun saveScannerZoomRatio(value: Float) {
    prefs.edit().putFloat(KEY_SCANNER_ZOOM_RATIO, value).apply()
  }

  fun loginSiteUrl(defaultUrl: String): String {
    return prefs.getString(KEY_SITE_URL, defaultUrl) ?: defaultUrl
  }

  fun loginUsername(): String {
    return prefs.getString(KEY_SITE_USERNAME, "").orEmpty()
  }

  fun clearSiteUrl() {
    prefs.edit().remove(KEY_SITE_URL).apply()
  }

  fun saveLoginIdentity(siteUrl: String, username: String, keepSiteUrl: Boolean) {
    prefs.edit().apply {
      if (keepSiteUrl) {
        putString(KEY_SITE_URL, siteUrl)
      } else {
        remove(KEY_SITE_URL)
      }
      putString(KEY_SITE_USERNAME, username)
    }.apply()
  }

  private companion object {
    const val KEY_SCANNER_ZOOM_RATIO = "scanner_zoom_ratio"
    const val KEY_SITE_URL = "site_url"
    const val KEY_SITE_USERNAME = "site_username"
  }
}