package com.apsystech.qrscanner.ui

import android.graphics.Typeface
import android.view.Gravity
import android.view.ViewGroup
import android.widget.LinearLayout
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import com.apsystech.qrscanner.BuildConfig
import com.apsystech.qrscanner.R
import com.apsystech.qrscanner.scan.ScannerMode

/**
 * Construit l'écran de choix du mode de scan (bandeau retour + carte « Scan production »
 * + carte « Scan logistique » + note démo éventuelle).
 *
 * Rôle : sortir de `MainActivity` le rendu, purement visuel, du sélecteur de mode, à
 * comportement strictement identique.
 * Couche : présentation (front mobile).
 *
 * Dépendances injectées (pour rester découplé de l'`Activity`) :
 * - [activity] : contexte Android nécessaire à la création des vues et aux couleurs ;
 * - [dp] : conversion dp → pixels (primitive de l'`Activity`) ;
 * - [addText] : primitive d'ajout de libellé (texte, parent, taille, gras) → `TextView` ;
 * - [onBack] : action du bouton retour (retour à l'accueil atelier) ;
 * - [onModeSelected] : ouverture du scanner dans le mode choisi.
 *
 * La commutation de panneaux (visibilité, titre, fonds) reste dans l'`Activity` : ce
 * renderer ne fait qu'empiler des vues dans le conteneur fourni. Aucun appel réseau.
 */
