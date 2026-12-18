export type ApiHealth = { status: "ok" | "ready"; service: string; version?: string };
export type DiscoveryProduct = {
  name: string;
  barcode: string | null;
  brand: string | null;
  source_category: string | null;
  review_state: "not_evaluated";
  catalogue_tier: "bundled_india" | "live_fallback";
  ingredients: string[];
  nutrition: Record<string, number> | null;
  source: { kind: "catalogue_provider"; provider: "open_food_facts"; provider_product_id: string; locator: string; title: string; retrieved_at: string };
};
export type ProductSearchResponse = { query: string; results: DiscoveryProduct[] };
export type NutritionExtraction = { state: "extracted"; analysis_kind: "extraction_candidate"; engine: string; nutrients: Record<string, { value: number; unit: string | null; raw: string; confidence: number }>; warnings: string[] };
export type IngredientExtraction = { state: "extracted"; analysis_kind: "extraction_candidate"; engine: string; text: string; tokens: string[]; warnings: string[] };

type ApiFailure = { error?: { message?: string } };

export class ApiClient {
  constructor(private readonly baseUrl = import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000") {}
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
    const body = new FormData(); body.append("image", image);
    const response = await fetch(`${this.baseUrl}/extractions/nutrition`, { method: "POST", body, headers: { Accept: "application/json" } });
    if (!response.ok) { const data = await response.json().catch(() => ({})) as ApiFailure; throw new Error(data.error?.message ?? "Nutrition extraction could not read this image."); }
    return response.json() as Promise<NutritionExtraction>;
  }
  async extractIngredients(image: File): Promise<IngredientExtraction> {
    const body = new FormData(); body.append("image", image);
    const response = await fetch(`${this.baseUrl}/extractions/ingredients`, { method: "POST", body, headers: { Accept: "application/json" } });
    if (!response.ok) { const data = await response.json().catch(() => ({})) as ApiFailure; throw new Error(data.error?.message ?? "Ingredient extraction could not read this image."); }
    return response.json() as Promise<IngredientExtraction>;
  }
}

export const api = new ApiClient();
