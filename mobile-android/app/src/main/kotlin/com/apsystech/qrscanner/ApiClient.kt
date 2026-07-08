package com.apsystech.qrscanner

import com.google.gson.GsonBuilder
import com.google.gson.JsonParser
import okhttp3.Interceptor
import okhttp3.OkHttpClient
import okhttp3.JavaNetCookieJar
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import okhttp3.logging.HttpLoggingInterceptor
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import java.net.CookieManager
import java.net.CookiePolicy
import java.net.HttpCookie
import java.net.URI
import java.util.concurrent.TimeUnit

/**
 * Fabrique du client HTTP Retrofit ([ApsysApi]) partagé par l'application mobile.
 *
 * Rôle : construire un client OkHttp/Retrofit (timeouts, cookies partagés, journalisation en debug,
 * désenveloppage JSON via [JsonEnvelopeInterceptor]), normaliser l'URL de base saisie (schéma,
 * suppression d'`index.php`, slash final ; http en intranet local, https sinon) et gérer les
 * cookies de session (lecture/effacement).
 * Couche : infrastructure réseau (front mobile).
 */
object ApiClient {
  private val cookieManager = CookieManager(null, CookiePolicy.ACCEPT_ALL)

  fun create(baseUrl: String): ApsysApi {
    val logging = HttpLoggingInterceptor().apply {
      level = if (BuildConfig.DEBUG) {
        HttpLoggingInterceptor.Level.BASIC
      } else {
        HttpLoggingInterceptor.Level.NONE
      }
    }

    val client = OkHttpClient.Builder()
      .cookieJar(JavaNetCookieJar(cookieManager))
      .connectTimeout(15, TimeUnit.SECONDS)
      .readTimeout(30, TimeUnit.SECONDS)
      .addInterceptor(JsonEnvelopeInterceptor)
      .addInterceptor(logging)
      .build()

    val gson = GsonBuilder()
      .setLenient()
      .create()

    return Retrofit.Builder()
      .baseUrl(normalizeBaseUrl(baseUrl))
      .client(client)
      .addConverterFactory(GsonConverterFactory.create(gson))
      .build()
      .create(ApsysApi::class.java)
  }

  fun clearCookies() {
    cookieManager.cookieStore.removeAll()
  }

  fun cookiesFor(baseUrl: String): List<HttpCookie> {
    return cookieManager.cookieStore.get(URI(normalizeBaseUrl(baseUrl)))
  }

  fun normalizeBaseUrl(rawUrl: String): String {
    var url = rawUrl.trim()

    if (url.isEmpty()) {
      return BuildConfig.API_BASE_URL
    }

    if (!url.startsWith("http://") && !url.startsWith("https://")) {
      url = if (looksLikeLocalIntranet(url)) "http://$url" else "https://$url"
    }

    val index = url.indexOf("index.php", ignoreCase = true)

    if (index >= 0) {
      url = url.substring(0, index)
    }

    return if (url.endsWith("/")) url else "$url/"
  }

  private fun looksLikeLocalIntranet(url: String): Boolean {
    val host = url.substringBefore("/").substringBefore(":").lowercase()

    return host == "localhost" ||
      host.endsWith(".local") ||
      host.startsWith("192.168.") ||
      host.startsWith("10.") ||
      host.matches(Regex("""172\.(1[6-9]|2\d|3[0-1])\..*"""))
  }

  private object JsonEnvelopeInterceptor : Interceptor {
    override fun intercept(chain: Interceptor.Chain): Response {
      val response = chain.proceed(chain.request())
      val body = response.body ?: return response
      val contentType = body.contentType()
      val raw = body.string()
      val cleaned = unwrapJsonEnvelope(raw)

      return response.newBuilder()
        .body(cleaned.toResponseBody(contentType))
        .build()
    }

    private fun unwrapJsonEnvelope(raw: String): String {
      var current = raw.trim()

      repeat(4) {
        val decoded = decodeJsonString(current)

        if (decoded != null && decoded != current) {
          current = decoded.trim()
          return@repeat
        }

        val unwrapped = unwrapParentheses(current)

        if (unwrapped != current) {
          current = unwrapped.trim()
          return@repeat
        }

        return current
      }

      return current
    }

    private fun decodeJsonString(value: String): String? {
      if (!value.startsWith("\"")) {
        return null
      }

      return runCatching {
        val parsed = JsonParser.parseString(value)

        if (parsed.isJsonPrimitive && parsed.asJsonPrimitive.isString) {
          parsed.asString
        } else {
          null
        }
      }.getOrNull()
    }

    private fun unwrapParentheses(value: String): String {
      if (value.startsWith("({") && value.endsWith("})")) {
        return value.substring(1, value.length - 1)
      }

      if (value.startsWith("(") && value.endsWith(")")) {
        val inner = value.substring(1, value.length - 1).trim()

        if (inner.startsWith("{") || inner.startsWith("[")) {
          return inner
        }
      }

      return value
    }
  }
}
