export type ApiHealth = { status: "ok" | "ready"; service: string; version?: string };

export class ApiClient {
  constructor(private readonly baseUrl = import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000") {}
  async health(): Promise<ApiHealth> {
    const response = await fetch(`${this.baseUrl}/health`, { headers: { Accept: "application/json" } });
    if (!response.ok) throw new Error("Parakh API is unavailable.");
    return response.json() as Promise<ApiHealth>;
  }
}

export const api = new ApiClient();
