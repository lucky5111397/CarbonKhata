import React, { useRef, useState } from 'react'
import {
  Factory,
  FileText,
  Sliders,
  Upload,
  Download,
  Menu,
  Check,
  ChevronDown,
  Sparkles,
  Flame,
  GitFork,
  LayoutDashboard,
  Plus,
} from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from '@/components/ui/sheet'

interface NavbarProps {
  currentPreset: string
  facilityName?: string
  facilityLocation?: string
  onSelectPreset: (key: string) => void
  onOpenReport: () => void
  onOpenWizard: () => void
  onUploadCSV: (file: File) => void
  onExportCSV: () => void
  onExportOperationalCSV?: () => void
  activeTab: 'overview' | 'pareto' | 'flow' | 'recommendations' | 'simulator'
  setActiveTab: (tab: 'overview' | 'pareto' | 'flow' | 'recommendations' | 'simulator') => void
}

const PRESET_OPTIONS = [
  { key: 'textile', label: 'Surat Textile Mill', region: 'Pandesara GIDC', image: '/assets/sector-textile.jpg' },
  { key: 'foundry', label: 'Rajkot Metal Foundry', region: 'Aji GIDC', image: '/assets/sector-steel.jpg' },
  { key: 'chemical', label: 'Ankleshwar Chemicals', region: 'GIDC Ankleshwar', image: '/assets/sector-chemical.jpg' },
  { key: 'food_processing', label: 'Anand Agro & Dairy', region: 'Anand Hub', image: '/assets/sector-dairy.jpg' },
] as const

