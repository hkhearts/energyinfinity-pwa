import { useState } from 'react';
import {
  ArrowRight,
  Compass,
  FileText,
  ReceiptText,
  Sun,
  Wind,
} from 'lucide-react';
import { BillWorkflow } from './BillWorkflow';
import { CadWorkflow } from './CadWorkflow';
import { loadSavedProjects, saveProjectLocally } from './eiApi';
import type { UnifiedProjectState } from './eiTypes';
import { EnergyInfinityLogo } from './EnergyInfinityLogo';
import { ReportsSection } from './ReportsSection';

type AppView = 'home' | 'bill' | 'cad' | 'reports';

export function EnergyInfinityApp() {
  const [view, setView] = useState<AppView>('home');
  const [activeProject, setActiveProject] = useState<UnifiedProjectState | null>(null);
  const [returnView, setReturnView] = useState<'bill' | 'cad'>('bill');
  const [savedProjects, setSavedProjects] = useState<UnifiedProjectState[]>(() => loadSavedProjects());

  const persistProject = (proj: UnifiedProjectState) => {
    setActiveProject(proj);
    saveProjectLocally(proj);
    setSavedProjects(loadSavedProjects());
  };

  const handleOpenReports = (proj: UnifiedProjectState) => {
    persistProject(proj);
    setReturnView(proj.workflow);
    setView('reports');
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  return (
    <div className="min-h-screen bg-white text-slate-900 flex flex-col">
      {/* Minimal Clean White Header */}
      <header className="sticky top-0 z-30 border-b border-slate-100 bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3 sm:px-6">
          <button
            type="button"
            onClick={() => setView('home')}
            className="text-left focus:outline-none"
          >
            <EnergyInfinityLogo size={38} />
          </button>

          <nav className="flex items-center gap-2">
            {activeProject && (
              <button
                type="button"
                onClick={() => {
                  setReturnView(activeProject.workflow);
                  setView('reports');
                }}
                className={`inline-flex items-center gap-1.5 rounded-xl px-3.5 py-2 text-xs font-semibold transition ${
                  view === 'reports'
                    ? 'bg-sky-600 text-white'
                    : 'bg-sky-50 text-sky-700 hover:bg-sky-100'
                }`}
              >
                <FileText className="h-3.5 w-3.5" /> Reports
              </button>
            )}
          </nav>
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 bg-gradient-to-b from-sky-50/40 via-white to-white">
        {view === 'home' && (
          <div className="mx-auto max-w-5xl px-4 py-12 sm:py-20">
            <div className="mx-auto max-w-2xl text-center">
              <div className="mb-4 inline-flex items-center gap-2 rounded-full border border-sky-100 bg-sky-50 px-3.5 py-1 text-xs font-semibold text-sky-700">
                <Sun className="h-3.5 w-3.5 text-amber-500" />
                <span>Solar</span>
                <span className="text-slate-300">•</span>
                <Wind className="h-3.5 w-3.5 text-emerald-600" />
                <span>Wind</span>
                <span className="text-slate-300">•</span>
                <span>Engineering Reports</span>
              </div>

              <h1 className="text-3xl sm:text-5xl font-extrabold tracking-tight text-slate-900">
                Plan Your Renewable Energy Project
              </h1>
              <p className="mt-4 text-base sm:text-lg text-slate-600 leading-relaxed">
                Upload your electricity bill or rooftop CAD drawing to discover your renewable energy potential.
              </p>
            </div>

            {/* EXACTLY TWO LARGE SELECTION CARDS */}
            <div className="mt-10 sm:mt-14 grid grid-cols-1 gap-6 md:grid-cols-2">
              {/* Card 1: Electricity Bill Analysis */}
              <div
                onClick={() => setView('bill')}
                role="button"
                tabIndex={0}
                onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') setView('bill'); }}
                className="group flex flex-col justify-between rounded-3xl border border-sky-100 bg-white p-7 sm:p-8 shadow-sm transition hover:-translate-y-0.5 hover:border-sky-300 hover:shadow-lg cursor-pointer"
              >
                <div>
                  <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-sky-50 text-sky-600 ring-1 ring-sky-100 transition group-hover:bg-sky-600 group-hover:text-white">
                    <ReceiptText className="h-7 w-7" />
                  </div>
                  <h2 className="mt-6 text-xl font-bold text-slate-900">
                    Electricity Bill Analysis
                  </h2>
                  <p className="mt-2.5 text-sm leading-relaxed text-slate-600">
                    Upload your electricity bill to analyze consumption, calculate Solar + Wind combined savings, and generate all 12 reports + Executive Summary.
                  </p>
                </div>

                <div className="mt-7">
                  <span className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-sky-600 px-5 py-3.5 text-sm font-semibold text-white shadow-sm transition group-hover:bg-sky-700">
                    {activeProject?.bill_data ? 'Continue with Bill' : 'Upload Electricity Bill'} <ArrowRight className="h-4 w-4" />
                  </span>
                </div>
              </div>

              {/* Card 2: CAD Drawing Analysis (with Bill Amount) */}
              <div
                onClick={() => setView('cad')}
                role="button"
                tabIndex={0}
                onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') setView('cad'); }}
                className="group flex flex-col justify-between rounded-3xl border border-emerald-100 bg-white p-7 sm:p-8 shadow-sm transition hover:-translate-y-0.5 hover:border-emerald-300 hover:shadow-lg cursor-pointer"
              >
                <div>
                  <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-emerald-50 text-emerald-600 ring-1 ring-emerald-100 transition group-hover:bg-emerald-600 group-hover:text-white">
                    <Compass className="h-7 w-7" />
                  </div>
                  <h2 className="mt-6 text-xl font-bold text-slate-900">
                    CAD + Bill 3D Analysis
                  </h2>
                  <p className="mt-2.5 text-sm leading-relaxed text-slate-600">
                    Upload your rooftop CAD plan alongside your electricity bill (or enter your current bill amount) for 3D Solar + Wind turbine modeling, savings, and full BOQ.
                  </p>
                </div>

                <div className="mt-7">
                  <span className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-emerald-600 px-5 py-3.5 text-sm font-semibold text-white shadow-sm transition group-hover:bg-emerald-700">
                    {activeProject?.cad_plan ? 'Continue with CAD + 3D' : 'Upload CAD Drawing'} <ArrowRight className="h-4 w-4" />
                  </span>
                </div>
              </div>
            </div>

            {/* Lightweight recent projects reopener (shown only if user saved one) */}
            {savedProjects.length > 0 && (
              <div className="mt-12 rounded-2xl border border-slate-100 bg-slate-50/70 p-4">
                <p className="mb-2.5 text-xs font-semibold uppercase tracking-wide text-slate-500">
                  Recent Saved Projects
                </p>
                <div className="flex flex-wrap gap-2">
                  {savedProjects.slice(0, 4).map((p) => (
                    <button
                      key={p.id}
                      type="button"
                      onClick={() => {
                        setActiveProject(p);
                        setView(p.workflow);
                      }}
                      className="rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 shadow-xs hover:border-sky-300 hover:text-sky-700"
                    >
                      {p.project_name}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {view === 'bill' && (
          <BillWorkflow
            initialProject={activeProject}
            onComplete={persistProject}
            onViewReports={handleOpenReports}
            onOpenCad={(proj) => {
              persistProject(proj);
              setView('cad');
            }}
            onBackHome={() => setView('home')}
          />
        )}

        {view === 'cad' && (
          <CadWorkflow
            initialProject={activeProject}
            onComplete={persistProject}
            onViewReports={handleOpenReports}
            onUploadBill={(proj) => {
              persistProject(proj);
              setView('bill');
            }}
            onBackHome={() => setView('home')}
          />
        )}

        {view === 'reports' && activeProject && (
          <ReportsSection
            project={activeProject}
            onBack={() => setView(returnView)}
            onOpenCad={() => setView('cad')}
          />
        )}
      </main>

      <footer className="border-t border-slate-100 bg-white px-4 py-4 text-center text-[11.5px] text-slate-500">
        <strong>ENERGY INFINITY PWA</strong> — One Platform. Solar Intelligence. Wind Intelligence. Complete Engineering Deliverables.
      </footer>
    </div>
  );
}
