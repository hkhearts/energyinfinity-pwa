import React, { useEffect, useMemo, useRef } from 'react';
import { Canvas, ThreeEvent, useFrame, useThree } from '@react-three/fiber';
import { Grid, Line, OrbitControls } from '@react-three/drei';
import * as THREE from 'three';
import type {
  BuildingPlanModel,
  CadPlacementResponse,
  PlacedSolarPanel3D,
  Point2D,
} from '../types/cad';

export type CameraPreset = 'isometric' | 'top' | 'front' | 'side';
export type ViewStyleMode = 'complete' | 'rooftop_only' | 'plan_overlay' | 'wireframe';
export type SolarLayerMode = 'rooftop' | 'facade' | 'combined';

interface Building3DSceneProps {
  plan: BuildingPlanModel;
  placement: CadPlacementResponse;
  cameraPreset: CameraPreset;
  cameraTrigger: number;
  viewMode: ViewStyleMode;
  solarLayer: SolarLayerMode;
  roofHidden: boolean;
  measureActive: boolean;
  measurePoints: THREE.Vector3[];
  selectedPanelId: string | null;
  selectedRegionId: string | null;
  onMeasureClick: (pt: THREE.Vector3) => void;
  onSelectPanel: (panel: PlacedSolarPanel3D) => void;
  onSelectRegion: (regionId: string) => void;
  showWindTurbine?: boolean;
  windCapacityKw?: number;
}

/** Lightweight spinning 3D wind turbine placed cleanly beside the building. */
function WindTurbine3D({ position, capacityKw = 3 }: { position: [number, number, number]; capacityKw?: number }) {
  const rotorRef = useRef<THREE.Group>(null);
  const scale = Math.min(1.45, Math.max(0.75, 0.7 + capacityKw * 0.08));
  const mastH = 6.5 * scale;
  const bladeLen = 2.4 * scale;

  useFrame((_, delta) => {
    if (rotorRef.current) {
      rotorRef.current.rotation.z -= delta * 1.45;
    }
  });

  return (
    <group position={position}>
      {/* Concrete foundation pad */}
      <mesh position={[0, 0.14, 0]} receiveShadow castShadow>
        <cylinderGeometry args={[0.9 * scale, 1.05 * scale, 0.28, 24]} />
        <meshStandardMaterial color="#94A3B8" roughness={0.9} />
      </mesh>
      {/* Tapered tubular steel tower */}
      <mesh position={[0, mastH / 2, 0]} castShadow receiveShadow>
        <cylinderGeometry args={[0.14 * scale, 0.30 * scale, mastH, 20]} />
        <meshStandardMaterial color="#F8FAFC" metalness={0.35} roughness={0.35} />
      </mesh>
      {/* Nacelle housing */}
      <mesh position={[0, mastH + 0.18, 0.12]} castShadow>
        <boxGeometry args={[0.48 * scale, 0.44 * scale, 1.15 * scale]} />
        <meshStandardMaterial color="#E2E8F0" metalness={0.3} roughness={0.3} />
      </mesh>
      {/* Rotating Hub & 3 Blades */}
      <group ref={rotorRef} position={[0, mastH + 0.18, 0.72 * scale]}>
        <mesh rotation={[Math.PI / 2, 0, 0]}>
          <coneGeometry args={[0.20 * scale, 0.42 * scale, 16]} />
          <meshStandardMaterial color="#10B981" metalness={0.25} roughness={0.35} />
        </mesh>
        {[0, 1, 2].map((i) => (
          <group key={i} rotation={[0, 0, (i * 2 * Math.PI) / 3]}>
            <mesh position={[0, bladeLen / 2, 0]} castShadow>
              <boxGeometry args={[0.16 * scale, bladeLen, 0.05 * scale]} />
              <meshStandardMaterial color="#FFFFFF" metalness={0.1} roughness={0.25} />
            </mesh>
          </group>
        ))}
      </group>
    </group>
  );
}

export function isWebGLAvailable(): boolean {
  try {
    const canvas = document.createElement('canvas');
    return Boolean(
      window.WebGLRenderingContext &&
        (canvas.getContext('webgl2') || canvas.getContext('webgl')),
    );
  } catch {
    return false;
  }
}

