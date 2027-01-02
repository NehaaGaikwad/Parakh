export type ApiHealth = { status: "ok" | "ready"; service: string; version?: string };
export type Concern = { kind: "nutrient" | "ingredient"; conditions_label: string; also_linked: string[]; id: string; component: string; level: "high" | "moderate" | "note"; detail: string; daily_percent: number | null; daily_nutrient: string | null; threshold: string | null; effect: string; conditions: string[]; source_label: string; source_url: string };
export type DailyReference = { authority: string; title: string; url: string; notified: string; edition: string; population: string; definition: string; values: Record<string, { amount: number; unit: string }> };
export type HealthSummary = { concerns: Concern[]; not_supplied: string[]; unclassified_reason: string | null; threshold_source: { label: string; url: string }; reference: DailyReference };
export type LabelCheck = { checked_on: string; method: string; photo_url: string; pack_dated: string; confirmed: string[]; differences: string[]; allergen_warning?: string };
export type SizeAmount = { value: number; unit: "g" | "ml" };
export type NutritionIssue = "salt_sodium_conflict" | "implausible_value" | "exceeds_parent_nutrient" | "provider_estimate";
export type DiscoveryProduct = {
  health?: HealthSummary;
  barcode_valid?: boolean;
  additives_listed?: string[];
  label_check?: LabelCheck | null;
  nutrition_unit?: "g" | "ml";
  basis_confirmed?: boolean;
  serving_amount?: SizeAmount | null;
  pack_amount?: SizeAmount | null;
  name: string;
  barcode: string | null;
  brand: string | null;
  source_category: string | null;
  review_state: "not_evaluated";
  catalogue_tier: "bundled_india" | "live_fallback";
  ingredients: string[];
  allergens?: string[];
  image_url?: string | null;
  thumbnail_url?: string | null;
  ingredients_image_url?: string | null;
  nutrition_image_url?: string | null;
  quantity?: string | null;
  serving_size?: string | null;
  additives?: string[];
  aisle?: string | null;
  nutrition: Record<string, number> | null;
  nutrition_observations?: { nutrient_id: string; value: string | null; unit: string | null; basis: "per_100g" | "per_100ml" | "per_serving" | "per_package" | "unknown"; original_field: string | null; original_value?: string | null; original_unit?: string | null; derivation?: string | null; issues?: NutritionIssue[]; source_provider?: string; retrieved_at?: string; review_state?: string }[];
  source: { kind: "catalogue_provider"; provider: "open_food_facts"; provider_product_id: string; locator: string; title: string; retrieved_at: string };
};
export type Aisle = { slug: string; label: string; count: number; image_url: string | null };
export type AisleList = { total: number; with_image: number; uncategorised: number; aisles: Aisle[] };
export type BrowseResponse = { total: number; page: number; page_size: number; results: DiscoveryProduct[]; sort_basis: "g" | "ml"; ranked: number | null; aisle_counts: Record<string, number> };
export type SortKey = "popular" | "relevance" | "name" | "name_desc" | `${"energy" | "protein" | "sugars" | "sodium"}_${"asc" | "desc"}`;
export type BrowseParams = { q?: string; aisle?: string; sort?: SortKey; basis?: "" | "g" | "ml"; page?: number; pageSize?: number };
export type SwapRow = { nutrient: string; label: string; unit: string; selected: number | null; alternative: number | null; verdict: "better" | "similar" | "worse" | "unknown" | "lower" | "higher" };
type SwapBase = {
  id: string; name: string; category: string; why: string; badge: "better" | "fit" | "tradeoffs" | "partial" | "idea";
  comparisons: SwapRow[]; advantages: string[]; tradeoffs: string[]; not_compared: string[]; notes: string[];
  portion: string | null; basis: string | null; allergens: string; verification: string; source: { label: string; url: string } | null;
};
export type ProductSwap = SwapBase & { kind: "product"; product: DiscoveryProduct };
export type ImageCredit = { author: string; license: string; source: string };
export type FoodSwap = SwapBase & { kind: "food"; also: string[]; prep_minutes: number | null; serving: string | null; image: string | null; image_credit: ImageCredit | null };
export type Swap = ProductSwap | FoodSwap;
export type SwapResponse = {
  status: "found" | "none" | "no_concern" | "insufficient" | "unsupported"; message: string | null; role: string | null; basis: string | null;
  concerns: { nutrient: string; label: string; level: string; value: number; unit: string }[];
  confidence: { level: "pack_photo" | "community"; text: string }; avoid: string[]; diet: string | null; occasion: string | null; more: boolean;
  groups: { key: string; title: string; cards: Swap[] }[];
};
export type SwapOptions = { avoid?: string[]; diet?: string; occasion?: string; seen?: string[] };
export type FoodDetail = {
  id: string; name: string; also: string[]; group: string; method: string; prep_minutes: number | null; serving_g: number | null;
  ingredients: { name: string; grams: number; fdc_id: number | null; record: string | null }[];
  per_serving: Record<string, number>; added: { salt: number; sugar: number; oil: number }; diet: string; verification: string;
  allergen_text: string; image: string | null; image_credit: ImageCredit | null; source: { label: string; url: string } | null;
};
export type NewsItem = { title: string; url: string; source: string; published: string; category: string };
export type NewsResponse = { updated_at: string | null; items: NewsItem[] };
export type ProductSearchResponse = { query: string; results: DiscoveryProduct[] };
export type NutritionExtraction = { state: "extracted"; analysis_kind: "extraction_candidate"; engine: string; nutrients: Record<string, { value: number; unit: string | null; raw: string; confidence: number }>; warnings: string[] };
export type IngredientExtraction = { state: "extracted"; analysis_kind: "extraction_candidate"; engine: string; text: string; tokens: string[]; warnings: string[] };
export type PersistedCandidate = { id: string; field_name: string; state: "extracted" | "reviewed" | "corrected"; value: unknown; confidence: number | null };
export type PersistedExtraction = { id: string; status: "succeeded" | "empty" | "failed"; engine: string; mode: string; result: unknown; candidates: PersistedCandidate[] };
export type ExtractionInput = { source: { kind: "label_image"; locator: string }; scan_id?: string; engine: string; mode: string; status: "succeeded" | "empty" | "failed"; result: unknown; candidates: { field_name: string; value: unknown; confidence?: number }[] };

