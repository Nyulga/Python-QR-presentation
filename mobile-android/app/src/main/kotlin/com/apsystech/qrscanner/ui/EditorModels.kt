package com.apsystech.qrscanner.ui

import android.widget.CheckBox
import android.widget.EditText
import android.widget.Spinner
import com.apsystech.qrscanner.QualityRuleDto

/**
 * Modeles d'ecran Android utilises par MainActivity.
 *
 * Ces classes restent volontairement dans un module UI car elles referencent
 * encore des widgets Android. Les sortir du fichier d'activite reduit le bruit
 * sans pretendre les rendre independantes de la plateforme.
 */
data class HomeStatItem(
  val label: String,
  val value: Int,
  val badgeBackgroundRes: Int,
  val iconRes: Int,
  val iconColorRes: Int
)

data class QualityEditor(
  val serial: String,
  val checkEditors: List<QualityCheckEditor>,
  val commentInput: EditText,
  val moveToStockInput: CheckBox,
  val options: List<Pair<String, String>>,
  val qualityStep: Int
)

data class QualityCheckEditor(
  val rule: QualityRuleDto,
  val spinner: Spinner
)

data class ProductAssignmentEditor(
  val productSpinner: Spinner,
  val referenceSelector: ReferenceSelector
)

data class ManufacturingFinishEditor(
  val serial: String,
  val selectedInput: CheckBox,
  val dateInput: EditText,
  val orderInput: EditText,
  val customEditors: List<CustomFieldEditor>
)

data class ManufacturingStockEditor(
  val serial: String,
  val selectedInput: CheckBox,
  val customEditors: List<CustomFieldEditor>
)

data class SystemFieldEditor(
  val key: String,
  val input: EditText? = null,
  val spinner: Spinner? = null
)

data class CustomFieldEditor(
  val fieldId: Int,
  val input: EditText? = null,
  val spinner: Spinner? = null
)
