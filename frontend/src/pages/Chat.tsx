import { useEffect, useRef, useState } from 'react'

interface Message {
  role: 'user' | 'assistant'
  content: string
}

interface ApplyResult {
  summary?: string
  applied?: { path: string; changed: boolean }[]
  error?: string
}

export default function Chat() {
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [streaming, setStreaming] = useState(false)
  const [applying, setApplying] = useState(false)
  const [applyMode, setApplyMode] = useState(false)
  const [fileCount, setFileCount] = useState<number | null>(null)
  const [fileList, setFileList] = useState<string[]>([])
  const [showFiles, setShowFiles] = useState(false)
  const [lastInstruction, setLastInstruction] = useState('')
  const abortRef = useRef<AbortController | null>(null)
  const bottomRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    fetch('/api/code-files')
      .then(r => r.json())
      .then((d: { files: string[]; count: number }) => {
        setFileCount(d.count)
        setFileList(d.files)
      })
      .catch(() => {})
  }, [])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, applying])

  const replaceLastAssistant = (content: string) => {
    setMessages(prev => {
      const updated = [...prev]
      const last = updated[updated.length - 1]
      if (last?.role === 'assistant') {
        updated[updated.length - 1] = { ...last, content }
      }
      return updated
    })
  }

  const appendLastAssistant = (chunk: string) => {
    setMessages(prev => {
      const updated = [...prev]
      const last = updated[updated.length - 1]
      if (last?.role === 'assistant') {
        updated[updated.length - 1] = { ...last, content: last.content + chunk }
      }
      return updated
    })
  }

  const formatApplyResult = (result: ApplyResult) => {
    if (result.error) return `[적용 실패] ${result.error}`

    const changed = result.applied?.filter(item => item.changed) ?? []
    const unchanged = result.applied?.filter(item => !item.changed) ?? []
    const lines = [
      `변경 적용 완료: ${result.summary ?? '프로젝트 파일을 수정했습니다.'}`,
      changed.length > 0 ? `수정된 파일:\n${changed.map(item => `- ${item.path}`).join('\n')}` : '',
      unchanged.length > 0 ? `변경 없음:\n${unchanged.map(item => `- ${item.path}`).join('\n')}` : '',
    ].filter(Boolean)

    return lines.join('\n\n')
  }

  const applyInstruction = async (instruction: string) => {
    const text = instruction.trim()
    if (!text || applying) return

    setApplying(true)
    setMessages(prev => [...prev, { role: 'assistant', content: '프로젝트 파일에 변경을 적용하는 중입니다...' }])

    try {
      const res = await fetch('/api/code-apply', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ instruction: text }),
      })
      const result = (await res.json()) as ApplyResult
      replaceLastAssistant(formatApplyResult(result))
    } catch (e) {
      replaceLastAssistant(`[적용 실패] ${(e as Error).message}`)
    } finally {
      setApplying(false)
    }
  }

  const send = async () => {
    const text = input.trim()
    if (!text || streaming || applying) return

    const userMsg: Message = { role: 'user', content: text }
    const history: Message[] = [...messages, userMsg]
    setLastInstruction(text)
    setMessages([...history, { role: 'assistant', content: '' }])
    setInput('')
    setStreaming(true)

    const abort = new AbortController()
    abortRef.current = abort

    try {
      const res = await fetch('/api/code-chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ messages: history }),
        signal: abort.signal,
      })

      if (!res.ok) {
        replaceLastAssistant(`[오류] 서버 응답 실패: ${res.status}`)
        return
      }

      if (!res.body) {
        replaceLastAssistant('[오류] 서버 응답 스트림이 비어 있습니다.')
        return
      }

      const reader = res.body.getReader()
      const decoder = new TextDecoder()
      let pending = ''
      let doneReceived = false

      while (!doneReceived) {
        const { done, value } = await reader.read()
        if (done) break

        pending += decoder.decode(value, { stream: true })
        const lines = pending.split('\n')
        pending = lines.pop() ?? ''

        for (const line of lines) {
          if (!line.startsWith('data: ')) continue
          const data = line.slice(6).trim()
          if (data === '[DONE]') {
            doneReceived = true
            break
          }

          try {
            const parsed = JSON.parse(data) as { chunk?: string; error?: string }
            if (parsed.error) {
              replaceLastAssistant(`[오류] ${parsed.error}`)
              doneReceived = true
              break
            }
            if (parsed.chunk) appendLastAssistant(parsed.chunk)
          } catch {
            // Ignore partial or malformed SSE payloads.
          }
        }
      }

      if (applyMode && !abort.signal.aborted) {
        await applyInstruction(text)
      }
    } catch (e) {
      if ((e as Error).name !== 'AbortError') {
        replaceLastAssistant('[오류가 발생했습니다]')
      }
    } finally {
      setStreaming(false)
      abortRef.current = null
    }
  }

  const stop = () => abortRef.current?.abort()

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      send()
    }
  }

  return (
    <div className="flex flex-col h-full max-w-4xl mx-auto px-2">
      <div className="py-3 border-b border-[#1f2937] flex items-start justify-between gap-4">
        <div>
          <h2 className="text-sm font-semibold text-slate-200">코드 어시스턴트</h2>
          <p className="text-xs text-slate-500 mt-0.5">
            프로젝트 소스코드를 참고해 답변하고, 요청 시 실제 파일 변경까지 적용합니다.
          </p>
        </div>
        <div className="flex flex-col items-end gap-2">
          {fileCount !== null && (
            <button
              onClick={() => setShowFiles(v => !v)}
              className="flex-shrink-0 text-xs text-slate-500 hover:text-slate-300 transition-colors border border-[#1f2937] rounded-lg px-3 py-1.5"
            >
              {showFiles ? '숨기기' : '보기'} {fileCount}개 파일
            </button>
          )}
          <button
            onClick={() => applyInstruction(lastInstruction)}
            disabled={!lastInstruction || streaming || applying}
            className="text-xs text-blue-300 border border-blue-700/50 rounded-lg px-3 py-1.5 hover:bg-blue-600/10 disabled:opacity-30 disabled:hover:bg-transparent transition-colors"
          >
            마지막 요청 적용
          </button>
        </div>
      </div>

      {showFiles && (
        <div className="border-b border-[#1f2937] bg-[#0d1117] px-3 py-2 max-h-48 overflow-y-auto">
          <div className="grid grid-cols-2 gap-x-4 gap-y-0.5">
            {fileList.map(f => (
              <span key={f} className="text-[10px] text-slate-600 font-mono truncate">{f}</span>
            ))}
          </div>
        </div>
      )}

      <div className="flex-1 overflow-y-auto py-4 space-y-4">
        {messages.length === 0 && (
          <div className="flex flex-col items-center justify-center h-full gap-3 text-slate-600">
            <span className="text-3xl">AI</span>
            <p className="text-sm text-center max-w-xs">
              프로젝트 코드에 대해 무엇이든 물어보세요.<br />
              실제 수정이 필요하면 아래의 파일 수정 옵션을 켜거나 적용 버튼을 누르세요.
            </p>
            <div className="flex flex-wrap gap-2 justify-center mt-2">
              {[
                '코드에서 버그나 문제점을 찾아줘',
                'LangGraph 파이프라인 개선점을 실제 코드에 반영해줘',
                'FastAPI 엔드포인트 구조를 개선해줘',
                'React 컴포넌트 구조를 정리해줘',
              ].map(hint => (
                <button
                  key={hint}
                  onClick={() => { setInput(hint); inputRef.current?.focus() }}
                  className="text-xs text-slate-500 border border-[#1f2937] rounded-lg px-3 py-1.5 hover:text-slate-300 hover:border-[#2d3748] transition-colors"
                >
                  {hint}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((msg, i) => (
          <div key={i} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
            {msg.role === 'assistant' && (
              <div className="w-6 h-6 rounded-full bg-blue-700 flex items-center justify-center text-[10px] font-bold text-white flex-shrink-0 mt-0.5 mr-2">
                AI
              </div>
            )}
            <div
              className={`max-w-[85%] text-sm leading-relaxed ${
                msg.role === 'user'
                  ? 'bg-blue-600 text-white px-4 py-2.5 rounded-2xl rounded-br-sm'
                  : 'text-slate-200'
              }`}
            >
              {msg.role === 'assistant' ? (
                <AssistantContent content={msg.content} streaming={streaming && i === messages.length - 1} />
              ) : (
                msg.content
              )}
            </div>
          </div>
        ))}
        <div ref={bottomRef} />
      </div>

      <div className="py-3 border-t border-[#1f2937]">
        <div className="flex items-center justify-between gap-3 mb-2">
          <label className="inline-flex items-center gap-2 text-xs text-slate-500">
            <input
              type="checkbox"
              checked={applyMode}
              onChange={e => setApplyMode(e.target.checked)}
              disabled={streaming || applying}
              className="accent-blue-600"
            />
            실제 파일 수정
          </label>
          {applying && <span className="text-xs text-blue-300">적용 중...</span>}
        </div>
        <div className="flex gap-2 items-end">
          <textarea
            ref={inputRef}
            rows={1}
            className="flex-1 bg-[#131c2e] border border-[#1f2937] rounded-xl px-4 py-2.5 text-sm text-slate-200 placeholder-slate-600 focus:outline-none focus:border-blue-600/60 transition-colors resize-none overflow-hidden"
            style={{ minHeight: '42px', maxHeight: '160px' }}
            placeholder="질문 입력... (Enter 전송, Shift+Enter 줄바꿈)"
            value={input}
            onChange={e => {
              setInput(e.target.value)
              e.target.style.height = 'auto'
              e.target.style.height = `${Math.min(e.target.scrollHeight, 160)}px`
            }}
            onKeyDown={handleKeyDown}
            disabled={streaming || applying}
          />
          <button
            onClick={streaming ? stop : send}
            disabled={!streaming && (!input.trim() || applying)}
            className={`flex-shrink-0 px-4 py-2.5 rounded-xl text-sm font-medium transition-colors disabled:opacity-30 ${
              streaming
                ? 'bg-red-600/20 text-red-400 hover:bg-red-600/30'
                : 'bg-blue-600 text-white hover:bg-blue-500'
            }`}
          >
            {streaming ? '중지' : '전송'}
          </button>
        </div>
      </div>
    </div>
  )
}

function AssistantContent({ content, streaming }: { content: string; streaming: boolean }) {
  if (!content) {
    return streaming ? (
      <span className="inline-flex gap-1 items-center h-5">
        <span className="w-1.5 h-1.5 bg-slate-500 rounded-full animate-bounce [animation-delay:0ms]" />
        <span className="w-1.5 h-1.5 bg-slate-500 rounded-full animate-bounce [animation-delay:150ms]" />
        <span className="w-1.5 h-1.5 bg-slate-500 rounded-full animate-bounce [animation-delay:300ms]" />
      </span>
    ) : null
  }

  const parts = content.split(/(```[\s\S]*?```)/g)

  return (
    <div className="space-y-2">
      {parts.map((part, i) => {
        if (part.startsWith('```')) {
          const firstBreak = part.indexOf('\n')
          const firstLine = firstBreak > -1 ? part.slice(3, firstBreak) : ''
          const code = firstBreak > -1
            ? part.slice(firstBreak + 1, part.lastIndexOf('```'))
            : part.replace(/```/g, '')

          return (
            <pre key={i} className="bg-[#0d1117] border border-[#1f2937] rounded-lg p-3 overflow-x-auto">
              {firstLine && (
                <div className="text-[10px] text-slate-600 mb-2 font-mono">{firstLine}</div>
              )}
              <code className="text-xs text-slate-300 font-mono whitespace-pre">{code}</code>
            </pre>
          )
        }
        return (
          <p key={i} className="whitespace-pre-wrap text-slate-200 leading-relaxed">
            {part}
          </p>
        )
      })}
    </div>
  )
}