function createSolarCellTexture(): THREE.CanvasTexture {
  const canvas = document.createElement('canvas');
  canvas.width = 128;
  canvas.height = 256;
  const ctx = canvas.getContext('2d');
  if (ctx) {
    ctx.fillStyle = '#0F2A56';
    ctx.fillRect(0, 0, 128, 256);
    ctx.strokeStyle = '#60A5FA';
    ctx.lineWidth = 1.2;
    const cols = 6;
    const rows = 12;
    for (let c = 0; c <= cols; c++) {
      const x = (c * 128) / cols;
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, 256);
      ctx.stroke();
    }
    for (let r = 0; r <= rows; r++) {
      const y = (r * 256) / rows;
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(128, y);
      ctx.stroke();
    }
  }
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.needsUpdate = true;
  return tex;
}

function CameraController({
  preset,
  trigger,
  center,
  span,
}: {
  preset: CameraPreset;
  trigger: number;
  center: [number, number, number];
  span: number;
}) {
  const { camera } = useThree();
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const controlsRef = useRef<any>(null);

  useEffect(() => {
    const dist = Math.max(10, span * 1.45);
    const [cx, cy, cz] = center;
    if (preset === 'top') {
      camera.position.set(cx, cy + dist * 1.25, cz + 0.01);
    } else if (preset === 'front') {
      camera.position.set(cx, cy + span * 0.28, cz + dist);
    } else if (preset === 'side') {
      camera.position.set(cx + dist, cy + span * 0.28, cz);
    } else {
      camera.position.set(cx + dist * 0.85, cy + dist * 0.72, cz + dist * 0.85);
    }
    camera.lookAt(cx, cy, cz);
    if (controlsRef.current) {
      controlsRef.current.target.set(cx, cy, cz);
      controlsRef.current.update();
    }
  }, [preset, trigger, camera, center, span]);

  return (
    <OrbitControls
      ref={controlsRef}
      makeDefault
      enableDamping
      dampingFactor={0.08}
      maxPolarAngle={Math.PI / 2 - 0.02}
      minDistance={3}
      maxDistance={Math.max(60, span * 5)}
    />
  );
}

function extrudePlanPolygon(pts: Point2D[], depthY: number, offsetX: number, offsetZ: number): THREE.ExtrudeGeometry | null {
  if (pts.length < 3) return null;
  const shape = new THREE.Shape();
  // Shape is in (x, y_2d). After rotateX(-PI/2), shape y_2d maps to -z in Three.js!
  // Since plan_y maps to z = -(plan_y - offsetZ), we set shape y_2d = (plan_y - offsetZ)!
  shape.moveTo(pts[0].x - offsetX, pts[0].y - offsetZ);
  for (let i = 1; i < pts.length; i++) {
    shape.lineTo(pts[i].x - offsetX, pts[i].y - offsetZ);
  }
  shape.closePath();

  const geom = new THREE.ExtrudeGeometry(shape, {
    depth: depthY,
    bevelEnabled: false,
  });
  geom.rotateX(-Math.PI / 2);
  return geom;
}

