package com.apsystech.qrscanner

import com.google.gson.annotations.SerializedName
import okhttp3.MultipartBody
import okhttp3.RequestBody
import okhttp3.ResponseBody
import retrofit2.Response
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.Multipart
import retrofit2.http.POST
import retrofit2.http.Part
import retrofit2.http.Path
import retrofit2.http.Query
import retrofit2.http.Streaming

interface ApsysApi {
  @POST("api/mobile/login")
  suspend fun login(@Body request: LoginRequest): Response<ResponseBody>

  @GET("api/mobile/me")
  suspend fun me(): ResponseBody

  @POST("api/mobile/logout")
  suspend fun logout(): ResponseBody

  @GET("api/mobile/scan/check")
  suspend fun checkScan(@Query("sn") serial: String): Response<ResponseBody>

  @GET("api/mobile/resolve-token")
  suspend fun resolveToken(@Query("token") token: String): Response<ResponseBody>

  @POST("api/mobile/scan/save")
  suspend fun saveScan(@Body request: SaveScanRequest): Response<ResponseBody>

  @GET("api/mobile/dashboard")
  suspend fun dashboard(@Query("sn") serial: String = ""): Response<ResponseBody>

  @POST("api/mobile/product/save")
  suspend fun saveProduct(@Body request: SaveProductRequest): Response<ResponseBody>

  @GET("api/mobile/products")
  suspend fun products(): Response<ResponseBody>

  @POST("api/mobile/product/trash")
  suspend fun trashProduct(@Body request: ProductTrashRequest): Response<ResponseBody>

  @GET("api/mobile/product/history")
  suspend fun productHistory(@Query("sn") serial: String): Response<ResponseBody>

  @GET("api/mobile/manufacturing")
  suspend fun manufacturing(@Query("sns") serials: String = ""): Response<ResponseBody>

  @POST("api/mobile/manufacturing/save")
  suspend fun saveManufacturing(@Body request: ManufacturingSaveRequest): Response<ResponseBody>

  @POST("api/mobile/manufacturing/stock")
  suspend fun stockManufacturing(@Body request: ManufacturingStockRequest): Response<ResponseBody>

  // v2.53.0 : creer un bundle en fin de fabrication (met en stock, n'expedie pas).
  @POST("api/mobile/manufacturing/bundle")
  suspend fun bundleManufacturing(@Body request: ManufacturingBundleRequest): Response<ResponseBody>

  @GET("api/mobile/logistique/context")
  suspend fun logisticsContext(@Query("sns") serials: String = ""): Response<ResponseBody>

  @GET("api/mobile/quality")
  suspend fun quality(
    @Query("sn") serial: String = "",
    @Query("sns") serials: String = ""
  ): Response<ResponseBody>

  @POST("api/mobile/quality/save")
  suspend fun saveQuality(@Body request: QualitySaveRequest): Response<ResponseBody>

  // v0.9.63 (backend v2.61.0) : procédure QC en PDF (binaire), lecture seule.
  @Streaming
  @GET("api/mobile/quality/procedure/{ruleId}.pdf")
  suspend fun qualityProcedurePdf(@Path("ruleId") ruleId: Int): Response<ResponseBody>

  @GET("api/mobile/serials/generate")
  suspend fun serialGenerateConfig(
    @Query("prefixe") prefix: String = "",
    @Query("largeur") width: Int = 7
  ): Response<ResponseBody>

  @POST("api/mobile/serials/generate")
  suspend fun generateSerials(@Body request: GenerateSerialsRequest): Response<ResponseBody>

  @GET("api/mobile/serials/manage")
  suspend fun serialsManage(): Response<ResponseBody>

  @POST("api/mobile/serials/action")
  suspend fun serialsAction(@Body request: SerialActionRequest): Response<ResponseBody>

  @GET("api/mobile/serials/export")
  suspend fun exportSerials(
    @Query("trash") trash: String = "0",
    @Query("unassigned") unassigned: String = "0"
  ): Response<ResponseBody>