export const Navbar: React.FC<NavbarProps> = ({
  currentPreset,
  facilityName,
  facilityLocation,
  onSelectPreset,
  onOpenReport,
  onOpenWizard,
  onUploadCSV,
  onExportCSV,
  onExportOperationalCSV,
  activeTab,
  setActiveTab,
}) => {
  const fileInputRef = useRef<HTMLInputElement>(null)
  const [isPresetDropdownOpen, setIsPresetDropdownOpen] = useState(false)
  const [isMobileSheetOpen, setIsMobileSheetOpen] = useState(false)
  const [isExportDropdownOpen, setIsExportDropdownOpen] = useState(false)

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      onUploadCSV(e.target.files[0])
      setIsMobileSheetOpen(false)
    }
  }

  const currentOption =
    currentPreset === 'custom'
      ? {
          key: 'custom',
          label: facilityName || 'Custom Factory',
          region: facilityLocation || 'Active Telemetry',
        }
      : PRESET_OPTIONS.find((p) => p.key === currentPreset) || {
          key: 'custom',
          label: facilityName || 'Custom Factory',
          region: facilityLocation || 'Active Telemetry',
        }

  return (
    <header className="border-b border-slate-200/80 bg-white/90 backdrop-blur-md sticky top-0 z-40 shadow-[0_1px_2px_rgba(0,0,0,0.03)]">
      <div className="w-full max-w-[1720px] mx-auto px-4 sm:px-8 lg:px-12">
        <div className="flex items-center justify-between h-14 sm:h-16 gap-3">
          {/* Logo & Brand */}
          <div className="flex items-center gap-2.5">
            <img
              src="/EcoSpot.png"
              alt="EcoSpot Logo"
              className="w-9 h-9 sm:w-10 sm:h-10 object-contain rounded-xl shadow-xs shrink-0"
            />
            <div>
              <div className="flex items-center gap-1.5">
                <span className="font-extrabold text-sm sm:text-base tracking-tight text-slate-950">
                  EcoSpot
                </span>
                <span className="lg:hidden text-[10px] font-bold text-emerald-700 bg-emerald-50 border border-emerald-200/80 px-1.5 py-0.5 rounded-md capitalize">
                  {activeTab === 'pareto' ? 'Hotspots' : activeTab === 'recommendations' ? 'Solutions' : activeTab}
                </span>
              </div>
              <p className="text-[10px] text-slate-400 hidden md:block">
                SME Decarbonization & Circularity
              </p>
            </div>
          </div>

          {/* Desktop Navigation Tabs */}
          <nav className="hidden lg:flex items-center bg-slate-100/90 p-1 rounded-xl border border-slate-200/60">
            <button
              onClick={() => setActiveTab('overview')}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all ${
                activeTab === 'overview'
                  ? 'bg-white text-slate-950 shadow-sm'
                  : 'text-slate-500 hover:text-slate-900'
              }`}
            >
              <LayoutDashboard className="w-3.5 h-3.5" />
              Overview
            </button>
            <button
              onClick={() => setActiveTab('pareto')}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all ${
                activeTab === 'pareto'
                  ? 'bg-white text-slate-950 shadow-sm'
                  : 'text-slate-500 hover:text-slate-900'
              }`}
            >
              <Flame className="w-3.5 h-3.5 text-rose-500" />
              Hotspots
            </button>
            <button
              onClick={() => setActiveTab('flow')}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all ${
                activeTab === 'flow'
                  ? 'bg-white text-slate-950 shadow-sm'
                  : 'text-slate-500 hover:text-slate-900'
              }`}
            >
              <GitFork className="w-3.5 h-3.5 text-blue-500" />
              Flow
            </button>
            <button
              onClick={() => setActiveTab('recommendations')}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all ${
                activeTab === 'recommendations'
                  ? 'bg-white text-slate-950 shadow-sm'
                  : 'text-slate-500 hover:text-slate-900'
              }`}
            >
              <Sparkles className="w-3.5 h-3.5 text-emerald-600" />
              Solutions
            </button>
            <button
              onClick={() => setActiveTab('simulator')}
              className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition-all ${
                activeTab === 'simulator'
                  ? 'bg-white text-slate-950 shadow-sm'
                  : 'text-slate-500 hover:text-slate-900'
              }`}
            >
              <Sliders className="w-3.5 h-3.5 text-amber-500" />
              Simulator
            </button>
          </nav>

          {/* Preset Selector Dropdown (Desktop & Tablet) */}
          <div className="relative hidden md:block">
            <button
              onClick={() => setIsPresetDropdownOpen(!isPresetDropdownOpen)}
              className="flex items-center gap-2 bg-white border border-slate-200 px-3 py-1.5 rounded-xl text-xs font-medium text-slate-700 hover:bg-slate-50 shadow-sm transition-all"
            >
              <Factory className="w-3.5 h-3.5 text-emerald-600" />
              <div className="text-left">
                <span className="font-semibold text-slate-900 block leading-tight">
                  {currentOption.label}
                </span>
                <span className="text-[10px] text-slate-400 block leading-tight">
                  {currentOption.region}
                </span>
              </div>
              <ChevronDown className="w-3.5 h-3.5 text-slate-400 ml-1" />
            </button>

            {isPresetDropdownOpen && (
              <>
                <div
                  className="fixed inset-0 z-40"
                  onClick={() => setIsPresetDropdownOpen(false)}
                />
                <div className="absolute right-0 mt-1.5 w-72 bg-white border border-slate-200 rounded-2xl shadow-xl z-50 p-1.5 animate-in fade-in zoom-in-95">
                  <div className="px-3 py-1.5 text-[10px] font-bold uppercase tracking-wider text-slate-400">
                    Industrial SME Presets
                  </div>
                  {PRESET_OPTIONS.map((opt) => (
                    <button
                      key={opt.key}
                      onClick={() => {
                        onSelectPreset(opt.key)
                        setIsPresetDropdownOpen(false)
                      }}
                      className={`w-full flex items-center gap-2.5 px-2.5 py-2 rounded-xl text-xs text-left transition-colors ${
                        currentPreset === opt.key
                          ? 'bg-emerald-50 text-emerald-950 font-semibold ring-1 ring-emerald-200'
                          : 'hover:bg-slate-50 text-slate-700'
                      }`}
                    >
                      <img
                        src={opt.image}
                        alt={opt.label}
                        className="w-10 h-10 rounded-lg object-cover border border-slate-200 shrink-0"
                      />
                      <div className="flex-1 min-w-0">
                        <div className="font-medium text-slate-900 truncate">{opt.label}</div>
                        <div className="text-[10px] text-slate-400 truncate">{opt.region}</div>
                      </div>
                      {currentPreset === opt.key && (
                        <Check className="w-4 h-4 text-emerald-600 shrink-0" />
                      )}
                    </button>
                  ))}

                  <div className="pt-1.5 mt-1 border-t border-slate-100">
                    <button
                      onClick={() => {
                        setIsPresetDropdownOpen(false)
                        onOpenWizard()
                      }}
                      className="w-full flex items-center gap-2.5 px-2.5 py-2 rounded-xl text-xs font-semibold text-emerald-700 hover:bg-emerald-50 transition-colors"
                    >
                      <div className="w-8 h-8 rounded-lg bg-emerald-100 text-emerald-800 flex items-center justify-center shrink-0">
                        <Plus className="w-4 h-4" />
                      </div>
                      <div className="flex-1 min-w-0 text-left">
                        <div className="text-slate-900 font-bold">Add / Onboard Factory</div>
                        <div className="text-[10px] text-emerald-600 font-normal">Quick 3-step setup or bill OCR</div>
                      </div>
                    </button>
                  </div>
                </div>
              </>
            )}
          </div>

          {/* Actions & Report Trigger */}
          <div className="hidden sm:flex items-center gap-2">
            <Button
              size="sm"
              onClick={onOpenWizard}
              className="h-8 bg-emerald-600 hover:bg-emerald-700 text-white font-semibold text-xs gap-1.5 shadow-xs"
              title="Onboard a new company or update machinery parameters"
            >
              <Plus className="w-3.5 h-3.5" />
              Setup Factory
            </Button>

            <input
              type="file"
              ref={fileInputRef}
              onChange={handleFileChange}
              accept=".csv"
              className="hidden"
            />
            <Button
              variant="outline"
              size="sm"
              onClick={() => fileInputRef.current?.click()}
              className="h-8 gap-1.5 text-slate-600"
              title="Import factory operational CSV"
            >
              <Upload className="w-3.5 h-3.5" />
              Import CSV
            </Button>

            <div className="relative">
              <Button
                variant="outline"
                size="sm"
                onClick={() => setIsExportDropdownOpen(!isExportDropdownOpen)}
                className="h-8 gap-1.5 text-slate-600"
              >
                <Download className="w-3.5 h-3.5" />
                Export
                <ChevronDown className="w-3 h-3 text-slate-400" />
              </Button>

              {isExportDropdownOpen && (
                <>
                  <div
                    className="fixed inset-0 z-40"
                    onClick={() => setIsExportDropdownOpen(false)}
                  />
                  <div className="absolute right-0 mt-1.5 w-64 bg-white border border-slate-200 rounded-2xl shadow-xl z-50 p-1.5 animate-in fade-in zoom-in-95">
                    <button
                      onClick={() => {
                        if (onExportOperationalCSV) onExportOperationalCSV()
                        setIsExportDropdownOpen(false)
                      }}
                      className="w-full flex flex-col text-left px-3 py-2 rounded-xl hover:bg-emerald-50 transition-colors"
                    >
                      <span className="text-xs font-bold text-slate-900">Operational Data (.csv)</span>
                      <span className="text-[10px] text-slate-500">Machine stages, fuels & materials (re-import ready)</span>
                    </button>
                    <button
                      onClick={() => {
                        onExportCSV()
                        setIsExportDropdownOpen(false)
                      }}
                      className="w-full flex flex-col text-left px-3 py-2 rounded-xl hover:bg-emerald-50 transition-colors"
                    >
                      <span className="text-xs font-bold text-slate-900">BRSR GHG Inventory (.csv)</span>
                      <span className="text-[10px] text-slate-500">Scope 1/2/3 footprints & Pareto leak diagnostics</span>
                    </button>
                  </div>
                </>
              )}
            </div>

            <Button
              size="sm"
              onClick={onOpenReport}
              className="h-8 bg-emerald-600 text-white hover:bg-emerald-700 gap-1.5 shadow-xs"
            >
              <FileText className="w-3.5 h-3.5" />
              BRSR Report
            </Button>
          </div>

          {/* Mobile Sheet Trigger */}
          <div className="flex sm:hidden items-center gap-2">
            <Button
              size="sm"
              onClick={onOpenReport}
              className="h-8 px-2.5 bg-emerald-600 text-white text-[11px] gap-1 rounded-xl shadow-xs"
            >
              <FileText className="w-3 h-3" />
              BRSR
            </Button>

            <Sheet open={isMobileSheetOpen} onOpenChange={setIsMobileSheetOpen}>
              <SheetTrigger asChild>
                <Button
                  variant="outline"
                  size="icon"
                  className="h-8 w-8 rounded-xl border-slate-200"
                >
                  <Menu className="w-4 h-4 text-slate-700" />
                </Button>
              </SheetTrigger>
              <SheetContent side="bottom" className="p-6">
                <SheetHeader className="text-left mb-4">
                  <SheetTitle>Facility & Audit Controls</SheetTitle>
                </SheetHeader>

                <div className="space-y-4">
                  <div>
                    <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400 block mb-2">
                      Switch Industrial Cluster
                    </span>
                    <div className="grid grid-cols-1 gap-2">
                      {PRESET_OPTIONS.map((opt) => (
                        <button
                          key={opt.key}
                          onClick={() => {
                            onSelectPreset(opt.key)
                            setIsMobileSheetOpen(false)
                          }}
                          className={`flex items-center gap-3 p-2.5 rounded-xl border text-left text-xs transition-all ${
                            currentPreset === opt.key
                              ? 'bg-emerald-50 border-emerald-300 text-emerald-950 font-bold shadow-xs'
                              : 'bg-slate-50 border-slate-200 text-slate-700 hover:bg-slate-100'
                          }`}
                        >
                          <img
                            src={opt.image}
                            alt={opt.label}
                            className="w-11 h-11 rounded-lg object-cover border border-slate-200 shrink-0"
                          />
                          <div className="flex-1 min-w-0">
                            <div className="truncate">{opt.label}</div>
                            <div className="text-[10px] text-slate-400 font-normal truncate">
                              {opt.region}
                            </div>
                          </div>
                          {currentPreset === opt.key && (
                            <Check className="w-4 h-4 text-emerald-600 shrink-0" />
                          )}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div className="pt-2 border-t border-slate-100 flex flex-col gap-2">
                    <Button
                      className="w-full justify-start gap-2 h-10 bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-xs shadow-xs"
                      onClick={() => {
                        onOpenWizard()
                        setIsMobileSheetOpen(false)
                      }}
                    >
                      <Plus className="w-4 h-4" />
                      Setup / Onboard Factory
                    </Button>
                    <Button
                      variant="outline"
                      className="w-full justify-start gap-2 h-10"
                      onClick={() => {
                        fileInputRef.current?.click()
                      }}
                    >
                      <Upload className="w-4 h-4 text-slate-500" />
                      Import Custom Audit CSV
                    </Button>
                    <Button
                      variant="outline"
                      className="w-full justify-start gap-2 h-10"
                      onClick={() => {
                        if (onExportOperationalCSV) onExportOperationalCSV()
                        setIsMobileSheetOpen(false)
                      }}
                    >
                      <Download className="w-4 h-4 text-slate-500" />
                      Export Operational Data (CSV)
                    </Button>
                    <Button
                      variant="outline"
                      className="w-full justify-start gap-2 h-10"
                      onClick={() => {
                        onExportCSV()
                        setIsMobileSheetOpen(false)
                      }}
                    >
                      <Download className="w-4 h-4 text-slate-500" />
                      Export BRSR GHG Inventory (CSV)
                    </Button>
                  </div>
                </div>
              </SheetContent>
            </Sheet>
          </div>
        </div>
      </div>
    </header>
  )
}