const ReconstructedBuilding: React.FC<Building3DSceneProps> = ({
  plan,
  placement,
  cameraPreset,
  cameraTrigger,
  viewMode,
  solarLayer,
  roofHidden,
  measureActive,
  measurePoints,
  selectedPanelId,
  selectedRegionId,
  onMeasureClick,
  onSelectPanel,
  onSelectRegion,
  showWindTurbine = false,
  windCapacityKw = 3,
}) => {
  const offsetX = plan.building_width_m / 2;
  const offsetZ = plan.building_length_m / 2;
  const span = Math.max(plan.building_width_m, plan.building_length_m, plan.building_height_m, 8);

  const cellTexture = useMemo(() => createSolarCellTexture(), []);
  const [planTexture, setPlanTexture] = React.useState<THREE.Texture | null>(null);

  useEffect(() => {
    if (!plan.preview_image_data_url) return;
    let active = true;
    const loader = new THREE.TextureLoader();
    loader.load(plan.preview_image_data_url, (tex) => {
      if (!active) {
        tex.dispose();
        return;
      }
      tex.colorSpace = THREE.SRGBColorSpace;
      setPlanTexture(tex);
    });
    return () => {
      active = false;
    };
  }, [plan.preview_image_data_url]);

  useEffect(() => {
    return () => {
      cellTexture.dispose();
    };
  }, [cellTexture]);

  useEffect(() => {
    return () => {
      planTexture?.dispose();
    };
  }, [planTexture]);

  const floorGeom = useMemo(
    () => extrudePlanPolygon(plan.footprint_polygon, 0.18, offsetX, offsetZ),
    [plan.footprint_polygon, offsetX, offsetZ],
  );

  const roofGeoms = useMemo(
    () =>
      plan.roof_regions.map((rr) => ({
        region: rr,
        geom: extrudePlanPolygon(rr.polygon, 0.2, offsetX, offsetZ),
      })),
    [plan.roof_regions, offsetX, offsetZ],
  );

  const usableGeoms = useMemo(
    () =>
      placement.region_analyses.flatMap((ra) =>
        ra.usable_polygons.map((poly, idx) => ({
          id: `${ra.region_id}-u-${idx}`,
          regionId: ra.region_id,
          geom: extrudePlanPolygon(poly, 0.03, offsetX, offsetZ),
        })),
      ),
    [placement.region_analyses, offsetX, offsetZ],
  );

  const obsGeoms = useMemo(
    () =>
      plan.structural_elements.map((el) => ({
        el,
        geom: extrudePlanPolygon(el.polygon, el.height_m, offsetX, offsetZ),
      })),
    [plan.structural_elements, offsetX, offsetZ],
  );

  useEffect(() => {
    return () => {
      floorGeom?.dispose();
      roofGeoms.forEach((r) => r.geom?.dispose());
      usableGeoms.forEach((u) => u.geom?.dispose());
      obsGeoms.forEach((o) => o.geom?.dispose());
    };
  }, [floorGeom, roofGeoms, usableGeoms, obsGeoms]);

  const isWireframe = viewMode === 'wireframe';
  const isRooftopCutaway = viewMode === 'rooftop_only';

  const handleSurfacePointer = (e: ThreeEvent<MouseEvent>) => {
    if (!measureActive) return;
    e.stopPropagation();
    onMeasureClick(e.point.clone());
  };

  const panelsToShow = useMemo(() => {
    const list: PlacedSolarPanel3D[] = [];
    if (solarLayer === 'rooftop' || solarLayer === 'combined') {
      list.push(...placement.rooftop_panels);
    }
    if (solarLayer === 'facade' || solarLayer === 'combined') {
      placement.facade_results.forEach((fr) => list.push(...fr.panels));
    }
    return list;
  }, [solarLayer, placement]);

  // Precompute wall lookup for openings
  const wallMap = useMemo(() => {
    const map = new Map<string, (typeof plan.walls)[number]>();
    plan.walls.forEach((w) => map.set(w.id, w));
    return map;
  }, [plan.walls]);

  return (
    <>
      <color attach="background" args={['#F1F5F9']} />
      <ambientLight intensity={0.75} />
      <directionalLight
        position={[span * 0.9, span * 1.4, span * 0.7]}
        intensity={1.15}
        castShadow
        shadow-mapSize-width={1024}
        shadow-mapSize-height={1024}
      />
      <directionalLight position={[-span, span * 0.8, -span * 0.5]} intensity={0.35} />

      <CameraController
        preset={cameraPreset}
        trigger={cameraTrigger}
        center={[0, plan.building_height_m * 0.55, 0]}
        span={span}
      />

      {/* Reference Ground Grid */}
      <Grid
        position={[0, -0.01, 0]}
        args={[span * 3, span * 3]}
        cellSize={1}
        cellThickness={0.5}
        cellColor="#CBD5E1"
        sectionSize={5}
        sectionThickness={1}
        sectionColor="#94A3B8"
        fadeDistance={span * 3.5}
      />

      {/* Optional Original Architectural Plan Overlay Plane */}
      {viewMode === 'plan_overlay' && planTexture && (
        <mesh
          rotation={[-Math.PI / 2, 0, 0]}
          position={[0, 0.01, 0]}
          receiveShadow
        >
          <planeGeometry args={[plan.building_width_m * 1.25, plan.building_length_m * 1.25]} />
          <meshBasicMaterial map={planTexture} transparent opacity={0.85} />
        </mesh>
      )}

      {/* Ground Floor Slab */}
      {floorGeom && (
        <mesh geometry={floorGeom} position={[0, 0, 0]} receiveShadow onClick={handleSurfacePointer}>
          <meshStandardMaterial color="#E2E8F0" wireframe={isWireframe} />
        </mesh>
      )}

      {/* Reconstructed Individual Wall Segments */}
      {plan.walls.map((w) => {
        const dx = w.end.x - w.start.x;
        const dy = w.end.y - w.start.y;
        const len = Math.hypot(dx, dy);
        if (len < 0.05) return null;
        const cx = (w.start.x + w.end.x) / 2 - offsetX;
        const cz = -((w.start.y + w.end.y) / 2 - offsetZ);
        const angleY = Math.atan2(dy, dx);

        return (
          <mesh
            key={w.id}
            position={[cx, w.height_m / 2, cz]}
            rotation={[0, angleY, 0]}
            castShadow={!isRooftopCutaway}
            receiveShadow
            onClick={handleSurfacePointer}
          >
            <boxGeometry args={[len, w.height_m, w.thickness_m]} />
            <meshStandardMaterial
              color={w.is_exterior ? '#F8FAFC' : '#CBD5E1'}
              transparent={isRooftopCutaway}
              opacity={isRooftopCutaway ? 0.16 : 1.0}
              wireframe={isWireframe}
            />
          </mesh>
        );
      })}

      {/* Wall Openings (Windows & Doors) */}
      {plan.openings.map((op) => {
        const w = wallMap.get(op.wall_id);
        if (!w || w.length_m <= 0) return null;
        const dx = w.end.x - w.start.x;
        const dy = w.end.y - w.start.y;
        const ux = dx / w.length_m;
        const uy = dy / w.length_m;
        const midOffset = op.offset_along_wall_m + op.width_m / 2;
        const wx = w.start.x + ux * midOffset - offsetX;
        const wz = -(w.start.y + uy * midOffset - offsetZ);
        const angleY = Math.atan2(dy, dx);
        const isDoor = op.kind === 'door';

        return (
          <mesh
            key={op.id}
            position={[wx, op.sill_height_m + op.height_m / 2, wz]}
            rotation={[0, angleY, 0]}
          >
            <boxGeometry args={[op.width_m, op.height_m, w.thickness_m + 0.04]} />
            <meshStandardMaterial
              color={isDoor ? '#92400E' : '#38BDF8'}
              transparent
              opacity={isRooftopCutaway ? 0.15 : isDoor ? 0.85 : 0.55}
              wireframe={isWireframe}
            />
          </mesh>
        );
      })}

      {/* Roof Slabs & Parapets (Hidden when roofHidden=true for interior cutaway) */}
      {!roofHidden &&
        roofGeoms.map(({ region, geom }) => {
          if (!geom) return null;
          const isSelected = region.id === selectedRegionId;
          return (
            <group key={region.id}>
              <mesh
                geometry={geom}
                position={[0, region.elevation_m - 0.18, 0]}
                receiveShadow
                castShadow
                onClick={(e) => {
                  if (measureActive) {
                    handleSurfacePointer(e);
                  } else {
                    e.stopPropagation();
                    onSelectRegion(region.id);
                  }
                }}
              >
                <meshStandardMaterial
                  color={isSelected ? '#D1FAE5' : '#E2E8F0'}
                  wireframe={isWireframe}
                />
              </mesh>

              {/* Parapet perimeter walls around flat roofs */}
              {region.roof_type !== 'sloped' &&
                region.parapet_height_m > 0.05 &&
                !isRooftopCutaway &&
                region.polygon.map((pt, idx) => {
                  const nxt = region.polygon[(idx + 1) % region.polygon.length];
                  const pdx = nxt.x - pt.x;
                  const pdy = nxt.y - pt.y;
                  const plen = Math.hypot(pdx, pdy);
                  if (plen < 0.2) return null;
                  const px = (pt.x + nxt.x) / 2 - offsetX;
                  const pz = -((pt.y + nxt.y) / 2 - offsetZ);
                  const ang = Math.atan2(pdy, pdx);
                  return (
                    <mesh
                      key={`par-${region.id}-${idx}`}
                      position={[px, region.elevation_m + region.parapet_height_m / 2, pz]}
                      rotation={[0, ang, 0]}
                      castShadow
                      receiveShadow
                    >
                      <boxGeometry args={[plen, region.parapet_height_m, 0.2]} />
                      <meshStandardMaterial color="#CBD5E1" wireframe={isWireframe} />
                    </mesh>
                  );
                })}
            </group>
          );
        })}

      {/* Usable Roof Area Highlight Layer */}
      {!roofHidden &&
        usableGeoms.map((ug) =>
          ug.geom ? (
            <mesh
              key={ug.id}
              geometry={ug.geom}
              position={[0, plan.building_height_m + 0.02, 0]}
              onClick={handleSurfacePointer}
            >
              <meshStandardMaterial
                color="#10B981"
                transparent
                opacity={0.28}
                wireframe={isWireframe}
              />
            </mesh>
          ) : null,
        )}

      {/* Structural Elements & Rooftop Obstructions */}
      {obsGeoms.map(({ el, geom }) => {
        if (!geom) return null;
        if (el.on_roof && roofHidden) return null;
        if (!el.on_roof && isRooftopCutaway) return null;
        const baseColor =
          el.on_roof
            ? el.kind === 'water_tank' || el.kind === 'overhead_tank'
              ? '#94A3B8'
              : '#FCA5A5'
            : '#64748B';
        return (
          <mesh
            key={el.id}
            geometry={geom}
            position={[0, el.elevation_base_m, 0]}
            castShadow
            receiveShadow
            onClick={handleSurfacePointer}
          >
            <meshStandardMaterial color={baseColor} wireframe={isWireframe} />
          </mesh>
        );
      })}

      {/* Individually Positioned & Dimensioned 3D Solar Panels */}
      {!roofHidden &&
        panelsToShow.map((panel) => {
          const wx = panel.center_x_m - offsetX;
          const wy = panel.center_y_m;
          const wz = -(panel.center_z_m - offsetZ);
          const isSel = panel.id === selectedPanelId;

          if (panel.surface_kind === 'facade') {
            // Vertical wall panel: align horizontal yaw to facade azimuth (180=South=+Z, 90=East=+X, 0=North=-Z, 270=West=-X)
            const yawRad = THREE.MathUtils.degToRad(180 - panel.azimuth_deg);
            return (
              <group
                key={panel.id}
                position={[wx, wy, wz]}
                rotation={[0, yawRad, 0]}
                onClick={(e) => {
                  e.stopPropagation();
                  onSelectPanel(panel);
                }}
              >
                <mesh castShadow>
                  <boxGeometry args={[panel.width_m, panel.length_m, panel.thickness_m]} />
                  <meshStandardMaterial
                    map={isWireframe ? null : cellTexture}
                    color={isSel ? '#34D399' : '#FFFFFF'}
                    metalness={0.35}
                    roughness={0.28}
                    wireframe={isWireframe}
                  />
                </mesh>
              </group>
            );
          }

          // Rooftop panel: tilted around X axis toward South (+Z)
          const tiltRad = THREE.MathUtils.degToRad(panel.tilt_deg);
          return (
            <group
              key={panel.id}
              position={[wx, wy, wz]}
              onClick={(e) => {
                e.stopPropagation();
                onSelectPanel(panel);
              }}
            >
              {/* Aluminum Frame + PV Cell Surface */}
              <group rotation={[tiltRad, 0, 0]}>
                <mesh castShadow receiveShadow>
                  <boxGeometry args={[panel.width_m, panel.thickness_m, panel.length_m]} />
                  <meshStandardMaterial
                    color={isSel ? '#10B981' : '#1E293B'}
                    metalness={0.5}
                    roughness={0.4}
                    wireframe={isWireframe}
                  />
                </mesh>
                <mesh position={[0, panel.thickness_m / 2 + 0.004, 0]} rotation={[-Math.PI / 2, 0, 0]}>
                  <planeGeometry args={[panel.width_m * 0.96, panel.length_m * 0.96]} />
                  <meshStandardMaterial
                    map={isWireframe ? null : cellTexture}
                    color={isSel ? '#A7F3D0' : '#FFFFFF'}
                    metalness={0.35}
                    roughness={0.22}
                    wireframe={isWireframe}
                  />
                </mesh>
              </group>
            </group>
          );
        })}

      {/* Optional spinning 3D Wind Turbine beside the building */}
      {showWindTurbine && (
        <WindTurbine3D
          position={[plan.building_width_m / 2 + 4.2, 0, -plan.building_length_m / 4]}
          capacityKw={windCapacityKw}
        />
      )}

      {/* 2-Point Distance Measurement Line */}
      {measurePoints.map((pt, idx) => (
        <mesh key={`mp-${idx}`} position={[pt.x, pt.y + 0.06, pt.z]}>
          <sphereGeometry args={[0.14, 16, 16]} />
          <meshBasicMaterial color="#065F46" />
        </mesh>
      ))}
      {measurePoints.length === 2 && (
        <Line
          points={[
            [measurePoints[0].x, measurePoints[0].y + 0.06, measurePoints[0].z],
            [measurePoints[1].x, measurePoints[1].y + 0.06, measurePoints[1].z],
          ]}
          color="#065F46"
          lineWidth={3}
        />
      )}
    </>
  );
};

export const Building3DScene: React.FC<Building3DSceneProps> = (props) => {
  return (
    <Canvas
      shadows
      dpr={[1, 1.75]}
      camera={{ fov: 45, near: 0.2, far: 400 }}
      className="h-full w-full"
    >
      <ReconstructedBuilding {...props} />
    </Canvas>
  );
};
