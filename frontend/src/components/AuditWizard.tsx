import React, { useState, useRef, useEffect } from 'react'
import type { AuditInput, ProcessStage } from '@/types/audit'
import { parseAuditCSV } from '@/services/csvParser'
import { Plus, Trash2, Check, Upload, FileSpreadsheet } from 'lucide-react'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'

interface AuditWizardProps {
  isOpen: boolean
  onClose: () => void
  auditInput: AuditInput
  onSaveAudit: (updated: AuditInput) => void
}

export const AuditWizard: React.FC<AuditWizardProps> = ({
  isOpen,
  onClose,
  auditInput,
  onSaveAudit,
}) => {
  const [formData, setFormData] = useState<AuditInput>(
    JSON.parse(JSON.stringify(auditInput))
  )
  const [csvError, setCsvError] = useState<string | null>(null)
  const fileInputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    if (isOpen) {
      setFormData(JSON.parse(JSON.stringify(auditInput)))
      setCsvError(null)
    }
  }, [isOpen, auditInput])

  const handleStageChange = (
    index: number,
    field: keyof ProcessStage,
    value: any
  ) => {
    const updatedStages = [...formData.stages]
    updatedStages[index] = { ...updatedStages[index], [field]: value }
    setFormData({ ...formData, stages: updatedStages })
  }

  const handleAddStage = () => {
    const newStage: ProcessStage = {
      id: `stg-custom-${Date.now().toString().slice(-4)}`,
      name: 'New Manufacturing Stage',
      category: 'thermal',
      fuel_type: 'coal',
      fuel_consumption_amount: 5000,
      fuel_unit: 'kg',
      electricity_kwh: 4500,
      raw_materials: [],
      waste_streams: [],
      operating_hours_per_month: 400,
      monthly_production_output_kg: 10000,
    }
    setFormData({ ...formData, stages: [...formData.stages, newStage] })
  }

  const handleRemoveStage = (index: number) => {
    const updatedStages = formData.stages.filter((_, i) => i !== index)
    setFormData({ ...formData, stages: updatedStages })
  }

  const handleCSVUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    setCsvError(null)
    if (e.target.files && e.target.files[0]) {
      const file = e.target.files[0]
      const reader = new FileReader()
      reader.onload = (event) => {
        try {
          const content = event.target?.result as string
          const parsed = parseAuditCSV(
            content,
            file.name.replace('.csv', ''),
            formData.industry_type
          )
          setFormData(parsed)
        } catch (err: any) {
          setCsvError(err.message || 'Failed to parse CSV file.')
        }
      }
      reader.readAsText(file)
    }
  }

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    onSaveAudit(formData)
    onClose()
  }

  return (
    <Dialog open={isOpen} onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-4xl max-h-[90vh] p-0 overflow-hidden border border-slate-200">
        <DialogHeader className="p-5 sm:p-6 pb-4 border-b border-slate-100 bg-slate-50/50">
          <DialogTitle className="text-base sm:text-lg">
            Factory Machinery & Audit Editor
          </DialogTitle>
          <p className="text-xs text-slate-500">
            Adjust machine fuel, power, and output or upload your factory CSV data
          </p>
        </DialogHeader>

        <form
          onSubmit={handleSubmit}
          className="p-5 sm:p-6 overflow-y-auto space-y-5 text-xs max-h-[calc(90vh-130px)]"
        >
          {/* CSV Quick Import Banner */}
          <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 flex flex-col sm:flex-row items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div className="w-9 h-9 rounded-xl bg-emerald-50 border border-emerald-200 flex items-center justify-center text-emerald-600 shrink-0">
                <FileSpreadsheet className="w-4 h-4" />
              </div>
              <div>
                <span className="font-bold text-slate-900 text-xs block">
                  Quick CSV Spreadsheet Upload
                </span>
                <span className="text-slate-500 text-[11px]">
                  Upload factory machine data in CSV format
                </span>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <input
                type="file"
                ref={fileInputRef}
                onChange={handleCSVUpload}
                accept=".csv"
                className="hidden"
              />
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => fileInputRef.current?.click()}
                className="gap-1.5 h-8"
              >
                <Upload className="w-3.5 h-3.5 text-slate-600" />
                Upload Factory CSV
              </Button>
            </div>
          </div>

          {csvError && (
            <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs">
              {csvError}
            </div>
          )}

          {/* General Facility Info */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 bg-slate-50/50 p-4 rounded-xl border border-slate-200">
            <div>
              <label className="block text-slate-600 font-bold mb-1">
                Facility Name
              </label>
              <input
                type="text"
                value={formData.facility_name}
                onChange={(e) =>
                  setFormData({ ...formData, facility_name: e.target.value })
                }
                className="w-full bg-white border border-slate-300 rounded-lg px-3 py-1.5 text-slate-900 font-semibold focus:border-emerald-600 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-slate-600 font-bold mb-1">
                Industry Sector
              </label>
              <input
                type="text"
                value={formData.industry_type}
                onChange={(e) =>
                  setFormData({ ...formData, industry_type: e.target.value })
                }
                className="w-full bg-white border border-slate-300 rounded-lg px-3 py-1.5 text-slate-900 font-semibold focus:border-emerald-600 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-slate-600 font-bold mb-1">
                Operating Location
              </label>
              <input
                type="text"
                value={formData.location}
                onChange={(e) =>
                  setFormData({ ...formData, location: e.target.value })
                }
                className="w-full bg-white border border-slate-300 rounded-lg px-3 py-1.5 text-slate-900 font-semibold focus:border-emerald-600 focus:outline-none"
              />
            </div>
          </div>

          {/* Process Stages List */}
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-bold text-slate-950 uppercase tracking-wider">
                Process Stages ({formData.stages.length})
              </h3>
              <Button
                type="button"
                size="sm"
                onClick={handleAddStage}
                className="h-8 bg-emerald-600 hover:bg-emerald-700 text-white gap-1.5"
              >
                <Plus className="w-3.5 h-3.5" /> Add Stage
              </Button>
            </div>

            <div className="space-y-3">
              {formData.stages.map((stage, idx) => (
                <div
                  key={stage.id}
                  className="bg-slate-50 border border-slate-200 rounded-xl p-3.5 space-y-3"
                >
                  <div className="flex items-center justify-between gap-3">
                    <span className="font-mono font-bold text-emerald-700">
                      #{idx + 1}
                    </span>
                    <input
                      type="text"
                      value={stage.name}
                      onChange={(e) =>
                        handleStageChange(idx, 'name', e.target.value)
                      }
                      placeholder="Stage Name"
                      className="flex-1 bg-white border border-slate-300 rounded-lg px-3 py-1.5 text-slate-900 font-semibold focus:border-emerald-600 focus:outline-none"
                    />
                    <select
                      value={stage.category}
                      onChange={(e) =>
                        handleStageChange(idx, 'category', e.target.value)
                      }
                      className="bg-white border border-slate-300 rounded-lg px-2.5 py-1.5 text-slate-700 focus:border-emerald-600 focus:outline-none font-medium"
                    >
                      <option value="thermal">Thermal</option>
                      <option value="electrical">Electrical</option>
                      <option value="chemical">Chemical</option>
                      <option value="mechanical">Mechanical</option>
                      <option value="effluent">Effluent</option>
                    </select>
                    {formData.stages.length > 1 && (
                      <button
                        type="button"
                        onClick={() => handleRemoveStage(idx)}
                        className="p-1.5 text-slate-400 hover:text-rose-600 rounded-lg transition-colors"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    )}
                  </div>

                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-slate-700">
                    <div>
                      <label className="block text-slate-500 text-[10px] font-medium mb-1">
                        Fuel Type
                      </label>
                      <select
                        value={stage.fuel_type || 'none'}
                        onChange={(e) =>
                          handleStageChange(idx, 'fuel_type', e.target.value)
                        }
                        className="w-full bg-white border border-slate-300 rounded-lg px-2 py-1 text-slate-800 font-medium focus:border-emerald-600 focus:outline-none"
                      >
                        <option value="coal">Coal (2.42 kg/kg)</option>
                        <option value="natural_gas">Natural Gas (2.05 kg/m3)</option>
                        <option value="diesel">Diesel (2.68 kg/L)</option>
                        <option value="furnace_oil">Furnace Oil (3.18 kg/L)</option>
                        <option value="lpg">LPG (2.98 kg/kg)</option>
                        <option value="biomass">Biomass (0.08 kg/kg)</option>
                        <option value="none">None (0.0)</option>
                      </select>
                    </div>

                    <div>
                      <label className="block text-slate-500 text-[10px] font-medium mb-1">
                        Fuel Consumed
                      </label>
                      <input
                        type="number"
                        min="0"
                        value={stage.fuel_consumption_amount}
                        onChange={(e) =>
                          handleStageChange(
                            idx,
                            'fuel_consumption_amount',
                            Number(e.target.value)
                          )
                        }
                        className="w-full bg-white border border-slate-300 rounded-lg px-2 py-1 text-slate-900 font-mono focus:border-emerald-600 focus:outline-none"
                      />
                    </div>

                    <div>
                      <label className="block text-slate-500 text-[10px] font-medium mb-1">
                        Electricity (kWh/mo)
                      </label>
                      <input
                        type="number"
                        min="0"
                        value={stage.electricity_kwh}
                        onChange={(e) =>
                          handleStageChange(
                            idx,
                            'electricity_kwh',
                            Number(e.target.value)
                          )
                        }
                        className="w-full bg-white border border-slate-300 rounded-lg px-2 py-1 text-slate-900 font-mono focus:border-emerald-600 focus:outline-none"
                      />
                    </div>

                    <div>
                      <label className="block text-slate-500 text-[10px] font-medium mb-1">
                        Stage Output (kg/mo)
                      </label>
                      <input
                        type="number"
                        min="1"
                        value={stage.monthly_production_output_kg}
                        onChange={(e) =>
                          handleStageChange(
                            idx,
                            'monthly_production_output_kg',
                            Number(e.target.value)
                          )
                        }
                        className="w-full bg-white border border-slate-300 rounded-lg px-2 py-1 text-slate-900 font-mono focus:border-emerald-600 focus:outline-none"
                      />
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="border-t border-slate-100 pt-4 flex items-center justify-end gap-2">
            <Button type="button" variant="outline" onClick={onClose} className="h-9">
              Cancel
            </Button>
            <Button
              type="submit"
              className="h-9 bg-emerald-600 hover:bg-emerald-700 text-white gap-2"
            >
              <Check className="w-4 h-4" /> Save & Recalculate Factory Audit
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  )
}
