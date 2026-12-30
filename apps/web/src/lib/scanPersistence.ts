import { api, type ExtractionInput, type PersistedExtraction } from "../api/client.ts";

/**
 * Save the original label image privately on the server, then persist the extraction linked to it.
 * Image storage is best-effort: if it fails the extraction is still saved (without a stored image),
 * and a half-created scan is removed rather than left behind.
 */
export async function persistExtraction(file: File, barcode: string | null, draftId: string, input: Omit<ExtractionInput, "source" | "scan_id">): Promise<PersistedExtraction & { imageStored: boolean }> {
  let scanId: string | undefined;
  try {
    const scan = await api.createScan(barcode);
    try { await api.uploadScanImage(scan.id, file, "other"); scanId = scan.id; } catch { await api.deleteScan(scan.id).catch(() => undefined); }
  } catch { /* scan creation failed; continue without a stored image */ }
  const persisted = await api.createExtraction({ ...input, scan_id: scanId, source: { kind: "label_image", locator: scanId ? `parakh-scan://${scanId}` : `browser-upload://${draftId}` } });
  return { ...persisted, imageStored: scanId !== undefined };
}