  @GET("api/mobile/serials/export-last")
  suspend fun exportLastGeneration(): Response<ResponseBody>

  @GET("api/mobile/users")
  suspend fun users(): Response<ResponseBody>

  @POST("api/mobile/users/save")
  suspend fun saveUser(@Body request: UserSaveRequest): Response<ResponseBody>

  @POST("api/mobile/password")
  suspend fun updatePassword(@Body request: PasswordUpdateRequest): Response<ResponseBody>

  @POST("api/mobile/bundle/create")
  suspend fun createBundle(@Body request: BundleCreateRequest): Response<ResponseBody>

  @POST("api/mobile/ship")
  suspend fun shipProducts(@Body request: ShipRequest): Response<ResponseBody>

  @GET("api/mobile/bundle/list")
  suspend fun listBundles(): Response<ResponseBody>

  // Mission #9 : photos d'emballage attachees a un bon de livraison (tracabilite INTERNE).
  // Upload multipart d'une photo (JPEG/PNG/WEBP/HEIC, <= 8 Mo) sur le BL {serial}.
  @Multipart
  @POST("api/mobile/delivery-note/{serial}/photo")
  suspend fun uploadDeliveryNotePhoto(
    @Path("serial") serial: String,
    @Part photo: MultipartBody.Part,
    @Part("csrf_token") csrfToken: RequestBody
  ): Response<ResponseBody>

  // Liste des photos deja attachees au BL (pour afficher le compteur / les vignettes).
  @GET("api/mobile/delivery-note/{serial}/photos")
  suspend fun listDeliveryNotePhotos(@Path("serial") serial: String): Response<ResponseBody>

}

data class LoginRequest(
  val username: String,
  val password: String
)

data class SessionResponse(
  val user: UserDto,
  @SerializedName("csrf_token") val csrfToken: String,
  val categories: List<String>,
  @SerializedName("product_families") val productFamilies: List<ProductFamilyDto>? = null,
  @SerializedName("product_categories") val productCategories: List<ProductCategoryDto>? = null,
  // M20 : catalogue des references pour la cascade (map clef string sous_ensemble_id).
  val references: List<MobileReferenceDto>? = null,
  @SerializedName("reference_tree") val referenceTree: Map<String, List<MobileReferenceDto>>? = null,
  val statuses: List<String>,
  @SerializedName("system_field_options") val systemFieldOptions: Map<String, List<String>>? = null,
  @SerializedName("site_url") val siteUrl: String?
)

data class UserDto(
  val username: String,
  val role: String
)

data class LogoutResponse(
  @SerializedName("logged_out") val loggedOut: Boolean = false
)

data class ApiErrorResponse(
  val error: String? = null,
  val detail: String? = null
)

data class ProductDto(
  val id: Int? = null,
  val serial: String? = null,
  @SerializedName("product_family") val productFamily: String? = null,
  @SerializedName("product_family_id") val productFamilyId: Int? = null,
  @SerializedName("sous_ensemble_id") val sousEnsembleId: Int? = null,
  val produit: String? = null,
  val statut: String? = null,
  val emplacement: String? = null,
  val client: String? = null,
  @SerializedName("date_fab") val dateFab: String? = null,
  @SerializedName("ordre_fabrication") val ordreFabrication: String? = null,
  val commentaire: String? = null,
  val url: String? = null,
  @SerializedName("updated_by") val updatedBy: String? = null,
  @SerializedName("created_by_username") val createdByUsername: String? = null,
  @SerializedName("updated_by_username") val updatedByUsername: String? = null,
  @SerializedName("created_at") val createdAt: String? = null,
  @SerializedName("updated_at") val updatedAt: String? = null,
  @SerializedName("deleted_at") val deletedAt: String? = null,
  // M20 : reference du produit (null si non affecte ou backend sans References).
  @SerializedName("reference_id") val referenceId: Int? = null,
  @SerializedName("reference_code") val referenceCode: String? = null,
  @SerializedName("reference_designation") val referenceDesignation: String? = null
)

