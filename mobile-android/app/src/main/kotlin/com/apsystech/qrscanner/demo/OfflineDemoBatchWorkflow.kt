package com.apsystech.qrscanner.demo

import com.apsystech.qrscanner.scan.OfflineScan
import com.apsystech.qrscanner.ProductDto

/**
 * Role du fichier :
 * - Couche application mobile, module demo.
 * - Porte les decisions de verification des lots ultra-debug.
 *
 * Le mode ultra-debug ne doit appeler ni NAS ni API. Cette classe garde donc les
 * decisions de lot simule hors de l'activite Android tout en conservant les
 * memes resultats visibles pour l'operateur.
 */
class OfflineDemoBatchWorkflow(
  private val product: (String) -> ProductDto?,
  private val finishedManufacturingStatus: String,
  private val stockLocation: String
) {
  fun verifyLogistics(scans: List<OfflineScan>): DemoLogisticsVerification {
    val acceptedProducts = mutableMapOf<String, ProductDto>()
    val rejectedReasons = mutableMapOf<String, String>()

    scans.forEach { scan ->
      val product = product(scan.serial)
      if (product?.statut == finishedManufacturingStatus && product.emplacement == stockLocation) {
        acceptedProducts[scan.serial] = product
      } else {
        rejectedReasons[scan.serial] = "Refuse : ${product?.emplacement ?: "introuvable"}"
      }
    }

    return DemoLogisticsVerification(acceptedProducts, rejectedReasons)
  }

  fun verifyProduction(scans: List<OfflineScan>): DemoProductionVerification {
    val products = mutableMapOf<String, ProductDto>()
    val needsAssignmentSerials = mutableSetOf<String>()

    scans.forEach { scan ->
      val product = product(scan.serial)
      if (product == null) {
        products[scan.serial] = ProductDto(
          serial = scan.serial,
          produit = "Sous-ensemble non affecte",
          statut = "Non affecte"
        )
        needsAssignmentSerials += scan.serial
      } else {
        products[scan.serial] = product
      }
    }

    return DemoProductionVerification(products, needsAssignmentSerials)
  }
}

data class DemoLogisticsVerification(
  val acceptedProducts: Map<String, ProductDto>,
  val rejectedReasons: Map<String, String>
)

data class DemoProductionVerification(
  val products: Map<String, ProductDto>,
  val needsAssignmentSerials: Set<String>
)
