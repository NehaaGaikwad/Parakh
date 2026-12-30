export type NutritionCandidate = { value: number; unit: string | null; raw: string; confidence: number };
export type LabelReport = {
  id: string;
  createdAt: string;
  reviewedAt: string | null;
  reviewerId: string | null;
  barcode: string | null;
  originalNutrition: Record<string, NutritionCandidate>;
  reviewedNutrition: Record<string, NutritionCandidate> | null;
  originalIngredients: string[];
  reviewedIngredients: string[] | null;
  state: "extracted" | "reviewed" | "corrected";
  serverRunId: string | null;
  serverCandidateIds: Record<string, string>;
  persistenceState: "draft" | "persisted" | "failed";
  reviewRequestKeys: Record<string, string>;
};

const LEGACY_KEY = "parakh-label-reports";

export class LocalLabelReportRepository {
  // Reports are cached per signed-in user so a shared browser never shows one person's OCR text to another.
  // Without a scope the pre-authentication key is used (kept for compatibility; the app always sets a scope).
  private scope: string | null = null;
  setScope(scope: string | null): void { this.scope = scope; }
  private get key(): string { return this.scope === null ? LEGACY_KEY : `${LEGACY_KEY}:${this.scope}`; }

  /** Remove this user's cached reports (used when the account is deleted). */
  clearScope(): void { localStorage.removeItem(this.key); }

  list(): LabelReport[] {
    try { return JSON.parse(localStorage.getItem(this.key) ?? "[]") as LabelReport[]; } catch { return []; }
  }

  saveExtraction(input: Omit<LabelReport, "id" | "createdAt" | "reviewedAt" | "reviewerId" | "reviewedNutrition" | "reviewedIngredients" | "state" | "serverRunId" | "serverCandidateIds" | "persistenceState" | "reviewRequestKeys">): LabelReport {
    const report: LabelReport = { ...input, id: crypto.randomUUID(), createdAt: new Date().toISOString(), reviewedAt: null, reviewerId: null, reviewedNutrition: null, reviewedIngredients: null, state: "extracted", serverRunId: null, serverCandidateIds: {}, persistenceState: "draft", reviewRequestKeys: {} };
    this.write([report, ...this.list()].slice(0, 30));
    return report;
  }

  linkPersistence(id: string, serverRunId: string, serverCandidateIds: Record<string, string>): LabelReport {
    const reports = this.list(); const report = reports.find((item) => item.id === id);
    if (!report) throw new Error("The local label report was not found.");
    const persisted: LabelReport = { ...report, serverRunId, serverCandidateIds, persistenceState: "persisted" };
    this.write(reports.map((item) => item.id === id ? persisted : item)); return persisted;
  }

  markPersistenceFailed(id: string): void { this.write(this.list().map((item) => item.id === id ? { ...item, persistenceState: "failed" } : item)); }

  prepareReviewKeys(id: string, fieldNames: string[]): LabelReport {
    const reports = this.list(); const report = reports.find((item) => item.id === id);
    if (!report) throw new Error("The local label report was not found.");
    const reviewRequestKeys = { ...report.reviewRequestKeys };
    fieldNames.forEach((fieldName) => { reviewRequestKeys[fieldName] ??= crypto.randomUUID(); });
    const prepared = { ...report, reviewRequestKeys };
    this.write(reports.map((item) => item.id === id ? prepared : item)); return prepared;
  }

  confirm(id: string, nutrition: Record<string, NutritionCandidate>, ingredients: string[], reviewerId = "local-reviewer"): LabelReport {
    const reports = this.list();
    const report = reports.find((item) => item.id === id);
    if (!report) throw new Error("The local label report was not found.");
    const corrected = JSON.stringify(report.originalNutrition) !== JSON.stringify(nutrition) || JSON.stringify(report.originalIngredients) !== JSON.stringify(ingredients);
    const confirmed: LabelReport = { ...report, reviewedAt: new Date().toISOString(), reviewerId, reviewedNutrition: nutrition, reviewedIngredients: ingredients, state: corrected ? "corrected" : "reviewed" };
    this.write(reports.map((item) => item.id === id ? confirmed : item));
    return confirmed;
  }

  private write(reports: LabelReport[]): void { localStorage.setItem(this.key, JSON.stringify(reports)); }
}

export const labelReports = new LocalLabelReportRepository();