data class ResolveTokenResponse(
  val serial: String? = null,
  @SerializedName("csrf_token") val csrfToken: String? = null
)

data class ScanCheckResponse(
  val status: String? = null,
  val message: String? = null,
  val serial: String? = null,
  val product: ProductDto? = null,
  val user: String? = null,
  @SerializedName("next_action") val nextAction: String? = null,
  @SerializedName("needs_product_type") val needsProductType: Boolean = false,
  @SerializedName("needs_quality_control") val needsQualityControl: Boolean = false,
  @SerializedName("needs_manufacturing_sheet") val needsManufacturingSheet: Boolean = false,
  @SerializedName("ready_for_stock") val readyForStock: Boolean = false,
  @SerializedName("non_conforming") val nonConforming: Boolean = false,
  @SerializedName("manufacturing_sheet_status") val manufacturingSheetStatus: String? = null,
  @SerializedName("finished_manufacturing_status") val finishedManufacturingStatus: String? = null,
  @SerializedName("stock_status") val stockStatus: String? = null,
  @SerializedName("quality_control") val qualityControl: QualityControlDto? = null,
  @SerializedName("quality_rules") val qualityRules: List<QualityRuleDto>? = null,
  @SerializedName("quality_step") val qualityStep: QualityStepDto? = null,
  @SerializedName("quality_steps") val qualitySteps: List<QualityStepGroupDto>? = null,
  @SerializedName("quality_labels") val qualityLabels: Map<String, String>? = null,
  @SerializedName("warn_quality_overwrite") val warnQualityOverwrite: Boolean = false,
  @SerializedName("warn_quality_reason") val warnQualityReason: String? = null,
  // M20 : reference du produit scanne (racine du payload, toujours presents).
  @SerializedName("reference_id") val referenceId: Int? = null,
  @SerializedName("reference_code") val referenceCode: String? = null,
  @SerializedName("reference_designation") val referenceDesignation: String? = null
)

data class SaveScanRequest(
  @SerializedName("csrf_token") val csrfToken: String,
  val items: List<SaveScanItem>
)

data class SaveScanItem(
  val serial: String,
  val produit: String,
  @SerializedName("sous_ensemble_id") val sousEnsembleId: Int? = null,
  // Alignement : référence choisie à l'affectation (null = le serveur conserve l'ancienne).
  @SerializedName("reference_id") val referenceId: Int? = null,
  val statut: String,
  val client: String = "",
  @SerializedName("date_fab") val dateFab: String = "",
  @SerializedName("ordre_fabrication") val ordreFabrication: String = "",
  val commentaire: String = "",
  @SerializedName("custom_fields") val customFields: Map<String, String> = emptyMap()
)

data class SaveScanResponse(
  val saved: Int = 0,
  val results: List<SaveResult> = emptyList(),
  @SerializedName("csrf_token") val csrfToken: String? = null
)

data class SaveResult(
  val status: String? = null,
  val serial: String? = null,
  val message: String? = null,
  val product: ProductDto? = null
)

data class SaveProductRequest(
  @SerializedName("csrf_token") val csrfToken: String,
  val serial: String,
  val produit: String = "",
  @SerializedName("produit_select") val produitSelect: String = "",
  @SerializedName("produit_new") val produitNew: String = "",
  @SerializedName("product_family_id") val productFamilyId: Int? = null,
  @SerializedName("sous_ensemble_id") val sousEnsembleId: Int? = null,
  val statut: String = "",
  val emplacement: String = "",
  val client: String = "",
  @SerializedName("date_fab") val dateFab: String = "",
  @SerializedName("ordre_fabrication") val ordreFabrication: String = "",
  val commentaire: String = "",
  @SerializedName("custom_fields") val customFields: Map<String, String> = emptyMap(),
  // M20 : reference choisie a l'affectation (facultatif ; le serveur conserve
  // l'ancienne valeur si absent — point c "obligatoire" differe par le PO).
  @SerializedName("reference_id") val referenceId: Int? = null
)

