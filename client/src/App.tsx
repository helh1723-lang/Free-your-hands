import { ChangeEvent, useEffect, useMemo, useState } from "react";
import {
  AlignCenter,
  AlignLeft,
  AlignRight,
  Download,
  FileText,
  Grid3X3,
  ImagePlus,
  Layers,
  Printer,
  RefreshCw,
  Save,
  ScanLine,
  SlidersHorizontal,
  Trash2,
  Upload
} from "lucide-react";
import { apiClient, ApiError } from "./api";
import { LayoutPreview } from "./LayoutPreview";
import { defaultWritingQuad, TemplateCanvas } from "./TemplateCanvas";
import type {
  FontOption,
  GridDetectionPreview,
  GridDetectionSettings,
  HandwritingSimulationMethod,
  LayoutOptions,
  LayoutResponse,
  PaperTemplate,
  TextAlign,
  TemplateType
} from "./types";

type CalibrationMode = "paper" | "writing";

const defaultOptions: LayoutOptions = {
  indent_cells: 2,
  first_line_indent_cells: 2,
  continuation_indent_cells: 0,
  text_align: "left",
  preserve_text_spacing: true,
  include_page_number: false,
  seed: 20260615,
  font: null
};

const defaultGridDetection: GridDetectionSettings = {
  threshold_mode: "adaptive",
  adaptive_method: "mean",
  block_size: 31,
  c_value: 12,
  manual_threshold: 150,
  blur_radius: 3,
  horizontal_kernel_ratio: 0.032,
  vertical_kernel_ratio: 0.032,
  projection_threshold: 0.28,
  cluster_gap_ratio: 0.006,
  snap_tolerance: 0.035
};

const handwritingMethods: Array<{ value: HandwritingSimulationMethod; label: string; hint: string }> = [
  { value: "paperhand", label: "PaperHand", hint: "当前内置" },
  { value: "handright", label: "Handright", hint: "中文轻量" },
  { value: "handwritten_js", label: "HANDWRITTEN.js", hint: "随机不规则" },
  { value: "text_to_handwriting", label: "text-to-handwriting", hint: "墨迹仿真" }
];

const textAlignOptions: Array<{ value: TextAlign; label: string; icon: typeof AlignLeft }> = [
  { value: "left", label: "左对齐", icon: AlignLeft },
  { value: "center", label: "居中", icon: AlignCenter },
  { value: "right", label: "右对齐", icon: AlignRight }
];

function defaultFont() {
  return {
    simulation_method: "paperhand" as HandwritingSimulationMethod,
    font_path: null,
    font_variant_paths: [],
    size_ratio: 0.74,
    jitter_x: 0.045,
    jitter_y: 0.05,
    jitter_size: 0.035,
    jitter_rotation: 2.2,
    ink_min: 46,
    ink_max: 68,
    blur_radius: 0.08,
    char_spacing: 1,
    line_spacing: 1,
    chaos: 0.45,
    line_wave: 0.06,
    line_slant: 1.2,
    line_start_jitter: 0.04,
    ink_color: "#30343b",
    paper_texture: "subtle" as const,
    pressure_variation: 0.45
  };
}

function defaultPaperCorners() {
  return [
    { x: 0.04, y: 0.04 },
    { x: 0.96, y: 0.04 },
    { x: 0.96, y: 0.96 },
    { x: 0.04, y: 0.96 }
  ];
}

function boundsFromQuad(points = defaultWritingQuad()) {
  const xs = points.map((point) => point.x);
  const ys = points.map((point) => point.y);
  const left = Math.min(...xs);
  const top = Math.min(...ys);
  const right = Math.max(...xs);
  const bottom = Math.max(...ys);
  return { x: left, y: top, width: right - left, height: bottom - top };
}

function errorText(error: unknown) {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "操作失败";
}

function fontLabel(font: FontOption) {
  const source = font.source === "system" ? "\u7cfb\u7edf" : font.source === "user" ? "\u7528\u6237" : font.source === "project" ? "\u5185\u7f6e" : "\u5b57\u4f53";
  const status = font.usable === false ? " / 不支持中文" : font.previewable === false ? " / 预览不可用" : "";
  return `${source} / ${font.name}${status}`;
}

