import React from 'react';
import type { BuildingPlanModel, CadPlacementResponse, DisplayUnit, PlacedSolarPanel3D } from '../types/cad';
import { formatDimension } from '../utils/format';

interface Rooftop2DFallbackProps {
  plan: BuildingPlanModel;
  placement: CadPlacementResponse;
  unit: DisplayUnit;
  selectedPanelId: string | null;
  onSelectPanel: (panel: PlacedSolarPanel3D) => void;
}

export const Rooftop2DFallback: React.FC<Rooftop2DFallbackProps> = ({
  plan,
  placement,
  unit,
  selectedPanelId,
  onSelectPanel,
}) => {
  const wM = Math.max(1, plan.building_width_m);
  const lM = Math.max(1, plan.building_length_m);
  const svgW = 760;
  const svgH = 480;
  const pad = 48;
  const scale = Math.min((svgW - 2 * pad) / wM, (svgH - 2 * pad) / lM);
  const ox = (svgW - wM * scale) / 2;
  const oy = (svgH + lM * scale) / 2;

  const tx = (x: number) => ox + x * scale;
  const ty = (y: number) => oy - y * scale;

  return (
    <div className="w-full rounded-2xl border border-slate-200 bg-white p-4">
      <div className="mb-2 flex items-center justify-between text-xs text-slate-600">
        <span className="font-semibold text-slate-800">
          2D Measured Rooftop Plan ({formatDimension(wM, unit)} × {formatDimension(lM, unit)})
        </span>
        <span>
          {placement.displayed_panel_count} Modules ({placement.displayed_dc_kwp.toFixed(2)} kWp DC)
        </span>
      </div>

      <svg viewBox={`0 0 ${svgW} ${svgH}`} className="w-full h-auto rounded-xl border border-slate-100 bg-slate-50">
        {/* Building Footprint */}
        {plan.footprint_polygon.length >= 3 && (
          <polygon
            points={plan.footprint_polygon.map((p) => `${tx(p.x)},${ty(p.y)}`).join(' ')}
            fill="#F1F5F9"
            stroke="#334155"
            strokeWidth={2}
          />
        )}

        {/* Usable Roof Areas */}
        {placement.region_analyses.flatMap((ra) =>
          ra.usable_polygons.map((poly, idx) => (
            <polygon
              key={`${ra.region_id}-${idx}`}
              points={poly.map((p) => `${tx(p.x)},${ty(p.y)}`).join(' ')}
              fill="rgba(16, 185, 129, 0.14)"
              stroke="#059669"
              strokeWidth={1.5}
              strokeDasharray="5 3"
            />
          )),
        )}

        {/* Roof Obstructions */}
        {plan.structural_elements
          .filter((el) => el.on_roof)
          .map((el) => (
            <polygon
              key={el.id}
              points={el.polygon.map((p) => `${tx(p.x)},${ty(p.y)}`).join(' ')}
              fill="rgba(220, 38, 38, 0.25)"
              stroke="#B91C1C"
              strokeWidth={1.5}
            />
          ))}

        {/* Placed Solar Panels */}
        {placement.rooftop_panels.map((p) => {
          const pw = p.width_m * scale;
          const pl = p.length_m * Math.cos((p.tilt_deg * Math.PI) / 180) * scale;
          const isSel = p.id === selectedPanelId;
          return (
            <rect
              key={p.id}
              x={tx(p.center_x_m) - pw / 2}
              y={ty(p.center_z_m) - pl / 2}
              width={Math.max(3, pw)}
              height={Math.max(3, pl)}
              fill={isSel ? '#065F46' : '#1E40AF'}
              fillOpacity={0.86}
              stroke={isSel ? '#6EE7B7' : '#DBEAFE'}
              strokeWidth={isSel ? 2 : 0.8}
              className="cursor-pointer"
              onClick={() => onSelectPanel(p)}
            />
          );
        })}
      </svg>
    </div>
  );
};