data class ProductTrashRequest(
  @SerializedName("csrf_token") val csrfToken: String,
  val serial: String
)

data class BundleCreateRequest(
  @SerializedName("csrf_token") val csrfToken: String,
  val serials: List<String>,
  @SerializedName("order_number") val orderNumber: String = "",
  @SerializedName("system_fields") val systemFields: Map<String, String> = emptyMap(),
  @SerializedName("custom_fields") val customFields: Map<String, String> = emptyMap(),
  val items: List<MobileLogisticsItem> = emptyList()
)

data class ShipRequest(
  @SerializedName("csrf_token") val csrfToken: String,
  val serials: List<String> = emptyList(),
  // v2.53.0 : bon de livraison = produits libres ET/OU bundles entiers.
  @SerializedName("bundle_serials") val bundleSerials: List<String> = emptyList(),
  @SerializedName("order_number") val orderNumber: String = "",
  @SerializedName("system_fields") val systemFields: Map<String, String> = emptyMap(),
  @SerializedName("custom_fields") val customFields: Map<String, String> = emptyMap(),
  val items: List<MobileLogisticsItem> = emptyList()
)

data class MobileLogisticsItem(
  val serial: String,
  @SerializedName("custom_fields") val customFields: Map<String, String> = emptyMap()
)

data class BundleCreateResponse(
  val status: String = "",
  val serial: String = "",
  val count: Int = 0,
  val shipped: Int = 0,
  @SerializedName("public_url") val publicUrl: String = "",
  val message: String? = null,
  @SerializedName("csrf_token") val csrfToken: String? = null
)

data class ShipResponse(
  val status: String = "",
  val shipped: Int = 0,
  val message: String? = null,
  @SerializedName("order_number") val orderNumber: String? = null,
  // v2.53.0 : bon de livraison persiste (BLxxxxxx) + bundles expedies.
  @SerializedName("delivery_note_serial") val deliveryNoteSerial: String? = null,
  val bundles: List<String>? = null,
  @SerializedName("csrf_token") val csrfToken: String? = null
)

// Mission #9 : reponse a l'upload d'une photo d'emballage.
// ok:false + error quand la photo est refusee (format, taille, quota, BL inconnu).
data class DeliveryNotePhotoUploadResponse(
  val ok: Boolean = false,
  val message: String? = null,
  val error: String? = null,
  @SerializedName("photo_id") val photoId: Int? = null,
  val count: Int = 0
)

// Mission #9 : liste des photos d'un bon de livraison.
data class DeliveryNotePhotosResponse(
  val ok: Boolean = false,
  @SerializedName("delivery_note") val deliveryNote: String? = null,
  val count: Int = 0,
  val photos: List<DeliveryNotePhotoDto> = emptyList()
)

data class DeliveryNotePhotoDto(
  val id: Int = 0,
  @SerializedName("content_type") val contentType: String? = null,
  @SerializedName("uploaded_by") val uploadedBy: String? = null,
  // Chemin du binaire cote intranet (acces authentifie), utile pour une vignette.
  val url: String? = null
)

data class ManufacturingSaveRequest(
  @SerializedName("csrf_token") val csrfToken: String,
  val items: List<ManufacturingSaveItem>
)

data class ManufacturingSaveItem(
  val serial: String,
  @SerializedName("date_fab") val dateFab: String,
  @SerializedName("ordre_fabrication") val ordreFabrication: String,
  @SerializedName("custom_fields") val customFields: Map<String, String> = emptyMap()
)

data class ManufacturingStockRequest(
  @SerializedName("csrf_token") val csrfToken: String,
  val items: List<ManufacturingStockItem>
)

