package com.apsystech.qrscanner.scan

/**
 * Role du fichier :
 * - Couche application mobile, module scanner.
 * - Centralise la protection anti-doublon des lectures QR terrain.
 *
 * La camera peut emettre plusieurs fois le meme QR en quelques centaines de
 * millisecondes. Cette classe garde cette regle hors de l'activite Android pour
 * eviter de melanger etat d'interface et decision de scan.
 */
class ScanDuplicateGuard(
  private val windowMs: Long = 1600L
) {
  private var lastRawValue = ""
  private var lastRawAt = 0L
  private var lastResolvedValue = ""
  private var lastResolvedAt = 0L

  fun shouldAcceptRaw(value: String, nowMs: Long): Boolean {
    if (isDuplicate(value, lastRawValue, lastRawAt, nowMs)) {
      return false
    }
    lastRawValue = value
    lastRawAt = nowMs
    return true
  }

  fun shouldAcceptResolved(value: String, nowMs: Long): Boolean {
    if (isDuplicate(value, lastResolvedValue, lastResolvedAt, nowMs)) {
      return false
    }
    lastResolvedValue = value
    lastResolvedAt = nowMs
    return true
  }

  private fun isDuplicate(value: String, previousValue: String, previousAt: Long, nowMs: Long): Boolean {
    return value == previousValue && nowMs - previousAt < windowMs
  }
}
