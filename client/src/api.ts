import type {
  AssetUpload,
  FontOption,
  GridDetectionPreview,
  GridDetectionSettings,
  LayoutOptions,
  LayoutResponse,
  NativePreviewResponse,
  PaperTemplate,
  SizeMm
} from "./types";

const BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

export class ApiError extends Error {
  constructor(
    public status: number,
    public body: unknown
  ) {
    super((body as { detail?: string })?.detail || `API error ${status}`);
  }
}

async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  const hasForm = options.body instanceof FormData;
  if (!hasForm && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(`${BASE_URL}${path}`, { ...options, headers });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new ApiError(response.status, body);
  }
  return response.json() as Promise<T>;
}

export function assetUrl(path?: string | null): string {
  if (!path) return "";
  if (path.startsWith("http")) return path;
  return `${BASE_URL}${path}`;
}

export const apiClient = {
  baseUrl: BASE_URL,
  listTemplates: () => api<PaperTemplate[]>("/api/templates"),
  createTemplate: (template: Partial<PaperTemplate>) =>
    api<PaperTemplate>("/api/templates", { method: "POST", body: JSON.stringify(template) }),
  patchTemplate: (id: string, patch: Partial<PaperTemplate>) =>
    api<PaperTemplate>(`/api/templates/${id}`, { method: "PATCH", body: JSON.stringify(patch) }),
  deleteTemplate: (id: string) => api<{ status: string }>(`/api/templates/${id}`, { method: "DELETE" }),
  detectGrid: (id: string, rows: number, cols: number, settings?: GridDetectionSettings) =>
    api<PaperTemplate>(`/api/templates/${id}/detect-grid`, {
      method: "POST",
      body: JSON.stringify({ rows, cols, settings })
    }),
  detectGridPreview: (id: string, rows: number, cols: number, settings?: GridDetectionSettings) =>
    api<GridDetectionPreview>(`/api/templates/${id}/detect-grid-preview`, {
      method: "POST",
      body: JSON.stringify({ rows, cols, settings })
    }),
  rectifiedImage: (id: string) =>
    api<{ url: string; width: number; height: number }>(`/api/templates/${id}/rectified-image`, {
      method: "POST",
      body: JSON.stringify({})
    }),
  estimatePaper: (asset_url: string) =>
    api<{ corners: { x: number; y: number }[]; writing_area: { x: number; y: number; width: number; height: number } }>(
      "/api/templates/estimate-paper",
      { method: "POST", body: JSON.stringify({ asset_url }) }
    ),
  uploadAsset: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return api<AssetUpload>("/api/assets/upload", { method: "POST", body: form });
  },
  cleanText: (text: string) => api<{ text: string; length: number }>("/api/text/clean", { method: "POST", body: JSON.stringify({ text }) }),
  extractText: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return api<{ text: string; length: number }>("/api/text/extract", { method: "POST", body: form });
  },
  previewLayout: (template: PaperTemplate, text: string, options: LayoutOptions) =>
    api<LayoutResponse>("/api/layout/preview", { method: "POST", body: JSON.stringify({ template, text, options }) }),
  nativePreview: (template: PaperTemplate, text: string, options: LayoutOptions) =>
    api<NativePreviewResponse>("/api/layout/native-preview", { method: "POST", body: JSON.stringify({ template, text, options }) }),
  exportPreviewPdf: (template: PaperTemplate, text: string, options: LayoutOptions) =>
    api<{ filename: string; url: string; download_url: string; pages: number }>("/api/export/preview-pdf", {
      method: "POST",
      body: JSON.stringify({ template, text, options })
    }),
  exportPrintPdf: (template: PaperTemplate, text: string, options: LayoutOptions) =>
    api<{ filename: string; url: string; download_url: string; pages: number }>("/api/export/print-pdf", {
      method: "POST",
      body: JSON.stringify({ template, text, options })
    }),
  exportCalibration: (paper_size_mm: SizeMm) =>
    api<{ filename: string; url: string; download_url: string }>("/api/calibration/export", {
      method: "POST",
      body: JSON.stringify(paper_size_mm)
    }),
  listFonts: () => api<FontOption[]>("/api/fonts")
};