data class ManufacturingStockItem(
  val serial: String,
  @SerializedName("custom_fields") val customFields: Map<String, String> = emptyMap()
)

// v2.53.0 : creation d'un bundle en fin de fabrication (regroupe + met en stock,
// N'EXPEDIE PAS). items = serial + champs logistique eventuels.
data class ManufacturingBundleRequest(
  @SerializedName("csrf_token") val csrfToken: String,
  val label: String = "",
  val items: List<MobileLogisticsItem> = emptyList()
)

data class QualitySaveRequest(
  @SerializedName("csrf_token") val csrfToken: String,
  val items: List<QualitySaveItem>
)

data class QualitySaveItem(
  val serial: String,
  val produit: String = "",
  @SerializedName("sous_ensemble_id") val sousEnsembleId: Int? = null,
  val resultat: String,
  @SerializedName("controle_visuel") val controleVisuel: String,
  @SerializedName("controle_fonctionnel") val controleFonctionnel: String,
  @SerializedName("controle_etiquette") val controleEtiquette: String,
  val commentaire: String = "",
  val checks: List<QualityCheckValueDto> = emptyList(),
  @SerializedName("quality_step") val qualityStep: Int = 1,
  @SerializedName("move_to_stock") val moveToStock: Boolean = false
)

data class GenerateSerialsRequest(
  @SerializedName("csrf_token") val csrfToken: String,
  val prefixe: String,
  val separateur: String,
  @SerializedName("numero_depart") val numeroDepart: String,
  val quantite: Int
)

data class SerialActionRequest(
  @SerializedName("csrf_token") val csrfToken: String,
  val action: String,
  val serial: String = "",
  @SerializedName("delete_prefixe") val deletePrefixe: String = "",
  @SerializedName("delete_categorie") val deleteCategorie: String = "",
  @SerializedName("plage_prefixe") val plagePrefixe: String = "",
  @SerializedName("plage_debut") val plageDebut: String = "",
  @SerializedName("plage_fin") val plageFin: String = ""
)

data class UserSaveRequest(
  @SerializedName("csrf_token") val csrfToken: String,
  val username: String,
  val password: String,
  val role: String
)

data class PasswordUpdateRequest(
  @SerializedName("csrf_token") val csrfToken: String,
  @SerializedName("current_password") val currentPassword: String,
  @SerializedName("new_password") val newPassword: String,
  @SerializedName("confirm_password") val confirmPassword: String
)

data class QualityControlDto(
  val serial: String? = null,
  val resultat: String? = null,
  @SerializedName("controle_visuel") val controleVisuel: String? = null,
  @SerializedName("controle_fonctionnel") val controleFonctionnel: String? = null,
  @SerializedName("controle_etiquette") val controleEtiquette: String? = null,
  val checks: List<QualityCheckValueDto>? = null,
  val commentaire: String? = null,
  @SerializedName("updated_by") val updatedBy: String? = null,
  @SerializedName("current_step") val currentStep: Int? = null,
  @SerializedName("total_steps") val totalSteps: Int? = null,
  @SerializedName("completed_steps") val completedSteps: Int? = null,
  @SerializedName("created_at") val createdAt: String? = null,
  @SerializedName("updated_at") val updatedAt: String? = null
)

data class QualityRuleDto(
  val id: Int? = null,
  @SerializedName("product_name") val productName: String? = null,
  val label: String? = null,
  @SerializedName("step_order") val stepOrder: Int? = null,
  @SerializedName("step_name") val stepName: String? = null,
  @SerializedName("is_blocking") val isBlocking: Boolean = true,
  @SerializedName("sort_order") val sortOrder: Int? = null,
  @SerializedName("is_default") val isDefault: Boolean = false,
  // v0.9.63 (backend v2.61.0) : aide + procédure PDF par contrôle QC (lecture seule côté mobile).
  @SerializedName("help_text") val helpText: String? = null,
  @SerializedName("has_procedure_pdf") val hasProcedurePdf: Boolean = false,
  @SerializedName("procedure_pdf_filename") val procedurePdfFilename: String? = null
)

