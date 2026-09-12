import { useState, useEffect } from 'react'
import { PRESET_AUDITS } from './data/presetAudits'
import type { AuditInput, AuditResult, CircularIntervention } from './types/audit'
import { calculateAudit, generateRecommendations } from './services/api'
import { parseAuditCSV, exportAuditCSV, exportOperationalCSV } from './services/csvParser'
import { Navbar } from './components/Navbar'
import { BottomNav } from './components/BottomNav'
import { PWAInstallPrompt } from './components/PWAInstallPrompt'
import { MetricCards } from './components/MetricCards'
import { HotspotAnalyzer } from './components/HotspotAnalyzer'
import { SankeyFlow } from './components/SankeyFlow'
import { RecommendationCards } from './components/RecommendationCards'
import { WhatIfSimulator } from './components/WhatIfSimulator'
import { AuditWizard } from './components/AuditWizard'
import { ComplianceReport } from './components/ComplianceReport'
import { ChatAssistant } from './components/ChatAssistant'
import { LayoutDashboard } from 'lucide-react'

const TAB_TITLES: Record<string, string> = {
  overview: 'Factory Overview',
  pareto: 'Big Pollution Spots (80/20 Rule)',
  flow: 'Where Energy & Materials Flow',
  recommendations: 'Clean Money-Saving Solutions',
  simulator: 'What-If Savings & Upgrade Simulator',
}