export function App() {
  const [templates, setTemplates] = useState<PaperTemplate[]>([]);
  const [current, setCurrent] = useState<PaperTemplate | null>(null);
  const [fonts, setFonts] = useState<FontOption[]>([]);
  const [text, setText] = useState("");
  const [layout, setLayout] = useState<LayoutResponse | null>(null);
  const [nativePreviewUrls, setNativePreviewUrls] = useState<string[]>([]);
  const [pageIndex, setPageIndex] = useState(0);
  const [options, setOptions] = useState<LayoutOptions>(defaultOptions);
  const [showBackground, setShowBackground] = useState(true);
  const [showGrid, setShowGrid] = useState(true);
  const [gridDetection, setGridDetection] = useState<GridDetectionSettings>(defaultGridDetection);
  const [gridPreview, setGridPreview] = useState<GridDetectionPreview | null>(null);
  const [status, setStatus] = useState("\u5f85\u4e0a\u4f20\u7a3f\u7eb8");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [lastOutput, setLastOutput] = useState<{ label: string; url: string } | null>(null);
  const [mode, setMode] = useState<CalibrationMode>("paper");
  const [activePoint, setActivePoint] = useState(0);
  const [rectifiedUrl, setRectifiedUrl] = useState<string | null>(null);

  useEffect(() => {
    refresh();
    apiClient.listFonts().then(setFonts).catch(() => setFonts([]));
  }, []);

  const selectedPage = layout?.pages[pageIndex];
  const nativePreviewUrl = nativePreviewUrls[pageIndex] || null;
  const currentFont = useMemo(
    () => ({
      ...defaultFont(),
      ...(current?.font || {}),
      font_variant_paths: current?.font?.font_variant_paths || []
    }),
    [current?.font]
  );
  const canExport = Boolean(current && text.trim() && layout?.pages.length);
  const stats = useMemo(() => {
    if (!layout) return "0 \u5b57 / 0 \u9875";
    return `${layout.total_chars} \u5b57 / ${layout.pages.length} \u9875`;
  }, [layout]);

  async function runTask<T>(label: string, task: () => Promise<T>): Promise<T | null> {
    setBusy(true);
    setError("");
    setStatus(label);
    try {
      const result = await task();
      setStatus("\u5b8c\u6210");
      return result;
    } catch (err) {
      setError(errorText(err));
      setStatus("\u6709\u9519\u8bef");
      return null;
    } finally {
      setBusy(false);
    }
  }

  async function refresh() {
    const list = await apiClient.listTemplates().catch(() => []);
    setTemplates(list);
    setCurrent((existing) => existing ?? list[0] ?? null);
  }

  async function handleUpload(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    await runTask("上传稿纸", async () => {
      const asset = await apiClient.uploadAsset(file);
      const quad = defaultWritingQuad();
      const created = await apiClient.createTemplate({
        name: file.name.replace(/\.[^.]+$/, ""),
        type: "grid",
        paper_size_mm: { width: 210, height: 297 },
        asset_id: asset.id,
        asset_url: asset.url,
        rectified_asset_url: null,
        image_width: asset.width,
        image_height: asset.height,
        corners: defaultPaperCorners(),
        writing_area: boundsFromQuad(quad),
        writing_quad: quad,
        grid: { rows: 18, cols: 20, horizontal_lines: [], vertical_lines: [], row_bands: [] },
        safe_margin_ratio: 0.13,
        no_write_zones: [],
        font: defaultFont(),
        calibration: {
          printer_name: "default",
          offset_x_mm: 0,
          offset_y_mm: 0,
          scale_x: 1,
          scale_y: 1,
          rotation_deg: 0
        }
      });
      setTemplates((items) => [created, ...items.filter((item) => item.id !== created.id)]);
      setCurrent(created);
      setRectifiedUrl(null);
      setGridPreview(null);
      setMode("paper");
      setActivePoint(0);
      return created;
    });
    event.target.value = "";
  }

  function patchCurrent(patch: Partial<PaperTemplate>) {
    setCurrent((template) => (template ? { ...template, ...patch } : template));
  }

  async function persistCurrent(): Promise<PaperTemplate | null> {
    if (!current) return null;
    const patch = {
      ...current,
      writing_area: current.writing_quad?.length === 4 ? boundsFromQuad(current.writing_quad) : current.writing_area
    };
    const saved = await apiClient.patchTemplate(current.id, patch);
    setCurrent(saved);
    setTemplates((items) => items.map((item) => (item.id === saved.id ? saved : item)));
    return saved;
  }

  async function saveCurrent() {
    await runTask("保存模板", persistCurrent);
  }

  async function rectifyCurrent() {
    if (!current) return;
    await runTask("\u751f\u6210\u77eb\u6b63\u56fe", async () => {
      const saved = await persistCurrent();
      if (!saved) return null;
      const rectified = await apiClient.rectifiedImage(saved.id);
      setRectifiedUrl(`${apiClient.baseUrl}${rectified.url}?t=${Date.now()}`);
      setGridPreview(null);
      patchCurrent({ rectified_asset_url: rectified.url });
      setMode("writing");
      setActivePoint(0);
      return rectified;
    });
  }

  async function deleteCurrent() {
    if (!current) return;
    await runTask("删除模板", async () => {
      await apiClient.deleteTemplate(current.id);
      const next = templates.filter((item) => item.id !== current.id);
      setTemplates(next);
      setCurrent(next[0] ?? null);
      setRectifiedUrl(null);
      setGridPreview(null);
    });
  }

  async function detectGrid() {
    if (!current) return;
    const rows = current.grid?.rows || 18;
    const cols = current.grid?.cols || 20;
    const detected = await runTask("\u8bc6\u522b\u4e66\u5199\u533a\u683c\u7ebf", async () => {
      const saved = await persistCurrent();
      if (!saved) return null;
      return apiClient.detectGrid(saved.id, rows, cols, gridDetection);
    });
    if (detected) {
      setCurrent(detected);
      setTemplates((items) => items.map((item) => (item.id === detected.id ? detected : item)));
      setGridPreview(null);
    }
  }

  async function previewGridDetection() {
    if (!current) return;
    const rows = current.grid?.rows || 18;
    const cols = current.grid?.cols || 20;
    const preview = await runTask("预览格线识别", async () => {
      const saved = await persistCurrent();
      if (!saved) return null;
      return apiClient.detectGridPreview(saved.id, rows, cols, gridDetection);
    });
    if (preview) {
      setGridPreview(preview);
    }
  }

  async function importText(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    const extracted = await runTask("导入文本", () => apiClient.extractText(file));
    if (extracted) setText(extracted.text);
    event.target.value = "";
  }

  async function cleanText() {
    const cleaned = await runTask("清洗文本", () => apiClient.cleanText(text));
    if (cleaned) setText(cleaned.text);
  }

  async function previewLayout() {
    if (!current) return;
    setNativePreviewUrls([]);
    const result = await runTask("生成排版", async () => {
      const saved = await persistCurrent();
      if (!saved) throw new Error("请先创建模板");
      const layoutResult = await apiClient.previewLayout(saved, text, options);
      const method = (options.font || saved.font).simulation_method;
      if (method !== "paperhand") {
        const nativePreview = await apiClient.nativePreview(saved, text, options);
        setNativePreviewUrls(nativePreview.urls);
      } else {
        setNativePreviewUrls([]);
      }
      return layoutResult;
    });
    if (result) {
      setLayout(result);
      setPageIndex(0);
    }
  }

  async function exportPdf(kind: "preview" | "print") {
    if (!current) return;
    const result = await runTask(kind === "preview" ? "导出预览 PDF" : "导出打印 PDF", async () => {
      const saved = await persistCurrent();
      if (!saved) throw new Error("请先创建模板");
      return kind === "preview" ? apiClient.exportPreviewPdf(saved, text, options) : apiClient.exportPrintPdf(saved, text, options);
    });
    if (result) {
      setLastOutput({ label: kind === "preview" ? "预览 PDF" : "打印 PDF", url: `${apiClient.baseUrl}${result.download_url}` });
    }
  }

  async function exportCalibration() {
    if (!current) return;
    const result = await runTask("\u5bfc\u51fa\u6821\u51c6\u9875", () => apiClient.exportCalibration(current.paper_size_mm));
    if (result) setLastOutput({ label: "校准 PDF", url: `${apiClient.baseUrl}${result.download_url}` });
  }

  function changeType(type: TemplateType) {
    if (!current) return;
    patchCurrent({
      type,
      grid: type === "grid" || type === "double_grid" ? current.grid || { rows: 18, cols: 20, horizontal_lines: [], vertical_lines: [], row_bands: [] } : current.grid,
      lined: type === "lined" ? current.lined || { rows: 18, baselines: [] } : current.lined,
      plain:
        type === "plain"
          ? current.plain || { start_x: 0.08, start_y: 0.12, line_height: 0.045, chars_per_line: 20, rows_per_page: 18 }
          : current.plain
    });
  }

  function selectTemplate(id: string) {
    const template = templates.find((item) => item.id === id) ?? null;
    setCurrent(template);
    setLayout(null);
    setNativePreviewUrls([]);
    setRectifiedUrl(null);
    setGridPreview(null);
    setMode("paper");
    setActivePoint(0);
  }

  return (
    <main className="appShell">
      <aside className="sidebar">
        <div className="brand">
          <div>
            <h1>PaperHand</h1>
            <p>{status}</p>
          </div>
          <span className={busy ? "pulseDot busy" : "pulseDot"} />
        </div>

        <section className="panel">
          <div className="panelTitle">
            <ImagePlus size={17} />
            <span>稿纸模板</span>
          </div>
          <label className="fileButton">
            <Upload size={17} />
            <span>上传稿纸</span>
            <input type="file" accept="image/*" onChange={handleUpload} />
          </label>
          <select value={current?.id || ""} onChange={(event) => selectTemplate(event.target.value)}>
            <option value="">{"\u65e0\u6a21\u677f"}</option>
            {templates.map((template) => (
              <option key={template.id} value={template.id}>
                {template.name}
              </option>
            ))}
          </select>
          {current ? (
            <>
              <div className="modeSwitch">
                <button className={mode === "paper" ? "active" : ""} onClick={() => { setMode("paper"); setActivePoint(0); }}>
                  1 纸张四角
                </button>
                <button className={mode === "writing" ? "active" : ""} onClick={() => { setMode("writing"); setActivePoint(0); }}>
                  2 书写区四角
                </button>
              </div>
              <div className="hintBox">
                先在原图上手动点纸张四角，再点“生成矫正图”。随后在矫正后的纸张上手动点书写区四角，最后点“识别格线”。
              </div>
              <div className="controlGrid">
                <label>
                  名称
                  <input value={current.name} onChange={(event) => patchCurrent({ name: event.target.value })} />
                </label>
                <label>
                  类型
                  <select value={current.type} onChange={(event) => changeType(event.target.value as TemplateType)}>
                    <option value="double_grid">双线行格</option>
                    <option value="grid">方格</option>
                    <option value="lined">横线</option>
                    <option value="plain">{"\u666e\u901a"}</option>
                  </select>
                </label>
                <label>
                  宽 mm
                  <input type="number" value={current.paper_size_mm.width} onChange={(event) => patchCurrent({ paper_size_mm: { ...current.paper_size_mm, width: Number(event.target.value) } })} />
                </label>
                <label>
                  高 mm
                  <input type="number" value={current.paper_size_mm.height} onChange={(event) => patchCurrent({ paper_size_mm: { ...current.paper_size_mm, height: Number(event.target.value) } })} />
                </label>
                <label>
                  行
                  <input
                    type="number"
                    value={current.grid?.rows || current.lined?.rows || current.plain?.rows_per_page || 18}
                    onChange={(event) => {
                      const rows = Number(event.target.value);
                      if (current.type === "grid" || current.type === "double_grid") patchCurrent({ grid: { ...(current.grid || { cols: 20, horizontal_lines: [], vertical_lines: [], row_bands: [] }), rows } });
                      if (current.type === "lined") patchCurrent({ lined: { ...(current.lined || { baselines: [] }), rows } });
                      if (current.type === "plain") patchCurrent({ plain: { ...(current.plain || { start_x: 0.08, start_y: 0.12, line_height: 0.045, chars_per_line: 20 }), rows_per_page: rows } });
                    }}
                  />
                </label>
                <label>
                  列
                  <input
                    type="number"
                    value={current.grid?.cols || current.plain?.chars_per_line || 20}
                    onChange={(event) => {
                      const cols = Number(event.target.value);
                      if (current.type === "grid" || current.type === "double_grid") patchCurrent({ grid: { ...(current.grid || { rows: 18, horizontal_lines: [], vertical_lines: [], row_bands: [] }), cols } });
                      if (current.type === "plain") patchCurrent({ plain: { ...(current.plain || { start_x: 0.08, start_y: 0.12, line_height: 0.045, rows_per_page: 18 }), chars_per_line: cols } });
                    }}
                  />
                </label>
              </div>
            </>
          ) : null}
          <div className="buttonRow">
            <button onClick={rectifyCurrent} disabled={!current || busy}>
              <ScanLine size={16} />
              矫正图
            </button>
            <button onClick={detectGrid} disabled={!current || busy}>
              <Grid3X3 size={16} />
              识别格线
            </button>
          </div>
          {current ? (
            <div className="gridTunePanel">
              <div className="panelTitle compact">
                <SlidersHorizontal size={16} />
                <span>格线识别调参</span>
              </div>
              <div className="controlGrid">
                <label>
                  阈值模式
                  <select
                    value={gridDetection.threshold_mode}
                    onChange={(event) => setGridDetection({ ...gridDetection, threshold_mode: event.target.value as GridDetectionSettings["threshold_mode"] })}
                  >
                    <option value="adaptive">自适应</option>
                    <option value="otsu">Otsu</option>
                    <option value="manual">手动</option>
                  </select>
                </label>
                <label>
                  自适应算法
                  <select
                    value={gridDetection.adaptive_method}
                    onChange={(event) => setGridDetection({ ...gridDetection, adaptive_method: event.target.value as GridDetectionSettings["adaptive_method"] })}
                  >
                    <option value="mean">{"\u5747\u503c"}</option>
                    <option value="gaussian">高斯</option>
                  </select>
                </label>
                <label>
                  邻域块
                  <input type="number" min={3} max={151} step={2} value={gridDetection.block_size} onChange={(event) => setGridDetection({ ...gridDetection, block_size: Number(event.target.value) })} />
                </label>
                <label>
                  C
                  <input type="number" min={-30} max={40} value={gridDetection.c_value} onChange={(event) => setGridDetection({ ...gridDetection, c_value: Number(event.target.value) })} />
                </label>
                <label>
                  手动阈值
                  <input type="number" min={0} max={255} value={gridDetection.manual_threshold} onChange={(event) => setGridDetection({ ...gridDetection, manual_threshold: Number(event.target.value) })} />
                </label>
                <label>
                  模糊
                  <input type="number" min={0} max={15} value={gridDetection.blur_radius} onChange={(event) => setGridDetection({ ...gridDetection, blur_radius: Number(event.target.value) })} />
                </label>
                <label>
                  横线核
                  <input type="number" min={0.004} max={0.2} step={0.002} value={gridDetection.horizontal_kernel_ratio} onChange={(event) => setGridDetection({ ...gridDetection, horizontal_kernel_ratio: Number(event.target.value) })} />
                </label>
                <label>
                  竖线核
                  <input type="number" min={0.004} max={0.2} step={0.002} value={gridDetection.vertical_kernel_ratio} onChange={(event) => setGridDetection({ ...gridDetection, vertical_kernel_ratio: Number(event.target.value) })} />
                </label>
                <label>
                  投影阈值
                  <input type="number" min={0.05} max={0.85} step={0.01} value={gridDetection.projection_threshold} onChange={(event) => setGridDetection({ ...gridDetection, projection_threshold: Number(event.target.value) })} />
                </label>
                <label>
                  吸附容差
                  <input type="number" min={0.005} max={0.12} step={0.005} value={gridDetection.snap_tolerance} onChange={(event) => setGridDetection({ ...gridDetection, snap_tolerance: Number(event.target.value) })} />
                </label>
              </div>
              <div className="buttonRow">
                <button onClick={previewGridDetection} disabled={!current || busy}>
                  <ScanLine size={16} />
                  预览格线
                </button>
                <button onClick={detectGrid} disabled={!current || busy}>
                  <Grid3X3 size={16} />
                  应用格线
                </button>
              </div>
              {gridPreview ? (
                <div className="gridDebug">
                  <span>
                    原始线数 {gridPreview.diagnostics.raw_horizontal_count}/{gridPreview.diagnostics.raw_vertical_count}
                  </span>
                  <a href={`${apiClient.baseUrl}${gridPreview.debug_url}?t=${Date.now()}`} target="_blank" rel="noreferrer">
                    {"\u67e5\u770b\u8bc6\u522b\u56fe"}
                  </a>
                </div>
              ) : null}
            </div>
          ) : null}
          <div className="buttonRow">
            <button onClick={saveCurrent} disabled={!current || busy}>
              <Save size={16} />
              保存
            </button>
            <button className="ghost danger" onClick={deleteCurrent} disabled={!current || busy}>
              <Trash2 size={16} />
            </button>
          </div>
        </section>

        <section className="panel">
          <div className="panelTitle">
            <FileText size={17} />
            <span>文本</span>
          </div>
          <label className="fileButton secondary">
            <Upload size={17} />
            <span>导入 TXT/DOCX</span>
            <input type="file" accept=".txt,.docx" onChange={importText} />
          </label>
          <textarea value={text} onChange={(event) => setText(event.target.value)} placeholder="粘贴要录入的文字" />
          <div className="formatPanel">
            <div className="panelTitle compact">
              <SlidersHorizontal size={16} />
              <span>排版格式</span>
            </div>
            <div className="alignTabs" role="radiogroup" aria-label="文本对齐">
              {textAlignOptions.map((item) => {
                const Icon = item.icon;
                return (
                  <button
                    key={item.value}
                    type="button"
                    role="radio"
                    aria-checked={options.text_align === item.value}
                    className={options.text_align === item.value ? "active" : ""}
                    onClick={() => setOptions({ ...options, text_align: item.value })}
                    title={item.label}
                  >
                    <Icon size={16} />
                    <span>{item.label}</span>
                  </button>
                );
              })}
            </div>
            <div className="controlGrid">
              <label>
                首行缩进
                <input
                  type="number"
                  min={0}
                  max={40}
                  value={options.first_line_indent_cells ?? options.indent_cells}
                  onChange={(event) => {
                    const value = Number(event.target.value);
                    setOptions({ ...options, indent_cells: value, first_line_indent_cells: value });
                  }}
                />
              </label>
              <label>
                续行缩进
                <input
                  type="number"
                  min={0}
                  max={40}
                  value={options.continuation_indent_cells}
                  onChange={(event) => setOptions({ ...options, continuation_indent_cells: Number(event.target.value) })}
                />
              </label>
            </div>
            <label className="miniCheckLine">
              <input
                type="checkbox"
                checked={options.preserve_text_spacing}
                onChange={(event) => setOptions({ ...options, preserve_text_spacing: event.target.checked })}
              />
              保留文本中的空格
            </label>
          </div>
          <div className="buttonRow">
            <button onClick={cleanText} disabled={!text || busy}>
              <RefreshCw size={16} />
              清洗
            </button>
            <button onClick={previewLayout} disabled={!current || !text || busy}>
              <Layers size={16} />
              排版
            </button>
          </div>
        </section>

        <section className="panel">
          <div className="panelTitle">
            <SlidersHorizontal size={17} />
            <span>校准</span>
          </div>
          {current ? (
            <div className="controlGrid">
              <label>
                X mm
                <input type="number" step="0.1" value={current.calibration.offset_x_mm} onChange={(event) => patchCurrent({ calibration: { ...current.calibration, offset_x_mm: Number(event.target.value) } })} />
              </label>
              <label>
                Y mm
                <input type="number" step="0.1" value={current.calibration.offset_y_mm} onChange={(event) => patchCurrent({ calibration: { ...current.calibration, offset_y_mm: Number(event.target.value) } })} />
              </label>
              <label>
                X 缩放
                <input type="number" step="0.001" value={current.calibration.scale_x} onChange={(event) => patchCurrent({ calibration: { ...current.calibration, scale_x: Number(event.target.value) } })} />
              </label>
              <label>
                Y 缩放
                <input type="number" step="0.001" value={current.calibration.scale_y} onChange={(event) => patchCurrent({ calibration: { ...current.calibration, scale_y: Number(event.target.value) } })} />
              </label>
              <label>
                旋转
                <input type="number" step="0.05" value={current.calibration.rotation_deg} onChange={(event) => patchCurrent({ calibration: { ...current.calibration, rotation_deg: Number(event.target.value) } })} />
              </label>
              <label>
                字体
                <select value={currentFont.font_path || ""} onChange={(event) => patchCurrent({ font: { ...currentFont, font_path: event.target.value || null } })}>
                  <option value="">自动</option>
                  {fonts.map((font) => (
                    <option key={font.path} value={font.path} disabled={font.usable === false}>
                      {fontLabel(font)}
                    </option>
                  ))}
                </select>
              </label>
            </div>
          ) : null}
          {current ? (
            <div className="handwritingPanel">
              <div className="panelTitle compact">
                <SlidersHorizontal size={16} />
                <span>手写效果调参</span>
              </div>
              <div className="methodTabs" role="radiogroup" aria-label="字迹模拟方式">
                {handwritingMethods.map((method) => (
                  <button
                    key={method.value}
                    type="button"
                    role="radio"
                    aria-checked={currentFont.simulation_method === method.value}
                    className={currentFont.simulation_method === method.value ? "active" : ""}
                    onClick={() => patchCurrent({ font: { ...currentFont, simulation_method: method.value } })}
                  >
                    <span>{method.label}</span>
                    <small>{method.hint}</small>
                  </button>
                ))}
              </div>
              <div className="engineControlGrid">
                <label>
                  墨色
                  <input type="color" value={currentFont.ink_color} onChange={(event) => patchCurrent({ font: { ...currentFont, ink_color: event.target.value } })} />
                </label>
                <label>
                  纸张纹理
                  <select value={currentFont.paper_texture} onChange={(event) => patchCurrent({ font: { ...currentFont, paper_texture: event.target.value as typeof currentFont.paper_texture } })}>
                    <option value="none">关闭</option>
                    <option value="subtle">轻微</option>
                    <option value="fiber">纤维</option>
                  </select>
                </label>
                <label>
                  笔压
                  <input type="range" min={0} max={1} step={0.01} value={currentFont.pressure_variation} onChange={(event) => patchCurrent({ font: { ...currentFont, pressure_variation: Number(event.target.value) } })} />
                </label>
              </div>
              <div className="controlGrid">
                <label>
                  字号
                  <input type="number" min={0.45} max={1.05} step={0.01} value={currentFont.size_ratio} onChange={(event) => patchCurrent({ font: { ...currentFont, size_ratio: Number(event.target.value) } })} />
                </label>
                <label>
                  字间距
                  <input type="number" min={0.5} max={1.5} step={0.01} value={currentFont.char_spacing} onChange={(event) => patchCurrent({ font: { ...currentFont, char_spacing: Number(event.target.value) } })} />
                </label>
                <label>
                  行间距
                  <input type="number" min={0.75} max={1.35} step={0.01} value={currentFont.line_spacing} onChange={(event) => patchCurrent({ font: { ...currentFont, line_spacing: Number(event.target.value) } })} />
                </label>
                <label>
                  混乱程度
                  <input type="range" min={0} max={1} step={0.01} value={currentFont.chaos} onChange={(event) => patchCurrent({ font: { ...currentFont, chaos: Number(event.target.value) } })} />
                </label>
                <label>
                  左右不齐
                  <input type="number" min={0} max={0.4} step={0.01} value={currentFont.line_start_jitter} onChange={(event) => patchCurrent({ font: { ...currentFont, line_start_jitter: Number(event.target.value) } })} />
                </label>
                <label>
                  每行起伏
                  <input type="number" min={0} max={0.35} step={0.01} value={currentFont.line_wave} onChange={(event) => patchCurrent({ font: { ...currentFont, line_wave: Number(event.target.value) } })} />
                </label>
                <label>
                  行倾斜
                  <input type="number" min={0} max={8} step={0.1} value={currentFont.line_slant} onChange={(event) => patchCurrent({ font: { ...currentFont, line_slant: Number(event.target.value) } })} />
                </label>
                <label>
                  字旋转
                  <input type="number" min={0} max={8} step={0.1} value={currentFont.jitter_rotation} onChange={(event) => patchCurrent({ font: { ...currentFont, jitter_rotation: Number(event.target.value) } })} />
                </label>
              </div>
              <details className="fontPool">
                <summary>
                  字体跳变范围
                  <span>{currentFont.font_variant_paths.length ? `已选 ${currentFont.font_variant_paths.length} 个` : "默认内置手写池"}</span>
                </summary>
                <div className="fontPoolList">
                {fonts.map((font) => {
                  const checked = currentFont.font_variant_paths.includes(font.path);
                  const disabled = font.usable === false && !checked;
                  return (
                    <label key={font.path} className={disabled ? "fontPoolItem disabled" : "fontPoolItem"}>
                      <input
                        type="checkbox"
                        checked={checked}
                        disabled={disabled}
                        onChange={(event) => {
                          const next = event.target.checked
                            ? [...currentFont.font_variant_paths, font.path]
                            : currentFont.font_variant_paths.filter((path) => path !== font.path);
                          patchCurrent({ font: { ...currentFont, font_variant_paths: next } });
                        }}
                      />
                      {fontLabel(font)}
                    </label>
                  );
                })}
                </div>
              </details>
            </div>
          ) : null}
          <label className="checkLine">
            <input type="checkbox" checked={options.include_page_number} onChange={(event) => setOptions({ ...options, include_page_number: event.target.checked })} />
            页码数字
          </label>
          <label className="checkLine">
            <input type="checkbox" checked={showBackground} onChange={(event) => setShowBackground(event.target.checked)} />
            背景
          </label>
          <label className="checkLine">
            <input type="checkbox" checked={showGrid} onChange={(event) => setShowGrid(event.target.checked)} />
            格线
          </label>
          <div className="buttonRow">
            <button onClick={exportCalibration} disabled={!current || busy}>
              <Printer size={16} />
              校准页
            </button>
            <button onClick={() => exportPdf("preview")} disabled={!canExport || busy}>
              <Download size={16} />
              预览
            </button>
            <button onClick={() => exportPdf("print")} disabled={!canExport || busy}>
              <Download size={16} />
              打印
            </button>
          </div>
          {lastOutput ? (
            <a className="outputLink" href={lastOutput.url} target="_blank" rel="noreferrer">
              {lastOutput.label}
            </a>
          ) : null}
        </section>
        {error ? <div className="errorBox">{error}</div> : null}
      </aside>

      <section className="workspace">
        <header className="topbar">
          <div>
            <strong>{current?.name || "未选择模板"}</strong>
            <span>{stats}</span>
          </div>
          <div className="pageSwitch">
            <button disabled={!layout || pageIndex === 0} onClick={() => setPageIndex((value) => Math.max(0, value - 1))}>
              上页
            </button>
            <span>{layout ? `${pageIndex + 1}/${layout.pages.length}` : "0/0"}</span>
            <button disabled={!layout || pageIndex >= (layout.pages.length || 1) - 1} onClick={() => setPageIndex((value) => Math.min((layout?.pages.length || 1) - 1, value + 1))}>
              下页
            </button>
          </div>
        </header>

        <div className="canvasGrid">
          <div className="stageWrap">
            <TemplateCanvas
              template={current}
              mode={mode}
              rectifiedUrl={rectifiedUrl}
              showBackground={showBackground}
              showGrid={showGrid}
              gridOverride={
                gridPreview && current?.grid
                  ? {
                      ...current.grid,
                      horizontal_lines: gridPreview.horizontal_lines,
                      vertical_lines: gridPreview.vertical_lines,
                      row_bands: gridPreview.row_bands
                    }
                  : null
              }
              activePoint={activePoint}
              onActivePointChange={setActivePoint}
              onChange={patchCurrent}
            />
          </div>
          <div className="previewWrap">
              <LayoutPreview template={current} page={selectedPage} showBackground={showBackground} backgroundUrl={rectifiedUrl} nativePreviewUrl={nativePreviewUrl} fonts={fonts} />
          </div>
        </div>
      </section>
    </main>
  );
}
