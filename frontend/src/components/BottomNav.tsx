import React from 'react'
import {
  LayoutDashboard,
  Flame,
  GitFork,
  Sparkles,
  Sliders,
} from 'lucide-react'
import { cn } from '@/lib/utils'

interface BottomNavProps {
  activeTab: 'overview' | 'pareto' | 'flow' | 'recommendations' | 'simulator'
  setActiveTab: (tab: 'overview' | 'pareto' | 'flow' | 'recommendations' | 'simulator') => void
}

export const BottomNav: React.FC<BottomNavProps> = ({ activeTab, setActiveTab }) => {
  const items = [
    {
      id: 'overview',
      label: 'Overview',
      icon: LayoutDashboard,
    },
    {
      id: 'pareto',
      label: 'Hotspots',
      icon: Flame,
    },
    {
      id: 'flow',
      label: 'Flow',
      icon: GitFork,
    },
    {
      id: 'recommendations',
      label: 'Solutions',
      icon: Sparkles,
    },
    {
      id: 'simulator',
      label: 'Simulator',
      icon: Sliders,
    },
  ] as const

  return (
    <nav className="sm:hidden fixed bottom-0 inset-x-0 z-40 bg-white/95 backdrop-blur-md border-t border-slate-200 shadow-lg px-2 pt-1.5 pb-safe pb-2">
      <div className="flex items-center justify-around">
        {items.map((item) => {
          const Icon = item.icon
          const isActive = activeTab === item.id

          return (
            <button
              key={item.id}
              onClick={() => setActiveTab(item.id)}
              className={cn(
                'relative flex flex-col items-center justify-center min-w-[58px] min-h-[44px] py-1 px-2 rounded-xl transition-all',
                isActive
                  ? 'text-emerald-700 font-bold bg-emerald-50/90 shadow-xs'
                  : 'text-slate-400 hover:text-slate-600 font-medium'
              )}
            >
              {isActive && (
                <span className="absolute -top-1 w-5 h-0.5 bg-emerald-600 rounded-full" />
              )}
              <Icon
                className={cn(
                  'w-5 h-5 transition-transform',
                  isActive ? 'scale-110 text-emerald-600' : 'text-slate-400'
                )}
              />
              <span className="text-[10px] mt-0.5 tracking-tight">{item.label}</span>
            </button>
          )
        })}
      </div>
    </nav>
  )
}
