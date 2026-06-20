import { Circle, Group, Image as KonvaImage, Layer, Line, Rect as KonvaRect, Stage, Text } from "react-konva";
import { assetUrl } from "./api";
import { clamp, useImage } from "./hooks";
import type { PaperTemplate, Point, Rect } from "./types";

type CalibrationMode = "paper" | "writing";

interface Props {
  template: PaperTemplate | null;
  mode: CalibrationMode;
  rectifiedUrl?: string | null;
  showBackground: boolean;
  showGrid: boolean;
  gridOverride?: PaperTemplate["grid"] | null;
  activePoint: number;
  onActivePointChange: (index: number) => void;
  onChange: (patch: Partial<PaperTemplate>) => void;
}

const STAGE_WIDTH = 860;
const STAGE_HEIGHT = 980;

function defaultPaperCorners(): Point[] {
  return [
    { x: 0.04, y: 0.04 },
    { x: 0.96, y: 0.04 },
    { x: 0.96, y: 0.96 },
    { x: 0.04, y: 0.96 }
  ];
}

export function defaultWritingQuad(): Point[] {
  return [
    { x: 0.14, y: 0.18 },
    { x: 0.86, y: 0.18 },
    { x: 0.86, y: 0.92 },
    { x: 0.14, y: 0.92 }
  ];
}

function quadBounds(points: Point[]): Rect {
  const xs = points.map((point) => point.x);
  const ys = points.map((point) => point.y);
  const left = Math.min(...xs);
  const top = Math.min(...ys);
  const right = Math.max(...xs);
  const bottom = Math.max(...ys);
  return { x: left, y: top, width: right - left, height: bottom - top };
}

function evenLines(count: number) {
  return Array.from({ length: count + 1 }, (_, index) => index / count);
}

function normalizeLines(lines: number[], count: number) {
  return lines.length === count + 1 ? lines : evenLines(count);
}

