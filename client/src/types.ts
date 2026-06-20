export type TemplateType = "grid" | "double_grid" | "lined" | "plain";
export type HandwritingSimulationMethod = "paperhand" | "handright" | "handwritten_js" | "text_to_handwriting";
export type TextAlign = "left" | "center" | "right";

export interface Point {
  x: number;
  y: number;
}

export interface Rect {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface SizeMm {
  width: number;
  height: number;
}

export interface Calibration {
  printer_name: string;
  offset_x_mm: number;
  offset_y_mm: number;
  scale_x: number;
  scale_y: number;
  rotation_deg: number;
}

export interface FontSettings {
  simulation_method: HandwritingSimulationMethod;
  font_path?: string | null;
  font_variant_paths: string[];
  size_ratio: number;
  jitter_x: number;
  jitter_y: number;
  jitter_size: number;
  jitter_rotation: number;
  ink_min: number;
  ink_max: number;
  blur_radius: number;
  char_spacing: number;
  line_spacing: number;
  chaos: number;
  line_wave: number;
  line_slant: number;
  line_start_jitter: number;
  ink_color: string;
  paper_texture: "none" | "subtle" | "fiber";
  pressure_variation: number;
}

export interface GridDetectionSettings {
  threshold_mode: "adaptive" | "otsu" | "manual";
  adaptive_method: "mean" | "gaussian";
  block_size: number;
  c_value: number;
  manual_threshold: number;
  blur_radius: number;
  horizontal_kernel_ratio: number;
  vertical_kernel_ratio: number;
  projection_threshold: number;
  cluster_gap_ratio: number;
  snap_tolerance: number;
}

export interface GridSpec {
  rows: number;
  cols: number;
  horizontal_lines: number[];
  vertical_lines: number[];
  row_bands: number[][];
}

export interface LinedSpec {
  rows: number;
  baselines: number[];
}

export interface PlainSpec {
  start_x: number;
  start_y: number;
  line_height: number;
  chars_per_line: number;
  rows_per_page: number;
}

export interface PaperTemplate {
  id: string;
  name: string;
  type: TemplateType;
  paper_size_mm: SizeMm;
  asset_id?: string | null;
  asset_url?: string | null;
  rectified_asset_url?: string | null;
  image_width?: number | null;
  image_height?: number | null;
  corners: Point[];
  writing_area: Rect;
  writing_quad: Point[];
  grid?: GridSpec | null;
  lined?: LinedSpec | null;
  plain?: PlainSpec | null;
  safe_margin_ratio: number;
  no_write_zones: Rect[];
  font: FontSettings;
  calibration: Calibration;
  created_at: string;
  updated_at: string;
}

export interface PlacedChar {
  char: string;
  page: number;
  row: number;
  col: number;
  x: number;
  y: number;
  width: number;
  height: number;
  rotation: number;
  font_size: number;
  ink: number;
  font_variant: number;
  cell_quad: Point[];
}

export interface LayoutPage {
  page: number;
  chars: PlacedChar[];
}

export interface LayoutResponse {
  pages: LayoutPage[];
  total_chars: number;
  capacity_per_page: number;
  overflow_pages: number;
}

export interface NativePreviewResponse {
  urls: string[];
  pages: number;
}

export interface LayoutOptions {
  indent_cells: number;
  first_line_indent_cells?: number | null;
  continuation_indent_cells: number;
  text_align: TextAlign;
  preserve_text_spacing: boolean;
  include_page_number: boolean;
  seed: number;
  font?: FontSettings | null;
}

export interface AssetUpload {
  id: string;
  filename: string;
  url: string;
  width: number;
  height: number;
}

export interface FontOption {
  id?: string;
  name: string;
  path: string;
  source?: "project" | "system" | "user";
  url?: string;
  format?: "ttf" | "ttc" | "otf" | string;
  usable?: boolean;
  previewable?: boolean;
}

export interface GridDetectionPreview {
  rows: number;
  cols: number;
  horizontal_lines: number[];
  vertical_lines: number[];
  row_bands: number[][];
  debug_url: string;
  diagnostics: {
    raw_horizontal_count: number;
    raw_vertical_count: number;
    used_horizontal_count: number;
    used_vertical_count: number;
  };
}