export type ScanImage = { id: string; kind: string; panel: string | null; status: "active" | "deleted"; content_type: string; size_bytes: number; width: number | null; height: number | null; created_at: string | null; retention_expires_at: string | null; deleted_at: string | null; deletion_reason: string | null; deduplicated?: boolean };
export type ScanSummary = { id: string; barcode: string | null; product_id: string | null; created_at: string | null; image_count: number; extraction_runs: { id: string; status: string; engine: string; mode: string; created_at: string | null }[]; images?: ScanImage[] };
export type ProductMark = { kind: "saved" | "history"; barcode: string; snapshot: unknown; updated_at: string | null };
export type DeletionStatus = { id: string; status: "pending" | "in_progress" | "completed" | "failed"; requested_at: string; completed_at: string | null; backup_purge_due_at: string | null; note: string };
export type RetentionPolicy = { status: string; original_images_days: number; derived_images_days: number; temporary_files_hours: number; abandoned_scans_hours: number; audit_events_days: number; ocr_text_and_corrections: string; account_deletion_backup_expiry_days: number };

export type AuthUser = { id: string; email: string; role: "user" | "reviewer" | "admin" };
export type AuthSession = { user: AuthUser; csrf_token: string };

type ApiFailure = { error?: { message?: string; code?: string } };

