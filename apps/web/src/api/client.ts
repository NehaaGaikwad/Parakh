export type ApiHealth = { status: "ok" | "ready"; service: string; version?: string };
export type DiscoveryProduct = {
  name: string;
  barcode: string | null;
  brand: string | null;
  source_category: string | null;
  review_state: "not_evaluated";
  catalogue_tier: "bundled_india" | "live_fallback";
  ingredients: string[];
  allergens?: string[];
  image_url?: string | null;
  nutrition: Record<string, number> | null;
  nutrition_observations?: { nutrient_id: string; value: string | null; unit: string | null; basis: "per_100g" | "per_100ml" | "per_serving" | "per_package" | "unknown"; original_field: string | null }[];
  source: { kind: "catalogue_provider"; provider: "open_food_facts"; provider_product_id: string; locator: string; title: string; retrieved_at: string };
};
export type ProductSearchResponse = { query: string; results: DiscoveryProduct[] };
export type NutritionExtraction = { state: "extracted"; analysis_kind: "extraction_candidate"; engine: string; nutrients: Record<string, { value: number; unit: string | null; raw: string; confidence: number }>; warnings: string[] };
export type IngredientExtraction = { state: "extracted"; analysis_kind: "extraction_candidate"; engine: string; text: string; tokens: string[]; warnings: string[] };
export type PersistedCandidate = { id: string; field_name: string; state: "extracted" | "reviewed" | "corrected"; value: unknown; confidence: number | null };
export type PersistedExtraction = { id: string; status: "succeeded" | "empty" | "failed"; engine: string; mode: string; result: unknown; candidates: PersistedCandidate[] };
export type ExtractionInput = { source: { kind: "label_image"; locator: string }; engine: string; mode: string; status: "succeeded" | "empty" | "failed"; result: unknown; candidates: { field_name: string; value: unknown; confidence?: number }[] };

type ApiFailure = { error?: { message?: string } };

export class ApiClient {
  private readonly baseUrl: string;
  constructor(baseUrl = (import.meta as ImportMeta & { env?: Record<string, string> }).env?.VITE_API_URL ?? "http://127.0.0.1:8000") { this.baseUrl = baseUrl; }
  private async upload(path: string, image: File): Promise<Response> {
    const body = new FormData();
    body.append("image", image);
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 55_000);
    try {
      return await fetch(`${this.baseUrl}${path}`, { method: "POST", body, headers: { Accept: "application/json" }, signal: controller.signal });
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") throw new Error("Label reading took too long. Try a close, sharp photo of the ingredients or nutrition panel.");
      throw error;
    } finally {
      window.clearTimeout(timeout);
    }
  }
  private async json<T>(path: string, init?: RequestInit): Promise<T> {
    const response = await fetch(`${this.baseUrl}${path}`, { ...init, headers: { Accept: "application/json", "Content-Type": "application/json", ...(init?.headers ?? {}) } });
    if (!response.ok) { const body = await response.json().catch(() => ({})) as ApiFailure; throw new Error(body.error?.message ?? "The persisted label review request failed."); }
    return response.json() as Promise<T>;
  }
  async health(): Promise<ApiHealth> {
    const response = await fetch(`${this.baseUrl}/health`, { headers: { Accept: "application/json" } });
    if (!response.ok) throw new Error("Parakh API is unavailable.");
    return response.json() as Promise<ApiHealth>;
  }
  async searchProducts(query: string): Promise<ProductSearchResponse> {
    const response = await fetch(`${this.baseUrl}/products/search?q=${encodeURIComponent(query)}`, { headers: { Accept: "application/json" } });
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
    if (!response.ok) { const data = await response.json().catch(() => ({})) as ApiFailure; throw new Error(data.error?.message ?? "Nutrition extraction could not read this image."); }
    return response.json() as Promise<NutritionExtraction>;
  }
  async extractIngredients(image: File): Promise<IngredientExtraction> {
    const response = await this.upload("/extractions/ingredients", image);
    if (!response.ok) { const data = await response.json().catch(() => ({})) as ApiFailure; throw new Error(data.error?.message ?? "Ingredient extraction could not read this image."); }
    return response.json() as Promise<IngredientExtraction>;
  }
  async createExtraction(input: ExtractionInput): Promise<PersistedExtraction> { return this.json<PersistedExtraction>("/extraction-runs", { method: "POST", body: JSON.stringify(input) }); }
  async getExtraction(runId: string): Promise<PersistedExtraction> { return this.json<PersistedExtraction>(`/extraction-runs/${encodeURIComponent(runId)}`); }
  async submitReview(runId: string, originalFieldId: string, value: unknown, idempotencyKey?: string): Promise<{ field: PersistedCandidate }> { return this.json(`/extraction-runs/${encodeURIComponent(runId)}/reviews`, { method: "POST", body: JSON.stringify({ original_field_id: originalFieldId, value, idempotency_key: idempotencyKey }) }); }
  async submitReviewBatch(runId: string, reviews: { original_field_id: string; value: unknown; idempotency_key: string }[]): Promise<{ results: { field: PersistedCandidate }[]; idempotent_replay: boolean }> { return this.json(`/extraction-runs/${encodeURIComponent(runId)}/reviews/batch`, { method: "POST", body: JSON.stringify({ reviews }) }); }
  async getReviewHistory(runId: string): Promise<{ events: { id: string; event_type: "reviewed" | "corrected"; original_field_id: string; resulting_field_id: string; original_value: unknown; reviewed_value: unknown }[] }> { return this.json(`/extraction-runs/${encodeURIComponent(runId)}/reviews`); }
}

export const api = new ApiClient();
