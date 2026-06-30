package com.apsystech.qrscanner.scan

import java.net.URI
import java.net.URLDecoder
import java.nio.charset.StandardCharsets
import java.util.Locale

/**
 * Role du fichier :
 * - Couche application mobile, module scanner.
 * - Isole la resolution locale d'une lecture QR avant tout appel reseau.
 * - Reste independant d'Android pour pouvoir etre teste sans demarrer l'interface.
 *
 * Regle importante :
 * - Un numero de serie est normalise en majuscules.
 * - Un jeton public `/p/<token>` reste sensible a la casse et ne doit jamais etre transforme.
 */
object ScanInputResolver {
  fun resolve(rawValue: String): ScanInputResolution {
    val trimmed = rawValue.trim()
    if (trimmed.isBlank()) {
      return ScanInputResolution.Blank
    }

    return try {
      val uri = URI(trimmed)
      val serial = queryParameter(uri.rawQuery, "sn")
      if (!serial.isNullOrBlank()) {
        return ScanInputResolution.Serial(normalizeSerial(serial))
      }

      val token = opaqueProductToken(uri.rawPath)
      if (!token.isNullOrBlank()) {
        return ScanInputResolution.ProductToken(token)
      }

      ScanInputResolution.Serial(normalizeSerial(trimmed))
    } catch (error: Exception) {
      if (trimmed.contains("/p/")) {
        throw IllegalStateException("QR inconnu ou illisible", error)
      }
      ScanInputResolution.Serial(normalizeSerial(trimmed))
    }
  }

  fun normalizeSerial(value: String): String {
    return value.trim().uppercase(Locale.ROOT)
  }

  fun errorMessage(error: Throwable): String {
    val message = error.localizedMessage.orEmpty()
    return when {
      message.contains("ultra debug", ignoreCase = true) -> "Mode demo : QR token non resolu sans serveur"
      message.contains("Jeton", ignoreCase = true) -> "QR inconnu ou illisible"
      message.contains("HTTP 400", ignoreCase = true) -> "QR inconnu ou illisible"
      message.contains("HTTP 404", ignoreCase = true) -> "QR inconnu ou illisible"
      else -> message.ifBlank { "Lecture QR impossible" }
    }
  }

  private fun queryParameter(rawQuery: String?, name: String): String? {
    if (rawQuery.isNullOrBlank()) {
      return null
    }

    return rawQuery
      .split("&")
      .firstNotNullOfOrNull { part ->
        val keyValue = part.split("=", limit = 2)
        val key = decodeUrlComponent(keyValue.firstOrNull().orEmpty())
        if (key != name) {
          null
        } else {
          decodeUrlComponent(keyValue.getOrElse(1) { "" })
        }
      }
  }

  private fun opaqueProductToken(rawPath: String?): String? {
    val segments = rawPath
      .orEmpty()
      .split("/")
      .filter { it.isNotBlank() }
      .map { decodeUrlComponent(it) }
    val markerIndex = segments.indexOf("p")
    if (markerIndex < 0 || markerIndex >= segments.lastIndex) {
      return null
    }
    return segments.lastOrNull()?.trim()?.takeIf { it.isNotBlank() }
  }

  private fun decodeUrlComponent(value: String): String {
    return URLDecoder.decode(value, StandardCharsets.UTF_8.name())
  }
}

sealed class ScanInputResolution {
  data class Serial(val serial: String) : ScanInputResolution()
  data class ProductToken(val token: String) : ScanInputResolution()
  object Blank : ScanInputResolution()
}