class ScannerModePickerRenderer(
    private val activity: AppCompatActivity,
    private val dp: (Int) -> Int,
    private val addText: (String, LinearLayout, Float, Boolean) -> TextView,
    private val onBack: () -> Unit,
    private val onModeSelected: (ScannerMode) -> Unit,
) {
    /** Rendu complet du sélecteur de mode dans [root]. */
    fun render(root: LinearLayout) {
        addHeader(root)

        val body = LinearLayout(activity).apply {
            orientation = LinearLayout.VERTICAL
            minimumHeight = activity.resources.displayMetrics.heightPixels - dp(120)
            setBackgroundColor(ContextCompat.getColor(activity, R.color.apsys_background))
            setPadding(dp(26), dp(22), dp(26), dp(116))
        }
        root.addView(
            body,
            LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT,
            ),
        )

        addText("Que voulez-vous scanner ?", body, 19f, true).apply {
            setTextColor(ContextCompat.getColor(activity, R.color.apsys_text))
            setPadding(0, 0, 0, dp(4))
        }
        addText(
            "Choisissez le mode adapté à votre poste. La liste de scan en cours est propre à chaque mode.",
            body,
            13f,
            false,
        ).apply {
            setTextColor(ContextCompat.getColor(activity, R.color.apsys_muted))
            setLineSpacing(0f, 1.18f)
            setPadding(0, 0, 0, dp(22))
        }

        addModeCard(
            parent = body,
            icon = "▣",
            eyebrow = "LOT DE FABRICATION",
            title = "Scan production",
            description = "Scanner le lot atelier, vérifier les numéros, affecter le type, lancer les contrôles qualité puis la mise en stock.",
            iconBackground = R.drawable.atelier_mode_icon_production,
        ) {
            onModeSelected(ScannerMode.PRODUCTION_BATCH)
        }
        addModeCard(
            parent = body,
            icon = "■",
            eyebrow = "STOCK → EXPÉDITION",
            title = "Scan logistique",
            description = "Vérifier les produits en stock, préparer l’expédition, créer un bundle et expédier.",
            iconBackground = R.drawable.atelier_mode_icon_logistics,
        ) {
            onModeSelected(ScannerMode.LOGISTICS)
        }

        if (BuildConfig.OFFLINE_DEMO) {
            addText(
                "ⓘ  Mode ultra debug actif : données simulées, sans NAS ni API.",
                body,
                12f,
                false,
            ).apply {
                setTextColor(ContextCompat.getColor(activity, R.color.apsys_muted))
                setPadding(dp(4), dp(10), 0, 0)
            }
        }
    }

    private fun addHeader(root: LinearLayout) {
        val header = LinearLayout(activity).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            minimumHeight = dp(120)
            setBackgroundResource(R.drawable.atelier_home_header_background)
            setPadding(dp(26), dp(28), dp(26), dp(16))
        }
        root.addView(
            header,
            LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT,
            ),
        )

        header.addView(TextView(activity).apply {
            text = "‹"
            gravity = Gravity.CENTER
            textSize = 34f
            setTypeface(typeface, Typeface.BOLD)
            setTextColor(ContextCompat.getColor(activity, android.R.color.white))
            setBackgroundResource(R.drawable.atelier_mode_back_button)
            setOnClickListener { onBack() }
        }, LinearLayout.LayoutParams(dp(40), dp(40)).apply { rightMargin = dp(14) })

        val titles = LinearLayout(activity).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_VERTICAL
        }
        header.addView(titles, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        addText("Scanner un QR", titles, 18f, true).apply {
            setPadding(0, 0, 0, 0)
            setTextColor(ContextCompat.getColor(activity, android.R.color.white))
        }
        addText("CHOISIR LE MODE", titles, 10f, true).apply {
            letterSpacing = 0.18f
            setPadding(0, dp(2), 0, 0)
            setTextColor(ContextCompat.getColor(activity, R.color.apsys_gold_light))
        }

        if (BuildConfig.OFFLINE_DEMO) {
            header.addView(TextView(activity).apply {
                text = "• DÉMO"
                gravity = Gravity.CENTER
                textSize = 10f
                setTypeface(typeface, Typeface.BOLD)
                setTextColor(ContextCompat.getColor(activity, R.color.apsys_gold_light))
                setBackgroundResource(R.drawable.atelier_demo_badge)
            }, LinearLayout.LayoutParams(dp(58), dp(26)))
        }
    }

    private fun addModeCard(
        parent: LinearLayout,
        icon: String,
        eyebrow: String,
        title: String,
        description: String,
        iconBackground: Int,
        onClick: () -> Unit,
    ) {
        val card = LinearLayout(activity).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            isClickable = true
            isFocusable = true
            minimumHeight = dp(150)
            setPadding(dp(20), dp(18), dp(18), dp(18))
            setBackgroundResource(R.drawable.atelier_mode_card_background)
            setOnClickListener { onClick() }
        }
        parent.addView(
            card,
            LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT,
            ).apply { bottomMargin = dp(16) },
        )

        card.addView(TextView(activity).apply {
            text = icon
            gravity = Gravity.CENTER
            textSize = 22f
            setTypeface(typeface, Typeface.BOLD)
            setTextColor(ContextCompat.getColor(activity, R.color.apsys_orange))
            setBackgroundResource(iconBackground)
        }, LinearLayout.LayoutParams(dp(54), dp(54)).apply { rightMargin = dp(14) })

        val texts = LinearLayout(activity).apply { orientation = LinearLayout.VERTICAL }
        card.addView(texts, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        addText(eyebrow, texts, 10f, true).apply {
            letterSpacing = 0.16f
            setPadding(0, 0, 0, dp(2))
            setTextColor(ContextCompat.getColor(activity, R.color.apsys_orange))
        }
        addText(title, texts, 19f, true).apply {
            setPadding(0, 0, 0, dp(10))
            setTextColor(ContextCompat.getColor(activity, R.color.apsys_text))
        }
        addText(description, texts, 13f, false).apply {
            setPadding(0, 0, 0, 0)
            setLineSpacing(0f, 1.18f)
            setTextColor(ContextCompat.getColor(activity, R.color.apsys_muted))
        }

        card.addView(TextView(activity).apply {
            text = "›"
            gravity = Gravity.CENTER
            textSize = 30f
            setTypeface(typeface, Typeface.BOLD)
            setTextColor(ContextCompat.getColor(activity, R.color.apsys_muted))
            alpha = 0.42f
        }, LinearLayout.LayoutParams(dp(22), ViewGroup.LayoutParams.MATCH_PARENT))
    }
}