data class QualityCheckValueDto(
  @SerializedName("rule_id") val ruleId: String = "",
  val label: String = "",
  @SerializedName("step_order") val stepOrder: Int? = null,
  @SerializedName("step_name") val stepName: String? = null,
  @SerializedName("is_blocking") val isBlocking: Boolean = true,
  val value: String = "en_attente"
)

data class QualityStepDto(
  val current: Int? = null,
  val name: String? = null,
  val completed: Int? = null,
  val total: Int? = null
)

data class QualityStepGroupDto(
  @SerializedName("step_order") val stepOrder: Int? = null,
  @SerializedName("step_name") val stepName: String? = null,
  val rules: List<QualityRuleDto>? = null
)

data class QualityPlanDto(
  @SerializedName("current_step") val currentStep: Int? = null,
  @SerializedName("current_step_name") val currentStepName: String? = null,
  @SerializedName("current_rules") val currentRules: List<QualityRuleDto>? = null,
  @SerializedName("completed_steps") val completedSteps: Int? = null,
  @SerializedName("total_steps") val totalSteps: Int? = null,
  @SerializedName("all_ok") val allOk: Boolean = false,
  @SerializedName("has_failed") val hasFailed: Boolean = false
)

data class ProductLogDto(
  val id: Int? = null,
  val serial: String? = null,
  val username: String? = null,
  val role: String? = null,
  val action: String? = null,
  @SerializedName("ancienne_valeur") val ancienneValeur: String? = null,
  @SerializedName("nouvelle_valeur") val nouvelleValeur: String? = null,
  @SerializedName("created_at") val createdAt: String? = null
)

data class ProductFamilyDto(
  val id: Int,
  val name: String
)

data class ProductCategoryDto(
  val id: Int,
  val nom: String,
  @SerializedName("family_id") val familyId: Int? = null,
  @SerializedName("family_name") val familyName: String? = null
)

// M20 : reference (3e niveau catalogue Famille -> Sous-ensemble -> Reference).
// Objet expose par le backend (references / reference_tree). L'operateur ne cree
// jamais de reference ; designation en lecture seule.
data class MobileReferenceDto(
  val id: Int = 0,
  @SerializedName("sous_ensemble_id") val sousEnsembleId: Int = 0,
  @SerializedName("family_id") val familyId: Int? = null,
  val code: String = "",
  val designation: String = "",
  @SerializedName("is_active") val isActive: Boolean = true
)

