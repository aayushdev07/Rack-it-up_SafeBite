import { useEffect, useRef, useState } from 'react'
import { BookOpen, ChevronDown, ChevronUp, FileText, Send, ShieldAlert, Sparkles, Trash2 } from 'lucide-react'
import PageHeader from '../components/PageHeader'
import { api } from '../services/api'

const CATEGORIES = [
  { id: null, label: 'All Topics' },
  { id: 'food_safety', label: 'Food Safety & FSSAI' },
  { id: 'nutrition', label: 'Nutrition' },
]

const STARTERS = [
  'What are the FSSAI allergen labelling rules?',
  'Which additives or INS numbers should I watch out for?',
  'How do I read daily value percentages on food labels?',
  'What foods suit my dietary profile best?',
]

function renderInline(text) {
  const tokens = text.split(/(\*\*[^*]+\*\*|\*[^*]+\*)/g)
  return tokens.map((tok, i) => {
    if (tok.startsWith('**') && tok.endsWith('**') && tok.length > 4) {
      return <strong key={i} className="font-semibold text-ink">{tok.slice(2, -2)}</strong>
    }
    if (tok.startsWith('*') && tok.endsWith('*') && tok.length > 2) {
      return <em key={i} className="italic text-muted">{tok.slice(1, -1)}</em>
    }
    return tok
  })
}

