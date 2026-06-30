package com.apsystech.qrscanner.scan

/**
 * Modeles locaux du scan atelier.
 *
 * Ils restent volontairement sans dependance Android afin de pouvoir sortir peu
 * a peu la logique de lot hors de MainActivity puis la tester en JVM.
 */
data class OfflineScan(
  val serial: String,
  val produit: String,
  val statut: String,
  val client: String,
  val dateFab: String,
  val commentaire: String,
  val scannedAt: String
)

enum class BatchStage {
  SCANNING,
  VERIFIED,
  ASSIGNED
}

enum class ScannerMode {
  PRODUCTION_BATCH,
  LOGISTICS
}