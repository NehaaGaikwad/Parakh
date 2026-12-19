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
};

const KEY = "parakh-label-reports";

export class LocalLabelReportRepository {
  list(): LabelReport[] {
    try { return JSON.parse(localStorage.getItem(KEY) ?? "[]") as LabelReport[]; } catch { return []; }
  }

  saveExtraction(input: Omit<LabelReport, "id" | "createdAt" | "reviewedAt" | "reviewerId" | "reviewedNutrition" | "reviewedIngredients" | "state">): LabelReport {
    const report: LabelReport = { ...input, id: crypto.randomUUID(), createdAt: new Date().toISOString(), reviewedAt: null, reviewerId: null, reviewedNutrition: null, reviewedIngredients: null, state: "extracted" };
    this.write([report, ...this.list()].slice(0, 30));
    return report;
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

  private write(reports: LabelReport[]): void { localStorage.setItem(KEY, JSON.stringify(reports)); }
}

export const labelReports = new LocalLabelReportRepository();
