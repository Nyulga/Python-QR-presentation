package com.apsystech.qrscanner.api

import com.apsystech.qrscanner.ApiErrorResponse
import com.google.gson.Gson
import com.google.gson.JsonSyntaxException
import okhttp3.ResponseBody
import retrofit2.Response

/**
 * Role du fichier :
 * - Couche infrastructure mobile.
 * - Traduit les reponses HTTP de l'API mobile en JSON type ou en message lisible.
 *
 * Cette classe garde la lecture des corps Retrofit et le parsing Gson hors de
 * l'activite Android. Elle ne decide pas du workflow metier, elle expose
 * seulement les donnees ou une erreur comprehensible pour l'interface.
 */
class MobileApiResponseReader(
  private val gson: Gson
) {
  fun <T> readJson(response: Response<ResponseBody>, type: Class<T>): T {
    return parseJson(readResponse(response), type)
  }

  fun readResponse(response: Response<ResponseBody>): String {
    val raw = if (response.isSuccessful) {
      response.body()?.string().orEmpty()
    } else {
      response.errorBody()?.string().orEmpty()
    }

    if (!response.isSuccessful) {
      throw IllegalStateException(siteErrorMessage(response.code(), response.message(), raw))
    }

    if (raw.isBlank()) {
      throw IllegalStateException("Reponse site vide")
    }

    return raw
  }

  fun <T> parseJson(raw: String, type: Class<T>): T {
    return try {
      gson.fromJson(raw, type)
    } catch (error: JsonSyntaxException) {
      throw IllegalStateException("Reponse site invalide : ${raw.take(120)}", error)
    }
  }

  private fun siteErrorMessage(code: Int, status: String, raw: String): String {
    val siteMessage = parseSiteError(raw)
    return if (siteMessage.isBlank()) {
      "Site HTTP $code $status"
    } else {
      "Site HTTP $code : $siteMessage"
    }
  }

  private fun parseSiteError(raw: String): String {
    val cleaned = raw.trim()
    if (cleaned.isBlank()) return ""

    val parsed = runCatching {
      gson.fromJson(cleaned, ApiErrorResponse::class.java)
    }.getOrNull()

    return listOf(parsed?.error, parsed?.detail)
      .firstOrNull { !it.isNullOrBlank() }
      ?: cleaned.take(180)
  }
}