/** Carries the HTTP status and stable error code so callers can react (e.g. 401 -> sign in). */
export class ApiRequestError extends Error {
  readonly status: number;
  readonly code: string | null;
  constructor(message: string, status: number, code: string | null = null) { super(message); this.name = "ApiRequestError"; this.status = status; this.code = code; }
}

const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS"]);

export class ApiClient {
  private readonly baseUrl: string;
  // Held in memory only. The session itself lives in an HttpOnly cookie that scripts cannot read.
  private csrfToken: string | null = null;
  // Use localhost (not 127.0.0.1) so the web app and API share a site and the session cookie is sent.
  constructor(baseUrl = (import.meta as ImportMeta & { env?: Record<string, string> }).env?.VITE_API_URL ?? "http://localhost:8000") { this.baseUrl = baseUrl; }
  setCsrfToken(token: string | null): void { this.csrfToken = token; }
  /** Credentialed request: always sends the session cookie, and the CSRF token on mutating methods. */
  private privateInit(init: RequestInit = {}): RequestInit {
    const headers: Record<string, string> = { ...((init.headers as Record<string, string> | undefined) ?? {}) };
    if (!SAFE_METHODS.has((init.method ?? "GET").toUpperCase()) && this.csrfToken) headers["X-CSRF-Token"] = this.csrfToken;
    return { ...init, headers, credentials: "include" };
  }
  private async failure(response: Response, fallback: string): Promise<ApiRequestError> {
    const body = await response.json().catch(() => ({})) as ApiFailure;
    return new ApiRequestError(body.error?.message ?? fallback, response.status, body.error?.code ?? null);
  }
  private async upload(path: string, image: File): Promise<Response> {
    const body = new FormData();
    body.append("image", image);
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 180_000);
    try {
      return await fetch(`${this.baseUrl}${path}`, { ...this.privateInit({ method: "POST", headers: { Accept: "application/json" } }), body, signal: controller.signal });
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") throw new Error("Label reading took too long. Try a close, sharp photo of the ingredients or nutrition panel.");
      throw error;
    } finally {
      window.clearTimeout(timeout);
    }
  }
  private async json<T>(path: string, init?: RequestInit): Promise<T> {
    const response = await fetch(`${this.baseUrl}${path}`, this.privateInit({ ...init, headers: { Accept: "application/json", "Content-Type": "application/json", ...((init?.headers as Record<string, string> | undefined) ?? {}) } }));
    if (!response.ok) throw await this.failure(response, "The request failed.");
    if (response.status === 204) return undefined as T;
    return response.json() as Promise<T>;
  }
  /** A signed-in JSON request, for feature modules that keep their own endpoints. */
  request<T>(path: string, init?: RequestInit): Promise<T> { return this.json<T>(path, init); }
  private async startSession(path: string, credentials: { email: string; password: string }): Promise<AuthUser> {
    const session = await this.json<AuthSession>(path, { method: "POST", body: JSON.stringify(credentials) });
    this.csrfToken = session.csrf_token;
    return session.user;
  }
  register(email: string, password: string): Promise<AuthUser> { return this.startSession("/auth/register", { email, password }); }
  login(email: string, password: string): Promise<AuthUser> { return this.startSession("/auth/login", { email, password }); }
  /** Restores the session after a page reload; resolves null when signed out. */
  async currentUser(): Promise<AuthUser | null> {
    try {
      const session = await this.json<AuthSession>("/auth/me");
      this.csrfToken = session.csrf_token;
      return session.user;
    } catch (error) {
      if (error instanceof ApiRequestError && error.status === 401) { this.csrfToken = null; return null; }
      throw error;
    }
  }
  async logout(): Promise<void> { try { await this.json<void>("/auth/logout", { method: "POST" }); } finally { this.csrfToken = null; } }
  changePassword(currentPassword: string, newPassword: string): Promise<void> { return this.json<void>("/auth/password", { method: "POST", body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }) }); }
  // --- scans, private images, saved/history, privacy (all require a session) ---
  createScan(barcode: string | null): Promise<ScanSummary> { return this.json<ScanSummary>("/scans", { method: "POST", body: JSON.stringify({ barcode: barcode || null }) }); }
  listScans(limit = 25, offset = 0): Promise<{ total: number; scans: ScanSummary[] }> { return this.json(`/scans?limit=${limit}&offset=${offset}`); }
  getScan(scanId: string): Promise<ScanSummary> { return this.json<ScanSummary>(`/scans/${encodeURIComponent(scanId)}`); }
  deleteScan(scanId: string): Promise<void> { return this.json<void>(`/scans/${encodeURIComponent(scanId)}`, { method: "DELETE" }); }
  deleteScanImage(scanId: string, imageId: string): Promise<void> { return this.json<void>(`/scans/${encodeURIComponent(scanId)}/images/${encodeURIComponent(imageId)}`, { method: "DELETE" }); }
  async uploadScanImage(scanId: string, image: File, panel = "other"): Promise<ScanImage> {
    const body = new FormData(); body.append("image", image); body.append("panel", panel);
    const response = await fetch(`${this.baseUrl}/scans/${encodeURIComponent(scanId)}/images`, this.privateInit({ method: "POST", headers: { Accept: "application/json" }, body }));
    if (!response.ok) throw await this.failure(response, "The image could not be stored.");
    return response.json() as Promise<ScanImage>;
  }
  /** Fetch a stored image with the session cookie and return it as a blob. Caller revokes the object URL. */
  async scanImageBlob(scanId: string, imageId: string): Promise<Blob> {
    const response = await fetch(`${this.baseUrl}/scans/${encodeURIComponent(scanId)}/images/${encodeURIComponent(imageId)}/content`, this.privateInit({ headers: { Accept: "image/*" } }));
    if (!response.ok) throw await this.failure(response, "The image is not available.");
    return response.blob();
  }
  async listProducts(kind: "saved" | "history"): Promise<ProductMark[]> { return (await this.json<{ items: ProductMark[] }>(`/me/products?kind=${kind}&limit=200`)).items; }
  putProduct(kind: "saved" | "history", barcode: string, snapshot: unknown): Promise<ProductMark> { return this.json<ProductMark>(`/me/products/${kind}/${encodeURIComponent(barcode)}`, { method: "PUT", body: JSON.stringify({ snapshot }) }); }
  removeProduct(kind: "saved" | "history", barcode: string): Promise<void> { return this.json<void>(`/me/products/${kind}/${encodeURIComponent(barcode)}`, { method: "DELETE" }); }
  importProducts(kind: "saved" | "history", items: unknown[]): Promise<{ imported: number }> { return this.json("/me/products/import", { method: "POST", body: JSON.stringify({ kind, items }) }); }
  retentionPolicy(): Promise<RetentionPolicy> { return this.json<RetentionPolicy>("/privacy/retention"); }
  /** Irreversible. The server re-checks the password; on success the session is already revoked. */
  async deleteAccount(password: string): Promise<DeletionStatus> {
    const status = await this.json<DeletionStatus>("/me", { method: "DELETE", body: JSON.stringify({ password }) });
    this.csrfToken = null;
    return status;
  }
  async health(): Promise<ApiHealth> {
    const response = await fetch(`${this.baseUrl}/health`, { headers: { Accept: "application/json" } });
    if (!response.ok) throw new Error("Parakh API is unavailable.");
    return response.json() as Promise<ApiHealth>;
  }
  /** Pages through the bundled India catalogue. */
  browseProducts({ q = "", aisle = "", sort = "popular", basis = "", page = 1, pageSize = 24 }: BrowseParams = {}): Promise<BrowseResponse> {
    const params = new URLSearchParams({ q, aisle, sort, basis, page: String(page), page_size: String(pageSize) });
    return this.json<BrowseResponse>(`/products?${params}`);
  }
  findSwaps(barcode: string, options: SwapOptions = {}): Promise<SwapResponse> {
    const query = new URLSearchParams();
    if (options.avoid?.length) query.set("avoid", options.avoid.join(","));
    if (options.diet) query.set("diet", options.diet);
    if (options.occasion) query.set("occasion", options.occasion);
    // The most recent ids are enough, and keep the address a sensible length.
    if (options.seen?.length) query.set("seen", options.seen.slice(-80).join(","));
    return this.json<SwapResponse>(`/products/barcode/${encodeURIComponent(barcode)}/swaps?${query}`);
  }
  getFood(id: string): Promise<FoodDetail> { return this.json<FoodDetail>(`/foods/${encodeURIComponent(id)}`); }
  latestNews(): Promise<NewsResponse> { return this.json<NewsResponse>("/insights/news"); }
  listAisles(): Promise<AisleList> { return this.json<AisleList>("/products/aisles"); }
  async searchProducts(query: string): Promise<ProductSearchResponse> {
    const response = await fetch(`${this.baseUrl}/products/search?q=${encodeURIComponent(query)}&limit=24`, { headers: { Accept: "application/json" } });
    if (!response.ok) {
      const body = await response.json().catch(() => ({})) as ApiFailure;
      throw new Error(body.error?.message ?? "We couldn’t reach product search. Please try again shortly.");
    }
    return response.json() as Promise<ProductSearchResponse>;
  }
  async findProductByBarcode(barcode: string): Promise<DiscoveryProduct> {
    const response = await fetch(`${this.baseUrl}/products/barcode/${encodeURIComponent(barcode)}`, { headers: { Accept: "application/json" } });
    if (!response.ok) {
      const body = await response.json().catch(() => ({})) as ApiFailure;
      throw new Error(body.error?.message ?? "We couldn’t find this product right now.");
    }
    return response.json() as Promise<DiscoveryProduct>;
  }
  async extractNutrition(image: File): Promise<NutritionExtraction> {
    const response = await this.upload("/extractions/nutrition", image);
    if (!response.ok) throw await this.failure(response, "Nutrition extraction could not read this image.");
    return response.json() as Promise<NutritionExtraction>;
  }
  async extractIngredients(image: File): Promise<IngredientExtraction> {
    const response = await this.upload("/extractions/ingredients", image);
    if (!response.ok) throw await this.failure(response, "Ingredient extraction could not read this image.");
    return response.json() as Promise<IngredientExtraction>;
  }
  async createExtraction(input: ExtractionInput): Promise<PersistedExtraction> { return this.json<PersistedExtraction>("/extraction-runs", { method: "POST", body: JSON.stringify(input) }); }
  async getExtraction(runId: string): Promise<PersistedExtraction> { return this.json<PersistedExtraction>(`/extraction-runs/${encodeURIComponent(runId)}`); }
  async submitReview(runId: string, originalFieldId: string, value: unknown, idempotencyKey?: string): Promise<{ field: PersistedCandidate }> { return this.json(`/extraction-runs/${encodeURIComponent(runId)}/reviews`, { method: "POST", body: JSON.stringify({ original_field_id: originalFieldId, value, idempotency_key: idempotencyKey }) }); }
  async submitReviewBatch(runId: string, reviews: { original_field_id: string; value: unknown; idempotency_key: string }[]): Promise<{ results: { field: PersistedCandidate }[]; idempotent_replay: boolean }> { return this.json(`/extraction-runs/${encodeURIComponent(runId)}/reviews/batch`, { method: "POST", body: JSON.stringify({ reviews }) }); }
  async getReviewHistory(runId: string): Promise<{ events: { id: string; event_type: "reviewed" | "corrected"; original_field_id: string; resulting_field_id: string; original_value: unknown; reviewed_value: unknown }[] }> { return this.json(`/extraction-runs/${encodeURIComponent(runId)}/reviews`); }
}

export const api = new ApiClient();