function FormattedMessage({ content }) {
  const lines = String(content || '').split('\n')
  const blocks = []
  let listItems = []

  const flushList = () => {
    if (listItems.length > 0) {
      blocks.push({ type: 'list', items: listItems })
      listItems = []
    }
  }

  for (const rawLine of lines) {
    const line = rawLine.trim()
    if (!line) {
      flushList()
      continue
    }

    const headingMatch = line.match(/^#{1,4}\s+(.*)$/)
    if (headingMatch) {
      flushList()
      const cleanHeading = headingMatch[1].replace(/^\*\*|\*\*$/g, '').replace(/:$/, '')
      blocks.push({ type: 'heading', text: cleanHeading })
      continue
    }

    const bulletMatch = line.match(/^(?:[-*•]|\d+\.)\s+(.*)$/)
    if (bulletMatch) {
      listItems.push(bulletMatch[1])
      continue
    }

    flushList()
    blocks.push({ type: 'paragraph', text: line })
  }
  flushList()

  return (
    <div className="space-y-2.5">
      {blocks.map((b, idx) => {
        if (b.type === 'heading') {
          return (
            <h3 key={idx} className="pt-1 text-sm font-bold uppercase tracking-wide text-brand">
              {renderInline(b.text)}
            </h3>
          )
        }
        if (b.type === 'list') {
          return (
            <ul key={idx} className="space-y-1.5 pl-4">
              {b.items.map((item, i) => (
                <li key={i} className="list-disc marker:text-brand">
                  {renderInline(item)}
                </li>
              ))}
            </ul>
          )
        }
        return <p key={idx}>{renderInline(b.text)}</p>
      })}
    </div>
  )
}

function SourcesDrawer({ sources }) {
  const [open, setOpen] = useState(false)
  if (!sources || sources.length === 0) return null

  return (
    <div className="mt-3 border-t border-line/80 pt-2">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="inline-flex items-center gap-1.5 text-xs font-semibold text-brand hover:underline"
      >
        <BookOpen className="h-3.5 w-3.5" aria-hidden />
        <span>{open ? 'Hide sources' : `Show sources (${sources.length})`}</span>
        {open ? <ChevronUp className="h-3.5 w-3.5" aria-hidden /> : <ChevronDown className="h-3.5 w-3.5" aria-hidden />}
      </button>

      {open && (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {sources.map((s, sIdx) => (
            <span
              key={sIdx}
              className="inline-flex items-center gap-1 rounded-lg border border-line bg-surface px-2 py-1 text-xs font-medium text-ink"
            >
              <FileText className="h-3 w-3 text-brand" aria-hidden />
              <span className="max-w-[220px] truncate">{s.source}</span>
              {s.page_start != null && (
                <span className="tabular text-muted">
                  · p.{s.page_start === s.page_end ? s.page_start : `${s.page_start}-${s.page_end}`}
                </span>
              )}
            </span>
          ))}
        </div>
      )}
    </div>
  )
}

export default function Assistant() {
  const [category, setCategory] = useState(null)
  const [input, setInput] = useState('')
  const [messages, setMessages] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const bottomRef = useRef(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, loading])

  const sendQuestion = async (rawText) => {
    const q = (rawText ?? input).trim()
    if (!q || loading) return

    const nextHistory = [...messages, { role: 'user', content: q }]
    setMessages(nextHistory)
    setInput('')
    setError('')
    setLoading(true)

    try {
      const res = await api.askChat({
        question: q,
        category,
        top_k: 5,
        history: messages.slice(-6).map(({ role, content }) => ({ role, content })),
      })
      setMessages([
        ...nextHistory,
        {
          role: 'assistant',
          content: res.answer,
          sources: res.sources || [],
        },
      ])
    } catch (e) {
      setError(e.message || 'Unable to get an answer right now.')
    } finally {
      setLoading(false)
    }
  }

  const handleSubmit = (e) => {
    e.preventDefault()
    sendQuestion()
  }

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <PageHeader
          title="SafeBite Assistant"
          subtitle="Ask questions grounded in FSSAI food safety regulations, nutrition guides, and your dietary profile."
        />
        {messages.length > 0 && (
          <button
            type="button"
            onClick={() => { setMessages([]); setError('') }}
            className="btn-secondary text-sm"
          >
            <Trash2 className="h-4 w-4" aria-hidden />
            Clear chat
          </button>
        )}
      </div>

      {/* Knowledge base scope selector */}
      <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Knowledge scope">
        {CATEGORIES.map((c) => {
          const active = category === c.id
          return (
            <button
              key={String(c.id)}
              type="button"
              onClick={() => setCategory(c.id)}
              className={`chip transition-colors ${
                active
                  ? 'border-brand bg-brand text-brand-ink'
                  : 'border-line bg-surface text-ink hover:border-ink/40'
              }`}
            >
              {c.label}
            </button>
          )
        })}
      </div>

      {/* Chat transcript panel */}
      <div className="panel flex min-h-[420px] flex-col justify-between p-4 sm:p-5">
        {messages.length === 0 ? (
          <div className="my-auto py-8 text-center">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-brand-soft text-brand">
              <Sparkles className="h-6 w-6" aria-hidden />
            </div>
            <h2 className="type-title mt-3 text-lg">Ask anything about food labels &amp; safety</h2>
            <p className="mx-auto mt-1 max-w-md text-sm text-muted">
              Answers are retrieved from your indexed FSSAI &amp; nutrition documents and tailored to your saved allergies and health goals.
            </p>
            <div className="mt-5 flex flex-wrap justify-center gap-2">
              {STARTERS.map((q) => (
                <button
                  key={q}
                  type="button"
                  onClick={() => sendQuestion(q)}
                  className="rounded-xl border border-line bg-paper px-3 py-2 text-left text-sm font-medium text-ink transition-colors hover:border-brand hover:bg-brand-soft/50"
                >
                  {q}
                </button>
              ))}
            </div>
          </div>
        ) : (
          <div className="space-y-4 overflow-y-auto pr-1">
            {messages.map((m, idx) => (
              <div
                key={idx}
                className={`flex flex-col ${m.role === 'user' ? 'items-end' : 'items-start'}`}
              >
                <div
                  className={`max-w-[90%] rounded-2xl px-4 py-3 text-[0.95rem] leading-relaxed ${
                    m.role === 'user'
                      ? 'bg-brand text-brand-ink'
                      : 'border border-line bg-paper text-ink'
                  }`}
                >
                  {m.role === 'user' ? (
                    <p className="whitespace-pre-wrap">{m.content}</p>
                  ) : (
                    <>
                      <FormattedMessage content={m.content} />
                      <SourcesDrawer sources={m.sources} />
                    </>
                  )}
                </div>
              </div>
            ))}

            {loading && (
              <div className="flex items-start">
                <div className="rounded-2xl border border-line bg-paper px-4 py-3 text-sm text-muted">
                  Searching FSSAI &amp; nutrition knowledge base…
                </div>
              </div>
            )}
            <div ref={bottomRef} />
          </div>
        )}

        {error && (
          <div className="mt-3 flex items-center gap-2 rounded-xl border border-high/30 bg-high-soft px-3.5 py-2.5 text-sm font-medium text-high">
            <ShieldAlert className="h-4 w-4 shrink-0" aria-hidden />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="mt-4 flex gap-2 border-t border-line pt-3">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask about allergens, INS codes, FSSAI rules, or nutrition…"
            className="field flex-1"
            disabled={loading}
            maxLength={1000}
            aria-label="Ask SafeBite Assistant"
          />
          <button
            type="submit"
            disabled={loading || !input.trim()}
            className="btn-primary shrink-0 px-4"
            aria-label="Send message"
          >
            <Send className="h-4 w-4" aria-hidden />
            <span className="hidden sm:inline">Ask</span>
          </button>
        </form>
      </div>

      <p className="text-center text-xs text-muted">
        Informational guidance only based on regulatory &amp; nutrition documents — not medical advice.
      </p>
    </div>
  )
}