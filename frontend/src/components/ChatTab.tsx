import React, { useState } from 'react';
import { Send, Bot, User, BookOpen, ShieldCheck, AlertCircle } from 'lucide-react';
import { api } from '../api';
import type { AnswerItem, DocumentItem } from '../types';
import { Badge, EmptyState } from './Badge';

interface Props {
  documents: DocumentItem[];
  selectedDocIds: string[];
  notify: (type: 'success' | 'error' | 'info', msg: string) => void;
}

interface ChatTurn {
  id: string;
  question: string;
  response?: AnswerItem;
  error?: string;
}

const SUGGESTED_QUESTIONS = [
  "What are Infosys's sustainability goals and net-zero timeline?",
  'What percentage of electricity in India comes from renewable sources?',
  'What is the employee attrition rate and women representation?',
  'How does the Board oversee ESG and sustainability?',
  "What was Infosys's revenue from moon mining in 2024?",
];

export const ChatTab: React.FC<Props> = ({ documents, selectedDocIds, notify }) => {
  const [question, setQuestion] = useState('');
  const [topK, setTopK] = useState(5);
  const [loading, setLoading] = useState(false);
  const [turns, setTurns] = useState<ChatTurn[]>([]);

  const askQuestion = async (qText: string) => {
    const trimmed = qText.trim();
    if (!trimmed) return;
    if (selectedDocIds.length === 0) {
      notify('error', 'Select at least one document in the Documents tab first.');
      return;
    }
    const id = `${Date.now()}`;
    setTurns((prev) => [...prev, { id, question: trimmed }]);
    setQuestion('');
    setLoading(true);
    try {
      const res = await api.ask(trimmed, selectedDocIds, topK);
      setTurns((prev) => prev.map((t) => (t.id === id ? { ...t, response: res } : t)));
      if (res.llm_status === 'invalid_api_key' && res.llm_error) {
        notify('error', res.llm_error);
      }
    } catch (err) {
      const msg = (err as Error).message;
      setTurns((prev) => prev.map((t) => (t.id === id ? { ...t, error: msg } : t)));
      notify('error', msg);
    } finally {
      setLoading(false);
    }
  };

  if (documents.length === 0) {
    return (
      <EmptyState
        title="No documents available for Q&A"
        subtitle="Load the Infosys ESG Report or upload a PDF document in the Documents tab before asking questions."
      />
    );
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-4 gap-5">
      {/* Left sidebar: context & sample prompts */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs space-y-4 h-fit">
        <div>
          <h3 className="text-sm font-semibold text-slate-900">Active Sources</h3>
          <p className="text-xs text-slate-500 mt-0.5">
            {selectedDocIds.length} document(s) selected for grounded retrieval
          </p>
          <ul className="mt-2 space-y-1">
            {documents
              .filter((d) => selectedDocIds.includes(d.doc_id))
              .map((d) => (
                <li key={d.doc_id} className="text-xs text-slate-700 bg-slate-50 px-2.5 py-1.5 rounded border border-slate-200 truncate">
                  {d.title || d.filename}
                </li>
              ))}
          </ul>
        </div>
        <div>
          <label className="text-xs font-medium text-slate-700">Evidence Top-K Chunks</label>
          <select
            value={topK}
            onChange={(e) => setTopK(Number(e.target.value))}
            className="mt-1 w-full px-2.5 py-1.5 text-xs rounded-lg border border-slate-300"
          >
            {[3, 5, 8, 10].map((k) => (
              <option key={k} value={k}>
                Top {k} chunks
              </option>
            ))}
          </select>
        </div>
        <div>
          <h4 className="text-xs font-semibold uppercase text-slate-500 mb-2">Suggested Questions</h4>
          <div className="space-y-1.5">
            {SUGGESTED_QUESTIONS.map((sq) => (
              <button
                key={sq}
                disabled={loading}
                onClick={() => askQuestion(sq)}
                className="w-full text-left text-xs p-2 rounded-lg border border-slate-200 hover:bg-emerald-50 hover:border-emerald-200 text-slate-700 transition"
              >
                {sq}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Main chat panel */}
      <div className="lg:col-span-3 bg-white rounded-xl border border-slate-200 shadow-xs flex flex-col min-h-[540px]">
        <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Bot className="w-5 h-5 text-emerald-600" />
            <div>
              <h2 className="text-sm font-semibold text-slate-900">ESG Evidence-Grounded Chatbot</h2>
              <p className="text-xs text-slate-500">Every factual answer is grounded in retrieved chunks with page citations & verification</p>
            </div>
          </div>
        </div>

        <div className="flex-1 p-5 space-y-5 overflow-y-auto max-h-[600px]">
          {turns.length === 0 && (
            <div className="text-center py-16 text-slate-400 text-sm">
              Ask a question about the uploaded ESG report, or click a suggested question on the left.
            </div>
          )}

          {turns.map((t) => (
            <div key={t.id} className="space-y-3">
              {/* User message */}
              <div className="flex justify-end">
                <div className="max-w-xl bg-slate-900 text-white rounded-2xl rounded-tr-xs px-4 py-2.5 text-sm flex items-start gap-2">
                  <User className="w-4 h-4 mt-0.5 shrink-0 text-slate-300" />
                  <span>{t.question}</span>
                </div>
              </div>

              {/* Assistant message */}
              <div className="flex justify-start">
                <div className="max-w-3xl w-full bg-slate-50 border border-slate-200 rounded-2xl rounded-tl-xs p-4 space-y-3">
                  {!t.response && !t.error ? (
                    <div className="text-xs text-slate-500 animate-pulse">Retrieving evidence, generating grounded answer, verifying citations...</div>
                  ) : t.error ? (
                    <div className="text-xs text-rose-700 flex items-center gap-2">
                      <AlertCircle className="w-4 h-4" /> {t.error}
                    </div>
                  ) : (
                    t.response && (
                      <>
                        {t.response.llm_error && (
                          <div className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-800">
                            <strong>LLM Configuration Issue:</strong> {t.response.llm_error}
                          </div>
                        )}
                        <div className="flex flex-wrap items-center gap-2">
                          <Badge value={t.response.status} />
                          <span className="text-[11px] text-slate-500">
                            Mode: <code>{t.response.mode}</code> · Confidence {Math.round(t.response.confidence * 100)}%
                          </span>
                          {t.response.verification && t.response.verification.result !== 'n/a' && (
                            <span className="inline-flex items-center gap-1 text-[11px] font-medium text-emerald-700">
                              <ShieldCheck className="w-3.5 h-3.5" />
                              Verification: {t.response.verification.result}
                              {t.response.verification.problems?.length
                                ? ` (${t.response.verification.problems.join(', ')})`
                                : ''}
                            </span>
                          )}
                        </div>
                        <p className="text-sm text-slate-900 leading-relaxed whitespace-pre-line">{t.response.answer}</p>

                        {t.response.citations.length > 0 && (
                          <div className="pt-2 border-t border-slate-200 space-y-2">
                            <div className="text-xs font-semibold text-slate-700 flex items-center gap-1.5">
                              <BookOpen className="w-3.5 h-3.5 text-emerald-600" /> Supporting Citations ({t.response.citations.length})
                            </div>
                            <div className="grid grid-cols-1 gap-2">
                              {t.response.citations.map((c, idx) => (
                                <div key={`${c.chunk_id}-${idx}`} className="bg-white rounded-lg border border-slate-200 p-2.5 text-xs">
                                  <div className="flex items-center justify-between text-slate-700 font-medium mb-1">
                                    <span>
                                      {c.ref} · {c.doc_title || c.doc_id}
                                    </span>
                                    <span className="text-[11px] text-slate-400 font-mono">score {c.score}</span>
                                  </div>
                                  <p className="text-slate-600">{c.snippet}</p>
                                </div>
                              ))}
                            </div>
                          </div>
                        )}
                      </>
                    )
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            askQuestion(question);
          }}
          className="p-4 border-t border-slate-200 flex gap-2"
        >
          <input
            type="text"
            placeholder="Ask an ESG question about the selected document(s)..."
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            disabled={loading}
            className="flex-1 px-3.5 py-2 text-sm rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-emerald-500"
          />
          <button
            type="submit"
            disabled={loading || !question.trim()}
            className="px-4 py-2 rounded-lg bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 disabled:opacity-50 inline-flex items-center gap-1.5"
          >
            <Send className="w-4 h-4" /> Ask
          </button>
        </form>
      </div>
    </div>
  );
};
