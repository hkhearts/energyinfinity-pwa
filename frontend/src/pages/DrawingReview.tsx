import React, { useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Maximize2,
  RotateCw,
  Ruler,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import type {
  BuildingPlanModel,
  CadCalibratePayload,
  GeometrySourceState,
  Point2D,
  RoofType,
  WallSegment,
} from '../types/cad';
import type { StructuredBillData } from '../types/solariq';
import { formatDimension } from '../utils/format';

interface DrawingReviewProps {
  plan: BuildingPlanModel;
  billData?: StructuredBillData | null;
  isSubmitting: boolean;
  errorMessage: string | null;
  onSelectPage?: (pageIndex: number) => void;
  onConfirmAndReconstruct: (payload: CadCalibratePayload) => void;
  onUploadBillFromReview?: () => void;
  onBack: () => void;
}

const STATE_COLOR: Record<GeometrySourceState, { stroke: string; fill: string; label: string }> = {
  confirmed: { stroke: '#065F46', fill: 'rgba(16, 185, 129, 0.14)', label: 'Confirmed' },
  ai_detected: { stroke: '#059669', fill: 'rgba(110, 231, 183, 0.12)', label: 'AI-Detected' },
  uncertain: { stroke: '#D97706', fill: 'rgba(251, 191, 36, 0.16)', label: 'Uncertain' },
  user_corrected: { stroke: '#2563EB', fill: 'rgba(59, 130, 246, 0.14)', label: 'User-Corrected' },
};

export const DrawingReview: React.FC<DrawingReviewProps> = ({
  plan,
  billData,
  isSubmitting,
  errorMessage,
  onSelectPage,
  onConfirmAndReconstruct,
  onUploadBillFromReview,
  onBack,
}) => {
  const [zoom, setZoom] = useState(1);
  const [rotationDeg, setRotationDeg] = useState(0);
  const [pan, setPan] = useState<{ x: number; y: number }>({ x: 0, y: 0 });
  const [dragging, setDragging] = useState<{ startX: number; startY: number; origX: number; origY: number } | null>(null);

  const [widthM, setWidthM] = useState<string>(plan.building_width_m.toFixed(2));
  const [lengthM, setLengthM] = useState<string>(plan.building_length_m.toFixed(2));
  const [heightM, setHeightM] = useState<string>(plan.building_height_m.toFixed(2));
  const [floorCount, setFloorCount] = useState<number>(plan.floor_count || 1);
  const [roofType, setRoofType] = useState<RoofType>(plan.roof_regions[0]?.roof_type ?? 'flat');
  const [parapetM, setParapetM] = useState<string>(
    String(plan.roof_regions[0]?.parapet_height_m ?? 0.9),
  );
  const [displayUnit, setDisplayUnit] = useState<'m' | 'cm' | 'ft'>(
    plan.source_unit === 'ft' || plan.source_unit === 'in' ? 'ft' : 'm',
  );

  // Selected wall editing
  const [selectedWallId, setSelectedWallId] = useState<string | null>(null);
  const [wallCorrections, setWallCorrections] = useState<Record<string, number>>({});

  // 2-Point Calibration Tool
  const [calibrationActive, setCalibrationActive] = useState(false);
  const [calibP1, setCalibP1] = useState<Point2D | null>(null);
  const [calibP2, setCalibP2] = useState<Point2D | null>(null);
  const [calibDistanceM, setCalibDistanceM] = useState<string>('10.0');
  const svgRef = useRef<SVGSVGElement | null>(null);

  const pw = plan.preview_width_px || 900;
  const ph = plan.preview_height_px || 680;
  const [ox, oy] = plan.metric_origin_in_preview_px;
  const pxPerM = plan.preview_px_per_meter || 40;

  const toPreviewPx = (pt: Point2D): Point2D => ({
    x: ox + pt.x * pxPerM,
    y: oy - pt.y * pxPerM,
  });

  const selectedWall: WallSegment | undefined = useMemo(
    () => plan.walls.find((w) => w.id === selectedWallId),
    [plan.walls, selectedWallId],
  );

  const totalRoofArea = useMemo(
    () => plan.roof_regions.reduce((acc, r) => acc + r.gross_area_sqm, 0),
    [plan.roof_regions],
  );

  const handleSvgClick = (e: React.MouseEvent<SVGSVGElement>) => {
    if (!calibrationActive || !svgRef.current) return;
    const rect = svgRef.current.getBoundingClientRect();
    const pxX = ((e.clientX - rect.left) / rect.width) * pw;
    const pxY = ((e.clientY - rect.top) / rect.height) * ph;
    const pt = { x: Math.round(pxX * 10) / 10, y: Math.round(pxY * 10) / 10 };

    if (!calibP1 || (calibP1 && calibP2)) {
      setCalibP1(pt);
      setCalibP2(null);
    } else {
      setCalibP2(pt);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const parsedW = Number(widthM);
    const parsedL = Number(lengthM);
    const parsedH = Number(heightM);
    const parsedP = Number(parapetM);
    const parsedCalibDist = Number(calibDistanceM);

    const payload: CadCalibratePayload = {
      plan,
      confirmed_width_m: Number.isFinite(parsedW) && parsedW > 0 ? parsedW : undefined,
      confirmed_length_m: Number.isFinite(parsedL) && parsedL > 0 ? parsedL : undefined,
      confirmed_height_m: Number.isFinite(parsedH) && parsedH >= 1.8 ? parsedH : undefined,
      floor_count: floorCount,
      roof_type: roofType,
      parapet_height_m: Number.isFinite(parsedP) && parsedP >= 0 ? parsedP : undefined,
      calibration_line:
        calibP1 && calibP2 && Number.isFinite(parsedCalibDist) && parsedCalibDist > 0.1
          ? { p1_px: calibP1, p2_px: calibP2, real_distance_m: parsedCalibDist }
          : undefined,
      wall_corrections: Object.entries(wallCorrections).map(([wall_id, new_length_m]) => ({
        wall_id,
        new_length_m,
      })),
      user_confirmed: true,
    };
    onConfirmAndReconstruct(payload);
  };

  return (
    <div className="min-h-screen bg-slate-50 pb-12">
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={onBack}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
            >
              <ArrowLeft className="h-3.5 w-3.5" />
              <span>Back</span>
            </button>
            <div>
              <h1 className="text-base font-bold text-slate-900">Drawing Review &amp; Calibration</h1>
              <p className="text-xs text-slate-500 truncate max-w-[240px] sm:max-w-md">
                {plan.filename} ({plan.source_format.toUpperCase()} | Source Unit: {plan.source_unit})
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span
              className={`rounded-full px-3 py-1 text-xs font-semibold ${
                plan.scale_calibrated
                  ? 'bg-solar-50 text-solar-800 border border-solar-200'
                  : 'bg-amber-50 text-amber-800 border border-amber-200'
              }`}
            >
              {plan.scale_calibrated
                ? `Scale Calibrated (${Math.round(plan.overall_confidence * 100)}%)`
                : 'Scale Calibration Required'}
            </span>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 pt-5 space-y-5">
        {/* Classification & Warnings */}
        <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-card flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <p className="text-xs font-bold uppercase tracking-wider text-solar-800">
              Document Classification: {plan.classification.replace(/_/g, ' ')}
            </p>
            <p className="mt-0.5 text-sm text-slate-700">{plan.classification_note}</p>
          </div>
          {!billData && onUploadBillFromReview && (
            <button
              type="button"
              onClick={onUploadBillFromReview}
              className="shrink-0 rounded-xl border border-solar-300 bg-solar-50 px-3.5 py-2 text-xs font-semibold text-solar-900 hover:bg-solar-100"
            >
              Optional: Connect Electricity Bill
            </button>
          )}
        </div>

        {(plan.warnings.length > 0 || plan.conflicts.length > 0) && (
          <div className="rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900 space-y-2">
            <div className="flex items-center gap-2 font-semibold">
              <AlertTriangle className="h-4 w-4 text-amber-700" />
              <span>Review Detected Assumptions &amp; Conflicts</span>
            </div>
            <ul className="list-disc pl-5 text-xs space-y-1 text-amber-800">
              {plan.warnings.map((w, i) => (
                <li key={`w-${i}`}>{w}</li>
              ))}
              {plan.conflicts.map((c) => (
                <li key={c.id}>
                  <strong>Dimension Conflict:</strong> {c.description}
                </li>
              ))}
            </ul>
          </div>
        )}

        {errorMessage && (
          <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
            {errorMessage}
          </div>
        )}

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {/* Left: Interactive Drawing Viewer & Overlay */}
          <section className="lg:col-span-8 rounded-2xl border border-slate-200 bg-white p-4 shadow-card flex flex-col gap-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => setZoom((z) => Math.min(3.5, Number((z + 0.25).toFixed(2))))}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  <ZoomIn className="h-3.5 w-3.5" /> Zoom In
                </button>
                <button
                  type="button"
                  onClick={() => setZoom((z) => Math.max(0.5, Number((z - 0.25).toFixed(2))))}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  <ZoomOut className="h-3.5 w-3.5" /> Zoom Out
                </button>
                <button
                  type="button"
                  onClick={() => setRotationDeg((r) => (r + 90) % 360)}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  <RotateCw className="h-3.5 w-3.5" /> Rotate
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setZoom(1);
                    setRotationDeg(0);
                    setPan({ x: 0, y: 0 });
                  }}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                >
                  <Maximize2 className="h-3.5 w-3.5" /> Reset
                </button>
              </div>

              <button
                type="button"
                onClick={() => {
                  setCalibrationActive((v) => !v);
                  setCalibP1(null);
                  setCalibP2(null);
                }}
                className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                  calibrationActive
                    ? 'bg-solar-800 text-white'
                    : 'border border-solar-300 bg-solar-50 text-solar-900 hover:bg-solar-100'
                }`}
              >
                <Ruler className="h-3.5 w-3.5" />
                <span>{calibrationActive ? 'Cancel Calibration' : '2-Point Scale Calibrate'}</span>
              </button>
            </div>

            {calibrationActive && (
              <div className="rounded-xl border border-solar-200 bg-solar-50 px-3.5 py-2.5 text-xs text-solar-900 flex flex-wrap items-center justify-between gap-2">
                <span>
                  {!calibP1
                    ? 'Click Point 1 on a known wall or edge in the drawing below.'
                    : !calibP2
                      ? 'Now click Point 2 at the other end of that known measurement.'
                      : 'Reference span selected! Enter its real-world distance in metres:'}
                </span>
                {calibP1 && calibP2 && (
                  <div className="flex items-center gap-2">
                    <input
                      type="number"
                      step="0.1"
                      min="0.2"
                      value={calibDistanceM}
                      onChange={(e) => setCalibDistanceM(e.target.value)}
                      className="w-24 rounded-lg border border-solar-300 bg-white px-2 py-1 text-xs font-semibold"
                    />
                    <span className="font-semibold">m</span>
                  </div>
                )}
              </div>
            )}

            {/* Multi-page PDF selector if > 1 page */}
            {plan.pages.length > 1 && onSelectPage && (
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="font-semibold text-slate-600">Select Drawing Sheet:</span>
                {plan.pages.map((pg) => (
                  <button
                    key={pg.page_index}
                    type="button"
                    onClick={() => onSelectPage(pg.page_index)}
                    className={`rounded-lg px-2.5 py-1 font-medium border ${
                      pg.page_index === plan.selected_page_index
                        ? 'border-solar-700 bg-solar-800 text-white'
                        : 'border-slate-200 bg-slate-50 text-slate-700 hover:bg-slate-100'
                    }`}
                  >
                    {pg.label}
                  </button>
                ))}
              </div>
            )}

            {/* Viewport */}
            <div
              className="relative h-[430px] sm:h-[520px] w-full overflow-hidden rounded-xl border border-slate-200 bg-slate-100 select-none"
              onPointerDown={(e) => {
                if (calibrationActive) return;
                setDragging({ startX: e.clientX, startY: e.clientY, origX: pan.x, origY: pan.y });
              }}
              onPointerMove={(e) => {
                if (!dragging) return;
                setPan({
                  x: dragging.origX + (e.clientX - dragging.startX),
                  y: dragging.origY + (e.clientY - dragging.startY),
                });
              }}
              onPointerUp={() => setDragging(null)}
              onPointerLeave={() => setDragging(null)}
            >
              <div
                className="flex h-full w-full items-center justify-center transition-transform duration-75"
                style={{
                  transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom}) rotate(${rotationDeg}deg)`,
                  cursor: calibrationActive ? 'crosshair' : dragging ? 'grabbing' : 'grab',
                }}
              >
                <div className="relative" style={{ width: '100%', maxWidth: `${pw}px`, aspectRatio: `${pw} / ${ph}` }}>
                  {plan.preview_image_data_url && (
                    <img
                      src={plan.preview_image_data_url}
                      alt="Uploaded architectural plan"
                      className="h-full w-full object-contain pointer-events-none"
                    />
                  )}

                  <svg
                    ref={svgRef}
                    viewBox={`0 0 ${pw} ${ph}`}
                    onClick={handleSvgClick}
                    className="absolute inset-0 h-full w-full"
                  >
                    {/* Roof Regions */}
                    {plan.roof_regions.map((rr) => {
                      const st = STATE_COLOR[rr.source_state];
                      const pts = rr.polygon.map((p) => {
                        const px = toPreviewPx(p);
                        return `${px.x},${px.y}`;
                      });
                      return (
                        <polygon
                          key={rr.id}
                          points={pts.join(' ')}
                          fill={st.fill}
                          stroke={st.stroke}
                          strokeWidth={2.5}
                          strokeDasharray={rr.source_state === 'ai_detected' ? '6 4' : undefined}
                        />
                      );
                    })}

                    {/* Rooftop Obstructions */}
                    {plan.structural_elements
                      .filter((el) => el.on_roof)
                      .map((el) => {
                        const pts = el.polygon.map((p) => {
                          const px = toPreviewPx(p);
                          return `${px.x},${px.y}`;
                        });
                        return (
                          <polygon
                            key={el.id}
                            points={pts.join(' ')}
                            fill="rgba(220, 38, 38, 0.22)"
                            stroke="#B91C1C"
                            strokeWidth={2}
                          />
                        );
                      })}

                    {/* Clickable Walls */}
                    {plan.walls.map((w) => {
                      const p1 = toPreviewPx(w.start);
                      const p2 = toPreviewPx(w.end);
                      const isSel = w.id === selectedWallId;
                      const st = STATE_COLOR[wallCorrections[w.id] ? 'user_corrected' : w.source_state];
                      return (
                        <line
                          key={w.id}
                          x1={p1.x}
                          y1={p1.y}
                          x2={p2.x}
                          y2={p2.y}
                          stroke={isSel ? '#2563EB' : st.stroke}
                          strokeWidth={isSel ? 5 : w.is_exterior ? 3.5 : 2}
                          className="cursor-pointer"
                          onClick={(ev) => {
                            if (calibrationActive) return;
                            ev.stopPropagation();
                            setSelectedWallId(w.id);
                          }}
                        />
                      );
                    })}

                    {/* Calibration Line */}
                    {calibP1 && <circle cx={calibP1.x} cy={calibP1.y} r={6} fill="#065F46" stroke="#fff" strokeWidth={2} />}
                    {calibP2 && <circle cx={calibP2.x} cy={calibP2.y} r={6} fill="#065F46" stroke="#fff" strokeWidth={2} />}
                    {calibP1 && calibP2 && (
                      <line
                        x1={calibP1.x}
                        y1={calibP1.y}
                        x2={calibP2.x}
                        y2={calibP2.y}
                        stroke="#065F46"
                        strokeWidth={3}
                        strokeDasharray="6 3"
                      />
                    )}
                  </svg>
                </div>
              </div>
            </div>

            {/* Visual Legend */}
            <div className="flex flex-wrap items-center gap-4 text-xs text-slate-600 pt-1">
              {Object.entries(STATE_COLOR).map(([key, cfg]) => (
                <div key={key} className="flex items-center gap-1.5">
                  <span
                    className="inline-block h-3 w-3 rounded-sm border"
                    style={{ borderColor: cfg.stroke, backgroundColor: cfg.fill }}
                  />
                  <span>{cfg.label}</span>
                </div>
              ))}
              <div className="flex items-center gap-1.5">
                <span className="inline-block h-3 w-3 rounded-sm border border-red-700 bg-red-200" />
                <span>Roof Obstruction</span>
              </div>
            </div>
          </section>

          {/* Right: Measurements & Calibration Form */}
          <form onSubmit={handleSubmit} className="lg:col-span-4 space-y-4">
            <div className="rounded-2xl border border-slate-200 bg-white p-5 shadow-card space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-bold text-slate-900">Building Dimensions</h2>
                <div className="flex rounded-lg border border-slate-200 p-0.5 text-[11px] font-semibold">
                  {(['m', 'cm', 'ft'] as const).map((u) => (
                    <button
                      key={u}
                      type="button"
                      onClick={() => setDisplayUnit(u)}
                      className={`rounded-md px-2 py-0.5 ${
                        displayUnit === u ? 'bg-solar-800 text-white' : 'text-slate-600'
                      }`}
                    >
                      {u}
                    </button>
                  ))}
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3 text-xs">
                <div className="rounded-xl bg-slate-50 p-3 border border-slate-100">
                  <span className="text-slate-500">Detected Width</span>
                  <p className="mt-0.5 font-bold text-slate-900">
                    {formatDimension(plan.building_width_m, displayUnit)}
                  </p>
                </div>
                <div className="rounded-xl bg-slate-50 p-3 border border-slate-100">
                  <span className="text-slate-500">Detected Length</span>
                  <p className="mt-0.5 font-bold text-slate-900">
                    {formatDimension(plan.building_length_m, displayUnit)}
                  </p>
                </div>
                <div className="rounded-xl bg-slate-50 p-3 border border-slate-100">
                  <span className="text-slate-500">Gross Roof Area</span>
                  <p className="mt-0.5 font-bold text-solar-800">{totalRoofArea.toFixed(1)} m²</p>
                </div>
                <div className="rounded-xl bg-slate-50 p-3 border border-slate-100">
                  <span className="text-slate-500">Walls / Obstacles</span>
                  <p className="mt-0.5 font-bold text-slate-900">
                    {plan.walls.length} walls / {plan.structural_elements.filter((e) => e.on_roof).length} obs.
                  </p>
                </div>
              </div>

              <div className="space-y-3 pt-1">
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Confirmed Building Width (metres)
                  </label>
                  <input
                    type="number"
                    step="any"
                    min="1"
                    value={widthM}
                    onChange={(e) => setWidthM(e.target.value)}
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm outline-none focus:border-solar-600"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-semibold text-slate-700">
                    Confirmed Building Length (metres)
                  </label>
                  <input
                    type="number"
                    step="any"
                    min="1"
                    value={lengthM}
                    onChange={(e) => setLengthM(e.target.value)}
                    className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm outline-none focus:border-solar-600"
                  />
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      Floors
                    </label>
                    <input
                      type="number"
                      min="1"
                      max="20"
                      value={floorCount}
                      onChange={(e) => {
                        const fl = Math.max(1, parseInt(e.target.value || '1', 10));
                        setFloorCount(fl);
                        if (plan.height_is_assumed) {
                          setHeightM((fl * 3.1).toFixed(2));
                        }
                      }}
                      className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm outline-none focus:border-solar-600"
                    />
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      Total Height (m)
                    </label>
                    <input
                      type="number"
                      step="0.1"
                      min="1.8"
                      value={heightM}
                      onChange={(e) => setHeightM(e.target.value)}
                      className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm outline-none focus:border-solar-600"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      Roof Type
                    </label>
                    <select
                      value={roofType}
                      onChange={(e) => setRoofType(e.target.value as RoofType)}
                      className="w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm outline-none focus:border-solar-600"
                    >
                      <option value="flat">Flat Roof (RCC)</option>
                      <option value="sloped">Sloped / Pitched</option>
                      <option value="stepped">Stepped / Multi-Level</option>
                    </select>
                  </div>
                  <div>
                    <label className="mb-1 block text-xs font-semibold text-slate-700">
                      Parapet Height (m)
                    </label>
                    <input
                      type="number"
                      step="0.1"
                      min="0"
                      max="3"
                      value={parapetM}
                      onChange={(e) => setParapetM(e.target.value)}
                      className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm outline-none focus:border-solar-600"
                    />
                  </div>
                </div>
              </div>

              {selectedWall && (
                <div className="rounded-xl border border-blue-200 bg-blue-50/60 p-3 text-xs space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-blue-900">
                      Selected Wall: {selectedWall.id} ({selectedWall.is_exterior ? 'Exterior' : 'Interior'})
                    </span>
                    <button
                      type="button"
                      onClick={() => setSelectedWallId(null)}
                      className="text-blue-700 underline"
                    >
                      Close
                    </button>
                  </div>
                  <div className="flex items-center gap-2">
                    <input
                      type="number"
                      step="any"
                      min="0.2"
                      value={wallCorrections[selectedWall.id] ?? selectedWall.length_m}
                      onChange={(e) =>
                        setWallCorrections((prev) => ({
                          ...prev,
                          [selectedWall.id]: Number(e.target.value),
                        }))
                      }
                      className="w-28 rounded-lg border border-blue-300 bg-white px-2.5 py-1.5 text-xs font-semibold"
                    />
                    <span className="text-blue-900">metres</span>
                  </div>
                </div>
              )}

              <button
                type="submit"
                disabled={isSubmitting}
                className="flex w-full items-center justify-center gap-2 rounded-xl bg-solar-800 px-5 py-3.5 text-sm font-semibold text-white shadow-sm transition hover:bg-solar-700 disabled:opacity-60"
              >
                <CheckCircle2 className="h-4 w-4" />
                <span>
                  {isSubmitting ? 'Reconstructing 3D Model...' : 'Reconstruct 3D Building & Place Solar'}
                </span>
                <ArrowRight className="h-4 w-4" />
              </button>
            </div>
          </form>
        </div>
      </main>
    </div>
  );
};
