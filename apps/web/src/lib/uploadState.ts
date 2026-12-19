export type UploadState = "idle" | "selected" | "analysing" | "completed" | "failed";

export const canStartAnalysis = (state: UploadState, hasFile: boolean) => hasFile && state !== "analysing";
export const canApplyUploadResult = (currentRequest: number, responseRequest: number) => currentRequest === responseRequest;
