package com.apsystech.qrscanner.scan

import com.apsystech.qrscanner.ResolveTokenResponse

/**
 * Role du fichier :
 * - Couche application mobile, module scanner.
 * - Coordonne la resolution d'une lecture QR jusqu'au numero de serie utilisable.
 *
 * Le fichier ne connait pas Retrofit directement : l'appel reseau est fourni par
 * injection de fonction afin de garder la logique testable et limitee au besoin QR.
 */
class ScanTokenResolver(
  private val resolveToken: suspend (String) -> ResolveTokenResponse
) {
  suspend fun resolve(rawValue: String): ScanSerialResolution {
    return when (val resolution = ScanInputResolver.resolve(rawValue)) {
      ScanInputResolution.Blank -> ScanSerialResolution("")
      is ScanInputResolution.Serial -> ScanSerialResolution(resolution.serial)
      is ScanInputResolution.ProductToken -> resolveProductToken(resolution.token)
    }
  }

  private suspend fun resolveProductToken(token: String): ScanSerialResolution {
    val response = resolveToken(token)
    val serial = response.serial.orEmpty()
    if (serial.isBlank()) {
      throw IllegalStateException("QR inconnu ou illisible")
    }
    return ScanSerialResolution(ScanInputResolver.normalizeSerial(serial), response.csrfToken)
  }
}

data class ScanSerialResolution(
  val serial: String,
  val csrfToken: String? = null
)
