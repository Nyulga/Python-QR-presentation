package com.apsystech.qrscanner.ui

import android.graphics.Typeface
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import com.apsystech.qrscanner.MobileDashboardResponse
import com.apsystech.qrscanner.R

/**
 * Construit l'écran d'accueil « Atelier » (bandeau focus du jour, carte de scan, grille
 * de statistiques « vue rapide »).
 *
 * Rôle : sortir de `MainActivity` le rendu, purement visuel, de l'accueil atelier, à
 * comportement strictement identique.
 * Couche : présentation (front mobile).
 *
 * Dépendances injectées (pour rester découplé de l'`Activity`) :
 * - [activity] : contexte Android nécessaire à la création des vues et aux couleurs ;
 * - [dp] : conversion dp → pixels (primitive de l'`Activity`) ;
 * - [addText] : primitive d'ajout de libellé (texte, parent, taille, gras) → `TextView` ;
 * - [onScanClick] : action déclenchée par la carte « Scanner un QR ».
 *
 * Effets de bord : uniquement l'ajout de vues au conteneur fourni ; aucun appel réseau.
 */
class AtelierHomeRenderer(
    private val activity: AppCompatActivity,
    private val dp: (Int) -> Int,
    private val addText: (String, LinearLayout, Float, Boolean) -> TextView,
    private val onScanClick: () -> Unit,
) {
    /** Rendu complet de l'accueil dans [root], alimenté par le tableau de bord [response]. */
    fun render(root: LinearLayout, response: MobileDashboardResponse) {
        addHeader(root)

        val body = LinearLayout(activity).apply {
            orientation = LinearLayout.VERTICAL
            minimumHeight = activity.resources.displayMetrics.heightPixels - dp(190)
            setBackgroundColor(ContextCompat.getColor(activity, R.color.apsys_background))
            setPadding(dp(12), dp(18), dp(12), dp(116))
        }
        root.addView(
            body,
            LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT,
            ),
        )

        addScanCard(body)
        addSectionLabel("VUE RAPIDE", body)
        addStatGrid(
            body,
            listOf(
                HomeStatItem("Non affectés", stat(response.stats, "non_affecte"), R.drawable.atelier_stat_badge_gold, R.drawable.ic_home_box, R.color.apsys_orange),
                HomeStatItem("En stock", stat(response.stats, "stock"), R.drawable.atelier_stat_badge_green, R.drawable.ic_home_layers, R.color.apsys_green),
                HomeStatItem("Contrôles OK", stat(response.qualityStats, "ok"), R.drawable.atelier_stat_badge_green, R.drawable.ic_home_check, R.color.apsys_green),
                HomeStatItem("QC à traiter", stat(response.qualityStats, "a_traiter"), R.drawable.atelier_stat_badge_red, R.drawable.ic_home_alert, android.R.color.holo_red_dark),
            ),
        )
    }

    /** Lecture nulle-sûre d'une statistique (0 si absente). */
    private fun stat(stats: Map<String, Int>?, key: String): Int = stats?.get(key) ?: 0

    private fun addHeader(root: LinearLayout) {
        val header = LinearLayout(activity).apply {
            orientation = LinearLayout.VERTICAL
            minimumHeight = dp(198)
            setBackgroundResource(R.drawable.atelier_home_header_background)
            setPadding(dp(16), dp(24), dp(16), dp(22))
        }
        root.addView(
            header,
            LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT,
            ),
        )

        val brandRow = LinearLayout(activity).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
        }
        header.addView(brandRow, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(44)))

        brandRow.addView(TextView(activity).apply {
            text = "innled"
            textSize = 21f
            setTypeface(typeface, Typeface.BOLD)
            setTextColor(ContextCompat.getColor(activity, android.R.color.white))
        })
        brandRow.addView(TextView(activity).apply {
            text = "QR"
            textSize = 9f
            setTypeface(typeface, Typeface.BOLD)
            setTextColor(ContextCompat.getColor(activity, R.color.apsys_gold_light))
            setPadding(dp(8), dp(2), 0, 0)
        })
        brandRow.addView(View(activity), LinearLayout.LayoutParams(0, 1, 1f))
        brandRow.addView(TextView(activity).apply {
            text = "◔"
            gravity = Gravity.CENTER
            textSize = 19f
            setTextColor(ContextCompat.getColor(activity, R.color.apsys_gold_light))
            setBackgroundResource(R.drawable.atelier_moon_badge)
        }, LinearLayout.LayoutParams(dp(42), dp(42)))

        addText("FOCUS DU JOUR", header, 11f, true).apply {
            letterSpacing = 0.18f
            setPadding(0, dp(14), 0, dp(3))
            setTextColor(ContextCompat.getColor(activity, R.color.apsys_gold_light))
        }
        addText("Pensez à renseigner les contrôles\nqualité !", header, 21f, true).apply {
            setLineSpacing(0f, 1.05f)
            setTextColor(ContextCompat.getColor(activity, android.R.color.white))
        }
    }

    private fun addScanCard(parent: LinearLayout) {
        val card = LinearLayout(activity).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            isClickable = true
            isFocusable = true
            minimumHeight = dp(82)
            setPadding(dp(18), dp(14), dp(18), dp(14))
            setBackgroundResource(R.drawable.atelier_home_scan_background)
            setOnClickListener { onScanClick() }
        }
        parent.addView(
            card,
            LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT,
            ).apply { bottomMargin = dp(20) },
        )

        card.addView(TextView(activity).apply {
            text = "▣"
            gravity = Gravity.CENTER
            textSize = 20f
            setTypeface(typeface, Typeface.BOLD)
            setTextColor(ContextCompat.getColor(activity, R.color.apsys_blue))
            setBackgroundResource(R.drawable.atelier_home_icon_badge)
        }, LinearLayout.LayoutParams(dp(52), dp(52)).apply { rightMargin = dp(16) })

        val texts = LinearLayout(activity).apply { orientation = LinearLayout.VERTICAL }
        card.addView(texts, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        addText("Scanner un QR", texts, 17f, true).apply {
            setPadding(0, 0, 0, 0)
            setTextColor(ContextCompat.getColor(activity, R.color.apsys_blue))
        }
        addText("Ouvrir un produit instantanément", texts, 11f, false).apply {
            setPadding(0, 0, 0, 0)
            setTextColor(ContextCompat.getColor(activity, R.color.apsys_blue))
            alpha = 0.72f
        }
    }

    private fun addSectionLabel(title: String, parent: LinearLayout) {
        addText(title, parent, 11f, true).apply {
            letterSpacing = 0.18f
            setPadding(dp(4), 0, 0, dp(8))
            setTextColor(ContextCompat.getColor(activity, R.color.apsys_taupe))
        }
    }

    private fun addStatGrid(parent: LinearLayout, items: List<HomeStatItem>) {
        items.chunked(2).forEachIndexed { rowIndex, rowItems ->
            val row = LinearLayout(activity).apply { orientation = LinearLayout.HORIZONTAL }
            parent.addView(
                row,
                LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT,
                ).apply { if (rowIndex > 0) topMargin = dp(12) },
            )
            rowItems.forEachIndexed { index, item ->
                row.addView(
                    statCell(item),
                    LinearLayout.LayoutParams(0, dp(122), 1f).apply {
                        if (index > 0) leftMargin = dp(14)
                    },
                )
            }
        }
    }

    private fun statCell(item: HomeStatItem): LinearLayout {
        return LinearLayout(activity).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(16), dp(12), dp(14), dp(12))
            setBackgroundResource(R.drawable.atelier_home_stat_card)
            addView(ImageView(activity).apply {
                setImageResource(item.iconRes)
                setColorFilter(ContextCompat.getColor(activity, item.iconColorRes))
                setBackgroundResource(item.badgeBackgroundRes)
                scaleType = ImageView.ScaleType.CENTER
                setPadding(dp(8), dp(8), dp(8), dp(8))
            }, LinearLayout.LayoutParams(dp(38), dp(38)).apply { bottomMargin = dp(8) })
            addView(TextView(activity).apply {
                text = item.value.toString()
                textSize = 27f
                setTypeface(typeface, Typeface.BOLD)
                setTextColor(ContextCompat.getColor(activity, R.color.apsys_text))
            })
            addView(TextView(activity).apply {
                text = item.label
                textSize = 12f
                setTextColor(ContextCompat.getColor(activity, R.color.apsys_text))
                alpha = 0.78f
            })
        }
    }
}