data class MobileDashboardResponse(
  @SerializedName("csrf_token") val csrfToken: String? = null,
  @SerializedName("is_admin") val isAdmin: Boolean = false,
  @SerializedName("is_superadmin") val isSuperadmin: Boolean = false,
  val categories: List<String>? = null,
  @SerializedName("product_families") val productFamilies: List<ProductFamilyDto>? = null,
  @SerializedName("product_categories") val productCategories: List<ProductCategoryDto>? = null,
  // M20 : catalogue des references pour la cascade d'affectation.
  val references: List<MobileReferenceDto>? = null,
  @SerializedName("reference_tree") val referenceTree: Map<String, List<MobileReferenceDto>>? = null,
  @SerializedName("all_categories") val allCategories: List<String>? = null,
  @SerializedName("operator_categories") val operatorCategories: List<String>? = null,
  val statuses: List<String>? = null,
  @SerializedName("system_field_options") val systemFieldOptions: Map<String, List<String>>? = null,
  @SerializedName("unassigned_product") val unassignedProduct: String? = null,
  val message: String? = null,
  val stats: Map<String, Int>? = null,
  @SerializedName("quality_stats") val qualityStats: Map<String, Int>? = null,
  @SerializedName("quality_alerts") val qualityAlerts: List<ProductDto>? = null,
  @SerializedName("quality_by_serial") val qualityBySerial: Map<String, QualityControlDto>? = null,
  @SerializedName("serial_recherche") val serialRecherche: String? = null,
  val product: ProductDto? = null,
  @SerializedName("quality_control") val qualityControl: QualityControlDto? = null,
  @SerializedName("product_logs") val productLogs: List<ProductLogDto>? = null,
  @SerializedName("quality_labels") val qualityLabels: Map<String, String>? = null,
  @SerializedName("quality_ok") val qualityOk: String? = null,
  @SerializedName("stock_status") val stockStatus: String? = null,
  @SerializedName("finished_manufacturing_status") val finishedManufacturingStatus: String? = null,
  @SerializedName("manufacturing_sheet_status") val manufacturingSheetStatus: String? = null,
  @SerializedName("quality_rules_by_product") val qualityRulesByProduct: Map<String, List<QualityRuleDto>>? = null,
  @SerializedName("quality_plan") val qualityPlan: QualityPlanDto? = null,
  @SerializedName("custom_fields") val customFields: List<CustomFieldDto>? = null,
  @SerializedName("custom_values") val customValues: Map<String, String>? = null
)

data class CustomFieldDto(
  val id: Int,
  val label: String? = null,
  @SerializedName("field_type") val fieldType: String? = null,
  @SerializedName("entry_stage") val entryStage: String? = null,
  val options: List<String>? = null
)

data class SystemFieldDto(
  val key: String,
  val label: String? = null,
  val options: List<String>? = null
)

data class MobileProductsResponse(
  @SerializedName("csrf_token") val csrfToken: String? = null,
  @SerializedName("is_admin") val isAdmin: Boolean = false,
  @SerializedName("product_families") val productFamilies: List<ProductFamilyDto>? = null,
  @SerializedName("product_categories") val productCategories: List<ProductCategoryDto>? = null,
  val message: String? = null,
  val products: List<ProductDto>? = null,
  val stats: Map<String, Int>? = null
)

data class MobileManufacturingResponse(
  @SerializedName("csrf_token") val csrfToken: String? = null,
  val message: String? = null,
  val errors: List<String>? = null,
  @SerializedName("pending_products") val pendingProducts: List<ProductDto>? = null,
  @SerializedName("ready_stock_products") val readyStockProducts: List<ProductDto>? = null,
  @SerializedName("production_fields") val productionFields: List<CustomFieldDto>? = null,
  @SerializedName("logistique_fields") val logistiqueFields: List<CustomFieldDto>? = null,
  @SerializedName("specific_production_fields_by_serial") val specificProductionFieldsBySerial: Map<String, List<CustomFieldDto>>? = null,
  @SerializedName("specific_logistique_fields_by_serial") val specificLogistiqueFieldsBySerial: Map<String, List<CustomFieldDto>>? = null,
  @SerializedName("custom_values") val customValues: Map<String, Map<String, String>>? = null,
  @SerializedName("finished_manufacturing_status") val finishedManufacturingStatus: String? = null,
  @SerializedName("stock_status") val stockStatus: String? = null,
  // v2.53.0 : renvoye par /manufacturing/bundle apres creation d'un bundle en fin de fab.
  @SerializedName("bundle_serial") val bundleSerial: String? = null
)

data class MobileLogisticsContextResponse(
  @SerializedName("csrf_token") val csrfToken: String? = null,
  val products: List<ProductDto>? = null,
  @SerializedName("logistique_fields") val logistiqueFields: List<CustomFieldDto>? = null,
  @SerializedName("specific_logistique_fields_by_serial") val specificLogistiqueFieldsBySerial: Map<String, List<CustomFieldDto>>? = null,
  @SerializedName("logistique_system_fields") val logistiqueSystemFields: List<SystemFieldDto>? = null,
  @SerializedName("custom_values") val customValues: Map<String, Map<String, String>>? = null,
  @SerializedName("system_field_options") val systemFieldOptions: Map<String, List<String>>? = null,
  // v2.53.0 : bundles expediables (selecteur du bon de livraison).
  @SerializedName("stock_bundles") val stockBundles: List<MobileBundleStock>? = null
)

