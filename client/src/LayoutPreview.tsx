import { assetUrl } from "./api";
import type { FontOption, LayoutPage, PaperTemplate } from "./types";

const PROJECT_VARIANT_NAMES = ["LXGWWenKai-Regular.ttf", "LXGWWenKai-Light.ttf", "LXGWWenKai-Medium.ttf"];
const DEFAULT_HANDWRITING_NAMES = ["LXGWWenKai-Regular.ttf", "MaShanZheng-Regular.ttf", "LongCang-Regular.ttf"];

const FONT_VARIANTS = [
  '"LXGW WenKai PaperHand Regular", "STXingkai", "KaiTi", "SimKai", serif',
  '"Ma Shan Zheng PaperHand", "STXingkai", "KaiTi", "SimKai", serif',
  '"Long Cang PaperHand", "STXingkai", "KaiTi", "SimKai", serif'
];

interface Props {
  template: PaperTemplate | null;
  page?: LayoutPage;
  showBackground: boolean;
  backgroundUrl?: string | null;
  nativePreviewUrl?: string | null;
  fonts?: FontOption[];
}

function fileName(path: string) {
  return path.replace(/\\/g, "/").split("/").pop() || path;
}

function cssFormat(font: FontOption) {
  if (font.format === "ttf") return ' format("truetype")';
  if (font.format === "otf") return ' format("opentype")';
  return "";
}

function byPath(fonts: FontOption[]) {
  return new Map(fonts.map((font) => [font.path, font]));
}

function byName(fonts: FontOption[]) {
  const result = new Map<string, FontOption>();
  fonts.forEach((font) => result.set(fileName(font.path), font));
  return result;
}

function usablePreviewFont(font?: FontOption | null) {
  return font && font.url && font.usable !== false && font.previewable !== false ? font : null;
}

function resolvePreviewFonts(template: PaperTemplate, fonts: FontOption[]) {
  const pathMap = byPath(fonts);
  const nameMap = byName(fonts);
  const selectedVariants = template.font.font_variant_paths
    .map((path) => usablePreviewFont(pathMap.get(path)))
    .filter((font): font is FontOption => Boolean(font));
  if (selectedVariants.length) return selectedVariants;

  if (!template.font.font_path) {
    const defaultMix = DEFAULT_HANDWRITING_NAMES.map((name) => usablePreviewFont(nameMap.get(name))).filter((font): font is FontOption => Boolean(font));
    if (defaultMix.length) return defaultMix;
  }

  const selected = usablePreviewFont(pathMap.get(template.font.font_path || ""));
  if (selected && PROJECT_VARIANT_NAMES.includes(fileName(selected.path))) {
    const projectVariants = PROJECT_VARIANT_NAMES.map((name) => usablePreviewFont(nameMap.get(name))).filter((font): font is FontOption => Boolean(font));
    if (projectVariants.length) return projectVariants;
  }
  if (selected) return [selected];

  return DEFAULT_HANDWRITING_NAMES.map((name) => usablePreviewFont(nameMap.get(name))).filter((font): font is FontOption => Boolean(font));
}

function fontFaceCss(fonts: FontOption[]) {
  return fonts
    .map(
      (font, index) => `
@font-face {
  font-family: "PaperHandPreview${index}";
  src: url(${JSON.stringify(assetUrl(font.url))})${cssFormat(font)};
  font-weight: 400;
  font-style: normal;
  font-display: block;
}`
    )
    .join("\n");
}

function hexToRgb(value: string) {
  const match = /^#?([0-9a-fA-F]{6})$/.exec(value || "");
  if (!match) return [48, 52, 59];
  const raw = match[1];
  return [parseInt(raw.slice(0, 2), 16), parseInt(raw.slice(2, 4), 16), parseInt(raw.slice(4, 6), 16)];
}

function inkColor(hex: string, ink: number) {
  if (/^#?000000$/i.test(hex || "")) return "rgb(0, 0, 0)";
  const factor = Math.max(0.45, Math.min(1.35, ink / 58));
  const [r, g, b] = hexToRgb(hex);
  return `rgb(${Math.round(r * factor)}, ${Math.round(g * factor)}, ${Math.round(b * factor)})`;
}

export function LayoutPreview({ template, page, showBackground, backgroundUrl, nativePreviewUrl, fonts = [] }: Props) {
  if (!template || !page) {
    return <div className="previewBlank">生成排版后显示页面</div>;
  }

  const ratio = template.paper_size_mm.height / template.paper_size_mm.width;
  const width = 420;
  const height = width * ratio;
  const handwritingScale = (item: LayoutPage["chars"][number]) => {
    const innerCell = Math.max(0.001, Math.min(item.width, item.height));
    const relativeSize = item.font_size ? item.font_size / innerCell : 0.74;
    return Math.max(9, Math.min(24, item.height * height * relativeSize * 1.18));
  };
  const previewFonts = resolvePreviewFonts(template, fonts);
  const dynamicFontFace = fontFaceCss(previewFonts);
  const previewMode = template.font.simulation_method || "paperhand";
  const previewFamily = (variant: number) => {
    if (previewFonts.length) {
      return `"PaperHandPreview${variant % previewFonts.length}", "LXGW WenKai PaperHand Regular", "STXingkai", "KaiTi", "SimKai", serif`;
    }
    return FONT_VARIANTS[variant % FONT_VARIANTS.length];
  };

  return (
    <div className="previewPage" style={{ width, height }}>
      {showBackground && (backgroundUrl || template.rectified_asset_url || template.asset_url) ? (
        <img src={backgroundUrl || `${import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000"}${template.rectified_asset_url || template.asset_url}`} alt="" />
      ) : null}
      <div className="previewWriting">
        <style>{dynamicFontFace}</style>
        {nativePreviewUrl ? <img className="previewNativeLayer" src={assetUrl(nativePreviewUrl)} alt="" /> : null}
        {!nativePreviewUrl && page.chars.map((item, index) => (
          <span
            key={`${item.page}-${index}`}
            className={`previewChar previewChar-${previewMode}`}
            style={{
              left: `${item.x * 100}%`,
              top: `${item.y * 100}%`,
              width: `${item.width * 100}%`,
              height: `${item.height * 100}%`,
              transform: `rotate(${item.rotation}deg)`,
              color: inkColor(template.font.ink_color, item.ink),
              fontSize: `${handwritingScale(item)}px`,
              fontFamily: previewFamily(item.font_variant)
            }}
          >
            {item.char}
          </span>
        ))}
      </div>
    </div>
  );
}
