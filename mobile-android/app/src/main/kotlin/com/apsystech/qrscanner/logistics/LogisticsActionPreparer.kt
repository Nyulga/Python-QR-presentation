package com.apsystech.qrscanner.logistics

/**
 * Prepare les donnees communes aux actions logistique de lot.
 *
 * Cette classe isole les validations locales non critiques de l'activite Android :
 * presence d'un lot, numero de commande, nettoyage des champs et client connu.
 * Le serveur reste la source de verite pour les regles metier finales.
 */
object LogisticsActionPreparer {
  fun prepare(
    serials: List<String>,
    orderNumber: String,
    systemFields: Map<String, String>,
    customFields: Map<String, String>,
    clientBySerial: Map<String, String>
  ): LogisticsActionPreparation {
    if (serials.isEmpty()) {
      return LogisticsActionPreparation.Blocked("Aucun produit verifie dans le lot")
    }

    val cleanOrderNumber = orderNumber.trim()
    if (cleanOrderNumber.isBlank()) {
      return LogisticsActionPreparation.Blocked("Numero de commande obligatoire")
    }

    val cleanSystemFields = nonBlankValues(systemFields)
    val missingClients = missingClientSerials(serials, cleanSystemFields["client"].orEmpty(), clientBySerial)
    if (missingClients.isNotEmpty()) {
      return LogisticsActionPreparation.Blocked("Client obligatoire pour : ${missingClients.joinToString(", ")}")
    }

    return LogisticsActionPreparation.Ready(
      LogisticsActionPayload(
        serials = serials,
        orderNumber = cleanOrderNumber,
        systemFields = cleanSystemFields,
        customFields = nonBlankValues(customFields)
      )
    )
  }

  private fun nonBlankValues(values: Map<String, String>): Map<String, String> {
    return values.mapValues { it.value.trim() }
      .filterValues { it.isNotBlank() }
  }

  private fun missingClientSerials(
    serials: List<String>,
    client: String,
    clientBySerial: Map<String, String>
  ): List<String> {
    if (client.trim().isNotBlank()) {
      return emptyList()
    }
    return serials.filter { serial -> clientBySerial[serial].orEmpty().trim().isBlank() }
  }
}

sealed class LogisticsActionPreparation {
  data class Ready(val payload: LogisticsActionPayload) : LogisticsActionPreparation()
  data class Blocked(val message: String) : LogisticsActionPreparation()
}

data class LogisticsActionPayload(
  val serials: List<String>,
  val orderNumber: String,
  val systemFields: Map<String, String>,
  val customFields: Map<String, String>
)