// v2.53.0 : bundle disponible a l'expedition (bon de livraison). count = produits restants.
data class MobileBundleStock(
  val serial: String = "",
  val label: String = "",
  val count: Int = 0
)

data class MobileHistoryResponse(
  @SerializedName("csrf_token") val csrfToken: String? = null,
  val serial: String? = null,
  val product: ProductDto? = null,
  val logs: List<ProductLogDto>? = null
)

data class MobileQualityResponse(
  @SerializedName("csrf_token") val csrfToken: String? = null,
  val message: String? = null,
  val errors: List<String>? = null,
  @SerializedName("attention_serials") val attentionSerials: List<String>? = null,
  @SerializedName("product_families") val productFamilies: List<ProductFamilyDto>? = null,
  @SerializedName("product_categories") val productCategories: List<ProductCategoryDto>? = null,
  val products: List<ProductDto>? = null,
  @SerializedName("quality_by_serial") val qualityBySerial: Map<String, QualityControlDto>? = null,
  @SerializedName("latest_logs") val latestLogs: Map<String, ProductLogDto>? = null,
  @SerializedName("quality_labels") val qualityLabels: Map<String, String>? = null,
  @SerializedName("quality_pending") val qualityPending: String? = null,
  @SerializedName("quality_ok") val qualityOk: String? = null,
  @SerializedName("stock_status") val stockStatus: String? = null,
  @SerializedName("quality_rules_by_product") val qualityRulesByProduct: Map<String, List<QualityRuleDto>>? = null,
  @SerializedName("quality_plan_by_serial") val qualityPlanBySerial: Map<String, QualityPlanDto>? = null
)

data class MobileGenerateConfigResponse(
  @SerializedName("csrf_token") val csrfToken: String? = null,
  val prefix: String? = null,
  val separator: String? = null,
  val width: Int = 7,
  @SerializedName("next_number_raw") val nextNumberRaw: String? = null,
  @SerializedName("next_serial_preview") val nextSerialPreview: String? = null,
  @SerializedName("default_quantity") val defaultQuantity: Int = 189,
  @SerializedName("quantity_placeholder") val quantityPlaceholder: Int = 189,
  @SerializedName("last_generation_id") val lastGenerationId: Int? = null,
  @SerializedName("last_count") val lastCount: Int = 0,
  @SerializedName("total_actifs") val totalActifs: Int = 0,
  @SerializedName("total_corbeille") val totalCorbeille: Int = 0
)

data class MobileGenerateResponse(
  @SerializedName("csrf_token") val csrfToken: String? = null,
  val message: String? = null,
  val errors: List<String>? = null,
  val result: List<ProductDto>? = null,
  @SerializedName("generation_id") val generationId: Int? = null
)

data class MobileManageResponse(
  @SerializedName("csrf_token") val csrfToken: String? = null,
  val message: String? = null,
  val categories: List<String>? = null,
  @SerializedName("total_actifs") val totalActifs: Int = 0,
  @SerializedName("total_corbeille") val totalCorbeille: Int = 0,
  @SerializedName("trash_rows") val trashRows: List<ProductDto>? = null
)

data class MobileUsersResponse(
  @SerializedName("csrf_token") val csrfToken: String? = null,
  val message: String? = null,
  val users: List<UserDto>? = null
)

data class MessageResponse(
  @SerializedName("csrf_token") val csrfToken: String? = null,
  val message: String? = null
)

data class CsvExportResponse(
  val filename: String,
  val xls: String? = null,
  val csv: String? = null
)
