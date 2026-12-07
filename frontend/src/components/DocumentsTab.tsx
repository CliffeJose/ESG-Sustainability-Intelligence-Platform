import React, { useState } from 'react';
import { Upload, FileCheck2, RefreshCw, Search, Trash2, Database, Sparkles } from 'lucide-react';
import { api } from '../api';
import type { DocumentItem, ExtractedMetric, SearchResult } from '../types';
import { Badge, EmptyState } from './Badge';

interface Props {
  documents: DocumentItem[];
  selectedDocIds: string[];
  onToggleDoc: (docId: string) => void;
  onRefresh: () => Promise<void>;
  notify: (type: 'success' | 'error' | 'info', msg: string) => void;
}

export const DocumentsTab: React.FC<Props> = ({
  documents,
  selectedDocIds,
  onToggleDoc,
  onRefresh,
  notify,
}) => {
  const [file, setFile] = useState<File | null>(null);
  const [company, setCompany] = useState('');
  const [period, setPeriod] = useState('');
  const [autoProcess, setAutoProcess] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [processingId, setProcessingId] = useState<string | null>(null);

  const [inspectDocId, setInspectDocId] = useState<string | null>(null);
  const [catFilter, setCatFilter] = useState<string>('');
  const [docMetrics, setDocMetrics] = useState<ExtractedMetric[]>([]);
  const [docChunks, setDocChunks] = useState<Array<{ chunk_id: string; page: number | null; ref: string; text: string }>>([]);
  const [loadingInspect, setLoadingInspect] = useState(false);

  const [searchQuery, setSearchQuery] = useState('');
  const [searching, setSearching] = useState(false);
  const [searchResult, setSearchResult] = useState<SearchResult | null>(null);

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!file) return;
    setUploading(true);
    try {
      const res = await api.uploadDocument(file, { company, period, auto_process: autoProcess });
      await onRefresh();
      if (res.duplicate) {
        notify('info', res.message || `Duplicate file detected; reusing ${res.doc_id}`);
      } else {
        notify('success', `Uploaded ${res.filename} (${res.processing_status})`);
      }
      setFile(null);
    } catch (err) {
      notify('error', (err as Error).message);
    } finally {
      setUploading(false);
    }
  };

  const handleLoadSample = async () => {
    setUploading(true);
    try {
      const doc = await api.loadSampleDocument();
      await onRefresh();
      notify('success', `Registered ${doc.title || doc.filename} (${doc.doc_id})`);
    } catch (err) {
      notify('error', (err as Error).message);
    } finally {
      setUploading(false);
    }
  };

  const handleProcess = async (docId: string, force = false) => {
    setProcessingId(docId);
    try {
      const res = await api.processDocument(docId, force);
      await onRefresh();
      notify(
        'success',
        `Processed ${docId}: ${res.document.chunks_count ?? 0} chunks, ${res.document.metrics_count ?? 0} extracted metrics.`,
      );
      if (inspectDocId === docId) {
        await inspectDocument(docId, catFilter);
      }
    } catch (err) {
      notify('error', (err as Error).message);
    } finally {
      setProcessingId(null);
    }
  };

  const handleDelete = async (docId: string) => {
    try {
      await api.deleteDocument(docId);
      await onRefresh();
      if (inspectDocId === docId) {
        setInspectDocId(null);
        setDocMetrics([]);
        setDocChunks([]);
      }
      notify('success', `Deleted document ${docId}`);
    } catch (err) {
      notify('error', (err as Error).message);
    }
  };

  const inspectDocument = async (docId: string, category = catFilter) => {
    setInspectDocId(docId);
    setLoadingInspect(true);
    try {
      const [m, c] = await Promise.all([
        api.documentMetrics(docId, category || undefined),
        api.documentChunks(docId),
      ]);
      setDocMetrics(m);
      setDocChunks(c.chunks);
    } catch (err) {
      notify('error', (err as Error).message);
    } finally {
      setLoadingInspect(false);
    }
  };

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!searchQuery.trim() || selectedDocIds.length === 0) return;
    setSearching(true);
    try {
      const res = await api.search(searchQuery, selectedDocIds, 5);
      setSearchResult(res);
    } catch (err) {
      notify('error', (err as Error).message);
    } finally {
      setSearching(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Upload + Sample Bar */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <form onSubmit={handleUpload} className="lg:col-span-2 bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
              <Upload className="w-4 h-4 text-emerald-600" /> Upload ESG Document
            </h2>
            <span className="text-xs text-slate-500">PDF, XLSX, DOCX, CSV, TXT, HTML · Duplicate SHA-256 protected</span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <label className="sm:col-span-3 flex items-center justify-between px-4 py-3 rounded-lg border border-dashed border-slate-300 bg-slate-50 hover:bg-slate-100 cursor-pointer">
              <span className="text-sm text-slate-700 truncate">
                {file ? `${file.name} (${(file.size / 1024).toFixed(1)} KB)` : 'Choose a PDF or ESG report file...'}
              </span>
              <input
                type="file"
                accept=".pdf,.xlsx,.xlsm,.docx,.txt,.md,.csv,.html,.htm"
                className="hidden"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
              />
              <span className="text-xs font-medium text-emerald-700">Browse</span>
            </label>
            <input
              type="text"
              placeholder="Company (e.g. Infosys)"
              value={company}
              onChange={(e) => setCompany(e.target.value)}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-emerald-500"
            />
            <input
              type="text"
              placeholder="Period (e.g. FY2025)"
              value={period}
              onChange={(e) => setPeriod(e.target.value)}
              className="px-3 py-2 text-sm rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-emerald-500"
            />
            <label className="flex items-center gap-2 text-xs text-slate-700 px-2">
              <input
                type="checkbox"
                checked={autoProcess}
                onChange={(e) => setAutoProcess(e.target.checked)}
                className="rounded border-slate-300 text-emerald-600"
              />
              Extract & index on upload
            </label>
          </div>
          <div className="flex justify-end">
            <button
              type="submit"
              disabled={!file || uploading}
              className="px-4 py-2 rounded-lg bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 disabled:opacity-50"
            >
              {uploading ? 'Uploading...' : 'Upload Document'}
            </button>
          </div>
        </form>

        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs flex flex-col justify-between">
          <div>
            <h2 className="text-base font-semibold text-slate-900 flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-indigo-600" /> Bundled Benchmark Report
            </h2>
            <p className="mt-1.5 text-xs text-slate-600 leading-relaxed">
              Load the bundled <strong>Infosys ESG Report 2024–25</strong> (77 pages, <code>infosys_esg.pdf</code>) as a primary evidence source.
            </p>
          </div>
          <button
            onClick={handleLoadSample}
            disabled={uploading}
            className="mt-4 w-full px-4 py-2.5 rounded-lg bg-slate-900 text-white text-sm font-medium hover:bg-slate-800 disabled:opacity-50"
          >
            {uploading ? 'Loading...' : 'Load Infosys ESG Report 2024–25'}
          </button>
        </div>
      </div>

      {/* Document Registry Table */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
        <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
          <h3 className="text-sm font-semibold text-slate-900">Registered Documents ({documents.length})</h3>
          <span className="text-xs text-slate-500">Checked documents are used for Q&A, Search, and Workflow Runs</span>
        </div>
        {documents.length === 0 ? (
          <div className="p-6">
            <EmptyState
              title="No documents uploaded"
              subtitle="Upload an ESG report or click 'Load Infosys ESG Report 2024–25' above."
            />
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-50 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3">Use</th>
                  <th className="px-4 py-3">Document</th>
                  <th className="px-4 py-3">Company / Period</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Extracted</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {documents.map((d) => {
                  const selected = selectedDocIds.includes(d.doc_id);
                  const isBusy = processingId === d.doc_id;
                  return (
                    <tr key={d.doc_id} className={selected ? 'bg-emerald-50/30' : ''}>
                      <td className="px-4 py-3">
                        <input
                          type="checkbox"
                          checked={selected}
                          onChange={() => onToggleDoc(d.doc_id)}
                          className="rounded border-slate-300 text-emerald-600"
                        />
                      </td>
                      <td className="px-4 py-3">
                        <div className="font-medium text-slate-900">{d.title || d.filename}</div>
                        <div className="text-xs text-slate-500 font-mono">{d.doc_id}</div>
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-600">
                        {d.company || '—'} · {d.period || '—'}
                      </td>
                      <td className="px-4 py-3">
                        <Badge value={d.processing_status || 'uploaded'} />
                        {d.extraction_error && <p className="text-[11px] text-rose-600 mt-1">{d.extraction_error}</p>}
                      </td>
                      <td className="px-4 py-3 text-xs text-slate-600">
                        {d.processing_status === 'processed'
                          ? `${d.pages_count ?? '?'} pages · ${d.chunks_count ?? 0} chunks · ${d.metrics_count ?? 0} metrics`
                          : 'Not yet extracted'}
                      </td>
                      <td className="px-4 py-3 text-right space-x-2 whitespace-nowrap">
                        <button
                          onClick={() => handleProcess(d.doc_id, d.processing_status === 'processed')}
                          disabled={isBusy}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-300 text-xs font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
                        >
                          <RefreshCw className={`w-3.5 h-3.5 ${isBusy ? 'animate-spin' : ''}`} />
                          {isBusy ? 'Processing...' : d.processing_status === 'processed' ? 'Re-process' : 'Process'}
                        </button>
                        <button
                          onClick={() => inspectDocument(d.doc_id)}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-900 text-white text-xs font-medium hover:bg-slate-800"
                        >
                          <Database className="w-3.5 h-3.5" /> Inspect
                        </button>
                        {d.origin !== 'sample' && (
                          <button
                            onClick={() => handleDelete(d.doc_id)}
                            title="Delete document"
                            className="inline-flex items-center p-1.5 rounded-lg text-rose-600 hover:bg-rose-50"
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Semantic Search */}
      <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
            <Search className="w-4 h-4 text-emerald-600" /> Hybrid Semantic + BM25 Evidence Search
          </h3>
          <span className="text-xs text-slate-500">Searching {selectedDocIds.length} selected document(s)</span>
        </div>
        <form onSubmit={handleSearch} className="flex gap-2">
          <input
            type="text"
            placeholder="Search evidence (e.g. renewable electricity, Scope 3, attrition, board ESG committee)..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="flex-1 px-3 py-2 text-sm rounded-lg border border-slate-300 focus:outline-none focus:ring-2 focus:ring-emerald-500"
          />
          <button
            type="submit"
            disabled={searching || selectedDocIds.length === 0 || !searchQuery.trim()}
            className="px-4 py-2 rounded-lg bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 disabled:opacity-50"
          >
            {searching ? 'Searching...' : 'Retrieve Evidence'}
          </button>
        </form>
        {searchResult && (
          <div className="space-y-2.5">
            <div className="text-xs text-slate-500 flex flex-wrap gap-3">
              <span>Mode: <strong>{searchResult.mode}</strong></span>
              <span>Matches: <strong>{searchResult.evidence.length}</strong></span>
              <span>Duplicates filtered: <strong>{searchResult.duplicates.length}</strong></span>
              <span>Independent sources: <strong>{searchResult.independent_sources}</strong></span>
            </div>
            {searchResult.evidence.length === 0 ? (
              <p className="text-xs text-slate-500">No matching chunks found in the selected document(s).</p>
            ) : (
              <div className="grid grid-cols-1 gap-2.5">
                {searchResult.evidence.map((ev) => (
                  <div key={ev.chunk_id} className="p-3 rounded-lg border border-slate-200 bg-slate-50">
                    <div className="flex items-center justify-between text-xs mb-1">
                      <span className="font-semibold text-emerald-800">{ev.ref} ({ev.doc_title || ev.doc_id})</span>
                      <span className="text-slate-500 font-mono">
                        RRF {ev.score} · BM25 {ev.bm25} {ev.semantic !== null ? `· Sem ${ev.semantic}` : ''}
                      </span>
                    </div>
                    <p className="text-xs text-slate-700 whitespace-pre-line">{ev.text}</p>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Extracted Metrics & Chunks Inspector */}
      {inspectDocId && (
        <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="text-sm font-semibold text-slate-900 flex items-center gap-2">
                <FileCheck2 className="w-4 h-4 text-emerald-600" /> Extracted ESG Metrics & Chunks ({inspectDocId})
              </h3>
              <p className="text-xs text-slate-500">Normalized deterministic extraction mapped to E/S/G & reporting frameworks</p>
            </div>
            <div className="flex items-center gap-2">
              {['', 'E', 'S', 'G'].map((cat) => (
                <button
                  key={cat || 'ALL'}
                  onClick={() => {
                    setCatFilter(cat);
                    inspectDocument(inspectDocId, cat);
                  }}
                  className={`px-2.5 py-1 rounded-lg text-xs font-medium border ${
                    catFilter === cat ? 'bg-slate-900 text-white border-slate-900' : 'bg-white text-slate-700 border-slate-300'
                  }`}
                >
                  {cat ? (cat === 'E' ? 'Environment' : cat === 'S' ? 'Social' : 'Governance') : 'All'}
                </button>
              ))}
            </div>
          </div>

          {loadingInspect ? (
            <p className="text-xs text-slate-500">Loading extracted metrics and chunks...</p>
          ) : (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              <div>
                <h4 className="text-xs font-semibold uppercase text-slate-500 mb-2">Extracted Metrics ({docMetrics.length})</h4>
                {docMetrics.length === 0 ? (
                  <p className="text-xs text-slate-400">No deterministic regex metrics matched (click Process or use LLM Q&A for chart/prose pages).</p>
                ) : (
                  <div className="space-y-2 max-h-96 overflow-y-auto pr-1">
                    {docMetrics.map((m) => (
                      <div key={m.metric_id} className="p-3 rounded-lg border border-slate-200 bg-slate-50">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-semibold text-slate-900">{m.label}</span>
                          {m.category && <Badge value={m.category} />}
                        </div>
                        <div className="mt-1 text-sm font-bold text-emerald-700">
                          {m.value.toLocaleString()} {m.unit || ''}{' '}
                          <span className="text-xs font-normal text-slate-500">({m.period || 'period unspecified'})</span>
                        </div>
                        <div className="mt-1 text-[11px] text-slate-500">
                          {m.ref} · Confidence {Math.round(m.confidence * 100)}% · {(m.frameworks || []).join(', ')}
                        </div>
                        <p className="mt-1 text-[11px] text-slate-600 line-clamp-2">{m.raw}</p>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div>
                <h4 className="text-xs font-semibold uppercase text-slate-500 mb-2">Sample Extracted Chunks ({docChunks.length} shown)</h4>
                <div className="space-y-2 max-h-96 overflow-y-auto pr-1">
                  {docChunks.map((c) => (
                    <div key={c.chunk_id} className="p-3 rounded-lg border border-slate-200 bg-slate-50">
                      <div className="text-[11px] font-semibold text-slate-700 mb-1">{c.ref}</div>
                      <p className="text-xs text-slate-600 line-clamp-4">{c.text}</p>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
