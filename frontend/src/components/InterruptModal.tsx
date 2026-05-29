import { useEffect } from 'react'
import type { InterruptValue } from '../types'

export default function InterruptModal({
  value, onApprove,
}: {
  value: InterruptValue
  onApprove: (approved: boolean) => void
}) {
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (e.key === 'y' || e.key === 'Y' || e.key === 'Enter') onApprove(true)
      if (e.key === 'n' || e.key === 'N' || e.key === 'Escape') onApprove(false)
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [onApprove])

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      {/* Backdrop */}
      <div className="absolute inset-0 bg-black/75 backdrop-blur-sm" />

      {/* Modal */}
      <div className="relative bg-[#111827] border border-red-500/40 rounded-2xl p-8 max-w-md w-full shadow-2xl shadow-red-950/50">
        {/* Pulsing danger ring */}
        <div className="absolute inset-0 rounded-2xl border border-red-500/20 animate-pulse pointer-events-none" />

        {/* Header */}
        <div className="flex items-center gap-3 mb-5">
          <div className="w-11 h-11 rounded-xl bg-red-500/15 border border-red-500/30 flex items-center justify-center flex-shrink-0">
            <span className="text-red-400 text-xl">⚠</span>
          </div>
          <div>
            <div className="text-[10px] font-bold text-red-400 uppercase tracking-widest">
              인간 승인 필요
            </div>
            <div className="text-lg font-bold text-slate-100">비상 정지 요청</div>
          </div>
        </div>

        {/* Question */}
        <div className="bg-[#0d1117] border border-[#1f2937] rounded-xl p-4 mb-6 text-sm text-slate-300 leading-relaxed">
          {value.question || '비상 정지를 실행하시겠습니까?'}
        </div>

        {/* Hint */}
        <div className="text-[10px] text-slate-600 text-center mb-4">
          키보드: <kbd className="bg-[#1f2937] px-1.5 py-0.5 rounded text-slate-400">Y</kbd> 승인 &nbsp;·&nbsp;
          <kbd className="bg-[#1f2937] px-1.5 py-0.5 rounded text-slate-400">N</kbd> 거부 &nbsp;·&nbsp;
          60초 내 미응답 시 자동 거부
        </div>

        {/* Buttons */}
        <div className="flex gap-3">
          <button
            onClick={() => onApprove(false)}
            className="flex-1 py-3 px-4 rounded-xl border border-[#374151] bg-[#1f2937] hover:bg-[#374151] text-slate-300 font-semibold text-sm transition-colors"
          >
            거부 (N)
          </button>
          <button
            onClick={() => onApprove(true)}
            className="flex-1 py-3 px-4 rounded-xl bg-red-600 hover:bg-red-700 active:bg-red-800 text-white font-bold text-sm transition-colors border border-red-500/50 shadow-lg shadow-red-950/50"
          >
            승인 (Y)
          </button>
        </div>
      </div>
    </div>
  )
}
