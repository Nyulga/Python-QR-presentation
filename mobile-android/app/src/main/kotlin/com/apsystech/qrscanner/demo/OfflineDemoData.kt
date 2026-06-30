package com.apsystech.qrscanner.demo

import com.apsystech.qrscanner.MobileDashboardResponse
import com.apsystech.qrscanner.ProductDto
import com.apsystech.qrscanner.scan.ScannerMode

/**
 * Role du fichier :
 * - Couche application mobile, module demo.
 * - Fournit les donnees ultra-debug utilisees sans NAS ni API.
 *
 * Cette source de donnees locale garde le mode demo testable et evite de
 * melanger fixtures terrain, rendu Android et orchestration API dans l'activite.
 */
class OfflineDemoData(
  private val today: () -> String,
  private val finishedManufacturingStatus: String,
  private val qualityInProgressStatus: String,
  private val shippedStatus: String,
  private val stockLocation: String,
  private val clientLocation: String
) {
  val clientOptions = listOf("Hotel Neptune", "Atelier demo", "Client test")

  fun dashboardResponse(
    categories: List<String>,
    statuses: List<String>,
    clientOptions: List<String>
  ): MobileDashboardResponse {
    return MobileDashboardResponse(
      csrfToken = "demo-csrf",
      isAdmin = true,
      isSuperadmin = true,
      categories = categories,
      statuses = statuses,
      stats = mapOf(
        "actifs" to 192,
        "non_affecte" to 185,
        "stock" to 3,
        "sav" to 2,
        "corbeille" to 4
      ),
      qualityStats = mapOf("ok" to 4, "a_traiter" to 0),
      qualityAlerts = products().filter { it.statut == qualityInProgressStatus },
      systemFieldOptions = mapOf("client" to clientOptions)
    )
  }

  fun products(): List<ProductDto> {
    return listOf(
      ProductDto(
        serial = "T4-0004821",
        productFamily = "Tete T4",
        produit = "Tete T4",
        statut = finishedManufacturingStatus,
        emplacement = stockLocation,
        dateFab = today(),
        ordreFabrication = "OF-2406"
      ),
      ProductDto(
        serial = "T4-0004822",
        productFamily = "Tete T4",
        produit = "Tete T4",
        statut = finishedManufacturingStatus,
        emplacement = stockLocation,
        dateFab = today(),
        ordreFabrication = "OF-2406"
      ),
      ProductDto(
        serial = "MUZA-000318",
        productFamily = "Muza",
        produit = "Muza Touch",
        statut = qualityInProgressStatus,
        emplacement = qualityInProgressStatus,
        dateFab = today(),
        ordreFabrication = "OF-2410"
      ),
      ProductDto(
        serial = "T4-0004760",
        productFamily = "Rallonge T4",
        produit = "Rallonge T4",
        statut = shippedStatus,
        emplacement = clientLocation,
        client = "Hotel Neptune",
        dateFab = "2026-06-20",
        ordreFabrication = "OF-2380"
      ),
      ProductDto(
        serial = "T4-0004698",
        productFamily = "Embase T4",
        produit = "Embase T4",
        statut = "KO",
        emplacement = "SAV",
        dateFab = "2026-06-18",
        ordreFabrication = "OF-2375"
      )
    )
  }

  fun product(serial: String): ProductDto? {
    return products().firstOrNull { it.serial == serial }
  }

  fun seedSerials(mode: ScannerMode): List<String> {
    return when (mode) {
      ScannerMode.PRODUCTION_BATCH -> listOf("T4-0004821", "SN-A-AFFECTER")
      ScannerMode.LOGISTICS -> listOf("T4-0004821", "MUZA-000318")
    }
  }
}