export function TemplateCanvas({
  template,
  mode,
  rectifiedUrl,
  showBackground,
  showGrid,
  gridOverride,
  activePoint,
  onActivePointChange,
  onChange
}: Props) {
  const sourceUrl = mode === "writing" && rectifiedUrl ? rectifiedUrl : assetUrl(template?.asset_url);
  const image = useImage(sourceUrl);

  if (!template) {
    return (
      <div className="emptyCanvas">
        <span>上传稿纸后开始标定</span>
      </div>
    );
  }
  const paperTemplate = template;

  const imageWidth = mode === "writing" ? image?.width || paperTemplate.image_width || 1000 : paperTemplate.image_width || image?.width || 1000;
  const imageHeight = mode === "writing" ? image?.height || paperTemplate.image_height || 1400 : paperTemplate.image_height || image?.height || 1400;
  const scale = Math.min(STAGE_WIDTH / imageWidth, STAGE_HEIGHT / imageHeight);
  const drawWidth = imageWidth * scale;
  const drawHeight = imageHeight * scale;
  const offsetX = (STAGE_WIDTH - drawWidth) / 2;
  const offsetY = (STAGE_HEIGHT - drawHeight) / 2;

  const currentPoints = mode === "paper" ? (paperTemplate.corners.length === 4 ? paperTemplate.corners : defaultPaperCorners()) : (paperTemplate.writing_quad?.length === 4 ? paperTemplate.writing_quad : defaultWritingQuad());
  const helperText =
    mode === "paper"
      ? "在原图上依次点选纸张四角：左上、右上、右下、左下"
      : "在矫正后的纸张上依次点选书写区域四角：左上、右上、右下、左下";

  const toStage = (point: Point) => ({
    x: offsetX + point.x * drawWidth,
    y: offsetY + point.y * drawHeight
  });

  const fromStage = (x: number, y: number) => ({
    x: clamp((x - offsetX) / drawWidth),
    y: clamp((y - offsetY) / drawHeight)
  });

  function patchPoints(points: Point[]) {
    if (mode === "paper") {
      onChange({ corners: points });
    } else {
      onChange({ writing_quad: points, writing_area: quadBounds(points) });
    }
  }

  function setPoint(index: number, point: Point) {
    const next = [...currentPoints];
    next[index] = point;
    patchPoints(next);
    onActivePointChange((index + 1) % 4);
  }

  function resetPoints() {
    patchPoints(mode === "paper" ? defaultPaperCorners() : defaultWritingQuad());
    onActivePointChange(0);
  }

  function resetGrid() {
    if (!paperTemplate.grid) return;
    onChange({
      grid: {
        ...paperTemplate.grid,
        horizontal_lines: evenLines(paperTemplate.grid.rows),
        vertical_lines: evenLines(paperTemplate.grid.cols)
      }
    });
  }

  function updateGridLine(axis: "h" | "v", index: number, stageValue: number) {
    if (!paperTemplate.grid || !bounds) return;
    const source = axis === "h" ? normalizeLines(paperTemplate.grid.horizontal_lines, rows) : normalizeLines(paperTemplate.grid.vertical_lines, cols);
    const next = [...source];
    const raw =
      axis === "h"
        ? (stageValue - (offsetY + bounds.y * drawHeight)) / (bounds.height * drawHeight)
        : (stageValue - (offsetX + bounds.x * drawWidth)) / (bounds.width * drawWidth);
    const min = index === 0 ? 0 : next[index - 1] + 0.002;
    const max = index === next.length - 1 ? 1 : next[index + 1] - 0.002;
    next[index] = clamp(raw, min, max);
    onChange({
      grid: {
        ...paperTemplate.grid,
        horizontal_lines: axis === "h" ? next : normalizeLines(paperTemplate.grid.horizontal_lines, rows),
        vertical_lines: axis === "v" ? next : normalizeLines(paperTemplate.grid.vertical_lines, cols)
      }
    });
  }

  const bounds = mode === "writing" ? quadBounds(currentPoints) : null;
  const grid = gridOverride || paperTemplate.grid;
  const rows = grid?.rows || 18;
  const cols = grid?.cols || 20;
  const hLines = normalizeLines(grid?.horizontal_lines || [], rows);
  const vLines = normalizeLines(grid?.vertical_lines || [], cols);
  const displayHLines =
    paperTemplate.type === "double_grid" && grid?.row_bands?.length
      ? grid.row_bands.flatMap((band) => (band.length === 2 ? [band[0], band[1]] : []))
      : hLines;

  return (
    <div className="canvasStack">
      <div className="canvasToolbar">
        <span>{helperText}</span>
        <div className="canvasToolbarActions">
          {mode === "writing" && template.grid ? (
            <button type="button" className="miniButton" onClick={resetGrid}>
              均分网格
            </button>
          ) : null}
          <button type="button" className="miniButton" onClick={resetPoints}>
            重选四点
          </button>
        </div>
      </div>
      <Stage
        width={STAGE_WIDTH}
        height={STAGE_HEIGHT}
        className="paperStage"
        onMouseDown={(event) => {
          if (event.target !== event.target.getStage()) return;
          const pointer = event.target.getStage()?.getPointerPosition();
          if (!pointer) return;
          setPoint(activePoint, fromStage(pointer.x, pointer.y));
        }}
      >
        <Layer>
          <KonvaRect x={0} y={0} width={STAGE_WIDTH} height={STAGE_HEIGHT} fill="#f6f4ed" />
          {image && showBackground ? (
            <KonvaImage
              image={image}
              x={offsetX}
              y={offsetY}
              width={drawWidth}
              height={drawHeight}
              onMouseDown={(event) => {
                const stage = event.target.getStage();
                const pointer = stage?.getPointerPosition();
                if (!pointer) return;
                setPoint(activePoint, fromStage(pointer.x, pointer.y));
              }}
            />
          ) : (
            <KonvaRect
              x={offsetX}
              y={offsetY}
              width={drawWidth}
              height={drawHeight}
              fill="#fff"
              stroke="#b8b1a3"
              onMouseDown={(event) => {
                const stage = event.target.getStage();
                const pointer = stage?.getPointerPosition();
                if (!pointer) return;
                setPoint(activePoint, fromStage(pointer.x, pointer.y));
              }}
            />
          )}

          <Line
            points={currentPoints.flatMap((point) => {
              const p = toStage(point);
              return [p.x, p.y];
            })}
            closed
            stroke={mode === "paper" ? "#1e5b64" : "#c43b46"}
            strokeWidth={2}
            dash={mode === "paper" ? [7, 6] : []}
            fill={mode === "writing" ? "rgba(196, 59, 70, 0.08)" : undefined}
          />

          {mode === "writing" && showGrid && bounds
            ? displayHLines.map((line, index) => {
                const x1 = offsetX + bounds.x * drawWidth;
                const x2 = offsetX + (bounds.x + bounds.width) * drawWidth;
                const y = offsetY + (bounds.y + bounds.height * line) * drawHeight;
                return (
                  <Line
                    key={`h-${index}`}
                    points={[x1, y, x2, y]}
                    stroke="#2b7884"
                    strokeWidth={index === 0 || index === displayHLines.length - 1 ? 1.3 : 0.7}
                    opacity={0.74}
                  />
                );
              })
            : null}
          {mode === "writing" && showGrid && bounds
            ? vLines.map((line, index) => {
                const x = offsetX + (bounds.x + bounds.width * line) * drawWidth;
                const y1 = offsetY + bounds.y * drawHeight;
                const y2 = offsetY + (bounds.y + bounds.height) * drawHeight;
                return (
                  <Line
                    key={`v-${index}`}
                    points={[x, y1, x, y2]}
                    stroke="#2b7884"
                    strokeWidth={index === 0 || index === vLines.length - 1 ? 1.3 : 0.7}
                    opacity={0.74}
                  />
                );
              })
            : null}

          {mode === "writing" && showGrid && bounds
            ? hLines.map((line, index) => {
                const x = offsetX + bounds.x * drawWidth - 12;
                const y = offsetY + (bounds.y + bounds.height * line) * drawHeight;
                return (
                  <Circle
                    key={`hh-${index}`}
                    x={x}
                    y={y}
                    radius={index === 0 || index === hLines.length - 1 ? 6 : 4}
                    fill="#ffffff"
                    stroke="#2b7884"
                    strokeWidth={2}
                    draggable
                    dragBoundFunc={(pos) => ({ x, y: pos.y })}
                    onDragMove={(event) => updateGridLine("h", index, event.target.y())}
                  />
                );
              })
            : null}

          {mode === "writing" && showGrid && bounds
            ? vLines.map((line, index) => {
                const x = offsetX + (bounds.x + bounds.width * line) * drawWidth;
                const y = offsetY + bounds.y * drawHeight - 12;
                return (
                  <Circle
                    key={`vh-${index}`}
                    x={x}
                    y={y}
                    radius={index === 0 || index === vLines.length - 1 ? 6 : 4}
                    fill="#ffffff"
                    stroke="#2b7884"
                    strokeWidth={2}
                    draggable
                    dragBoundFunc={(pos) => ({ x: pos.x, y })}
                    onDragMove={(event) => updateGridLine("v", index, event.target.x())}
                  />
                );
              })
            : null}

          {currentPoints.map((point, index) => {
            const p = toStage(point);
            const active = index === activePoint;
            return (
              <Group key={index}>
                <Circle
                  x={p.x}
                  y={p.y}
                  radius={active ? 10 : 8}
                  fill={active ? "#f6c95f" : "#ffffff"}
                  stroke={mode === "paper" ? "#1e5b64" : "#c43b46"}
                  strokeWidth={active ? 3 : 2}
                  draggable
                  onClick={() => onActivePointChange(index)}
                  onTap={() => onActivePointChange(index)}
                  onDragMove={(event) => {
                    const next = [...currentPoints];
                    next[index] = fromStage(event.target.x(), event.target.y());
                    patchPoints(next);
                  }}
                />
                <Text x={p.x + 12} y={p.y - 20} text={`${index + 1}`} fill="#21313a" fontSize={14} fontStyle="bold" />
              </Group>
            );
          })}
        </Layer>
      </Stage>
    </div>
  );
}