export function App() {
  const [currentPresetKey, setCurrentPresetKey] = useState<string>('textile')
  const [auditInput, setAuditInput] = useState<AuditInput>(PRESET_AUDITS['textile'])
  const [auditResult, setAuditResult] = useState<AuditResult | null>(null)
  const [recommendations, setRecommendations] = useState<CircularIntervention[]>([])
  const [activeInterventionIds, setActiveInterventionIds] = useState<string[]>([])
  const [activeTab, setActiveTab] = useState<
    'overview' | 'pareto' | 'flow' | 'recommendations' | 'simulator'
  >('overview')
  const [isReportOpen, setIsReportOpen] = useState<boolean>(false)
  const [isWizardOpen, setIsWizardOpen] = useState<boolean>(false)
  const [loading, setLoading] = useState<boolean>(true)

  useEffect(() => {
    async function loadData() {
      setLoading(true)
      try {
        const result = await calculateAudit(auditInput)
        setAuditResult(result)
        const recs = await generateRecommendations(auditInput)
        setRecommendations(recs)
        if (recs.length > 0) {
          setActiveInterventionIds([recs[0].id])
        }
      } catch (err) {
        console.error('Failed to calculate audit:', err)
      } finally {
        setLoading(false)
      }
    }
    loadData()
  }, [auditInput])

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }, [activeTab])

  const handleSelectPreset = (key: string) => {
    if (PRESET_AUDITS[key]) {
      setCurrentPresetKey(key)
      setAuditInput(PRESET_AUDITS[key])
    }
  }

  const handleToggleIntervention = (id: string) => {
    setActiveInterventionIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    )
  }

  const handleSaveAudit = (updated: AuditInput) => {
    setCurrentPresetKey('custom')
    setAuditInput(updated)
  }

  const handleUploadCSV = (file: File) => {
    const reader = new FileReader()
    reader.onload = (e) => {
      try {
        const text = e.target?.result as string
        const parsed = parseAuditCSV(
          text,
          file.name.replace('.csv', ''),
          'uploaded_custom'
        )
        setCurrentPresetKey('custom')
        setAuditInput(parsed)
      } catch (err: any) {
        alert(err.message || 'Error reading CSV file')
      }
    }
    reader.readAsText(file)
  }

  const handleExportCSV = () => {
    if (auditResult) {
      exportAuditCSV(auditResult)
    }
  }

  const handleExportOperationalCSV = () => {
    if (auditInput) {
      exportOperationalCSV(auditInput)
    }
  }

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 flex flex-col font-sans selection:bg-emerald-100 selection:text-emerald-900 relative">
      {/* Subtle Micro-Grid Engineering Pattern Background */}
      <div
        className="fixed inset-0 pointer-events-none z-0 opacity-[0.035]"
        style={{
          backgroundImage: 'radial-gradient(#059669 1px, transparent 1px)',
          backgroundSize: '24px 24px',
        }}
      />

      <div className="relative z-10 flex flex-col min-h-screen">
        <Navbar
          currentPreset={currentPresetKey}
          facilityName={auditInput.facility_name}
          facilityLocation={auditInput.location}
          onSelectPreset={handleSelectPreset}
          onOpenReport={() => setIsReportOpen(true)}
          onOpenWizard={() => setIsWizardOpen(true)}
          onUploadCSV={handleUploadCSV}
          onExportCSV={handleExportCSV}
          onExportOperationalCSV={handleExportOperationalCSV}
          activeTab={activeTab}
          setActiveTab={setActiveTab}
        />

      <main className="flex-1 w-full max-w-[1720px] mx-auto px-4 sm:px-8 lg:px-12 py-5 sm:py-7 space-y-5 sm:space-y-7 pb-24 sm:pb-10">
        <PWAInstallPrompt />

        {loading || !auditResult ? (
          <div className="h-96 flex items-center justify-center text-slate-500 gap-3">
            <div className="w-6 h-6 border-2 border-emerald-600 border-t-transparent rounded-full animate-spin" />
            <span className="text-xs sm:text-sm font-medium">
              Calculating factory emissions and waste hotspots...
            </span>
          </div>
        ) : (
          <>
            {activeTab === 'overview' && (
              <div className="space-y-5 sm:space-y-7">
                <MetricCards auditResult={auditResult} />
                <HotspotAnalyzer
                  auditResult={auditResult}
                  onOpenSolutions={() => setActiveTab('recommendations')}
                />
                <RecommendationCards
                  recommendations={recommendations}
                  activeInterventionIds={activeInterventionIds}
                  onToggleIntervention={handleToggleIntervention}
                  onOpenSimulator={() => setActiveTab('simulator')}
                />
              </div>
            )}

            {activeTab !== 'overview' && (
              <div className="flex flex-wrap items-center justify-between gap-2.5 bg-white border border-slate-200/80 rounded-2xl px-4 py-2.5 shadow-xs">
                <div className="flex items-center gap-2.5 min-w-0">
                  <span className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse shrink-0" />
                  <div className="flex items-center gap-2 text-xs truncate">
                    <span className="font-bold text-slate-900 truncate">
                      {TAB_TITLES[activeTab] || activeTab}
                    </span>
                    <span className="text-slate-300">•</span>
                    <span className="text-slate-500 truncate hidden sm:inline">
                      {auditResult.facility_name}
                    </span>
                    <span className="text-slate-300 hidden sm:inline">•</span>
                    <span className="text-slate-500 font-mono text-[11px] shrink-0">
                      {auditResult.total_emissions_co2e_tonnes.toFixed(1)} tonnes CO2/mo
                    </span>
                    <span className="hidden md:inline text-slate-300">•</span>
                    <span className="hidden md:inline text-emerald-700 font-semibold text-[11px] bg-emerald-50 px-2 py-0.5 rounded-md shrink-0">
                      Recycling Score: {auditResult.circularity_index}/100
                    </span>
                  </div>
                </div>

                <button
                  onClick={() => setActiveTab('overview')}
                  className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-600 hover:text-emerald-700 transition-colors shrink-0 py-1 px-2.5 rounded-lg hover:bg-slate-50"
                >
                  <LayoutDashboard className="w-3.5 h-3.5 text-slate-500" />
                  <span>Factory Overview</span>
                </button>
              </div>
            )}

            {activeTab === 'pareto' && (
              <HotspotAnalyzer
                auditResult={auditResult}
                onOpenSolutions={() => setActiveTab('recommendations')}
              />
            )}

            {activeTab === 'flow' && (
              <SankeyFlow
                auditResult={auditResult}
                auditInput={auditInput}
                onOpenSolutions={() => setActiveTab('recommendations')}
              />
            )}

            {activeTab === 'recommendations' && (
              <RecommendationCards
                recommendations={recommendations}
                activeInterventionIds={activeInterventionIds}
                onToggleIntervention={handleToggleIntervention}
                onOpenSimulator={() => setActiveTab('simulator')}
              />
            )}

            {activeTab === 'simulator' && (
              <WhatIfSimulator
                auditInput={auditInput}
                auditResult={auditResult}
                recommendations={recommendations}
                activeInterventionIds={activeInterventionIds}
                onToggleIntervention={handleToggleIntervention}
              />
            )}
          </>
        )}
      </main>

      <BottomNav activeTab={activeTab} setActiveTab={setActiveTab} />

      <AuditWizard
        isOpen={isWizardOpen}
        onClose={() => setIsWizardOpen(false)}
        auditInput={auditInput}
        onSaveAudit={handleSaveAudit}
      />

      {auditResult && (
        <ComplianceReport
          isOpen={isReportOpen}
          onClose={() => setIsReportOpen(false)}
          auditResult={auditResult}
          recommendations={recommendations}
        />
      )}

      <ChatAssistant
        auditInput={auditInput}
        auditResult={auditResult}
        recommendations={recommendations}
        activeInterventionIds={activeInterventionIds}
        onSelectTab={(tab) => setActiveTab(tab)}
        onOpenReport={() => setIsReportOpen(true)}
        onToggleIntervention={handleToggleIntervention}
      />

      <footer className="border-t border-slate-200 bg-white py-4 text-center text-xs text-slate-400 mb-14 sm:mb-0">
        EcoSpot (HackOut'26 DA-IICT) : Industrial Decarbonization & Circularity
      </footer>
      </div>
    </div>
  )
}

export default App
