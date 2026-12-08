import { ChangeEvent, DragEvent, FormEvent, useEffect, useMemo, useRef, useState } from 'react';
import {
  ArrowLeft, ArrowRight, BookOpen, Check, CircleHelp, Clock3,
  FileCheck2, FilePlus2, FileSearch, FileText, FolderOpen, Gauge, LogOut, MessageCircle,
  MoreHorizontal, PanelLeftClose, PanelLeftOpen, Plus, Search, Send, ShieldCheck,
  Sparkles, Trash2, UploadCloud, X, Zap,
} from 'lucide-react';
import { api, apiBlob, DocumentItem, Message, Stats, User } from './api';

type AuthResult = { access_token: string; user: User };
type AuthMode = 'login' | 'register';

function formatDate(value: string) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'Recently added';
  return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}
function formatSize(chars: number) {
  if (chars < 1000) return `${chars} chars`;
  if (chars < 1_000_000) return `${(chars / 1000).toFixed(1)}k chars`;
  return `${(chars / 1_000_000).toFixed(1)}M chars`;
}
function shortMode(mode: string) {
  if (mode === 'openai') return 'AI answer';
  if (mode === 'ollama') return 'Local AI';
  if (mode === 'extractive_fallback') return 'Grounded fallback';
  if (mode === 'extractive') return 'Source excerpts';
  return 'Answer';
}

export default function App() {
  const [token, setToken] = useState<string>(() => localStorage.getItem('pagesage_token') || '');
  const [user, setUser] = useState<User | null>(null);
  const [booting, setBooting] = useState(Boolean(localStorage.getItem('pagesage_token')));
  const [authMode, setAuthMode] = useState<AuthMode>('login');

  useEffect(() => {
    if (!token) { setBooting(false); return; }
    let cancelled = false;
    api<{ user: User }>('/api/auth/me', token)
      .then(({ user: current }) => { if (!cancelled) setUser(current); })
      .catch(() => { if (!cancelled) { localStorage.removeItem('pagesage_token'); setToken(''); setUser(null); } })
      .finally(() => { if (!cancelled) setBooting(false); });
    return () => { cancelled = true; };
  }, [token]);

  const onAuthenticated = (result: AuthResult) => {
    localStorage.setItem('pagesage_token', result.access_token);
    setToken(result.access_token);
    setUser(result.user);
  };
  const signOut = () => {
    localStorage.removeItem('pagesage_token');
    setToken(''); setUser(null);
  };

  if (booting) return <div className="boot-screen"><div className="brand-mark large"><BookOpen size={23} /></div><div className="spinner" /><span>Opening your workspace…</span></div>;
  if (!token || !user) return <AuthScreen mode={authMode} setMode={setAuthMode} onAuthenticated={onAuthenticated} />;
  return <Workspace token={token} user={user} onSignOut={signOut} />;
}

function AuthScreen({ mode, setMode, onAuthenticated }: {
  mode: AuthMode; setMode: (mode: AuthMode) => void; onAuthenticated: (result: AuthResult) => void;
}) {
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const submit = async (event: FormEvent) => {
    event.preventDefault(); setError(''); setBusy(true);
    try {
      const result = await api<AuthResult>(`/api/auth/${mode === 'register' ? 'register' : 'login'}`, undefined, {
        method: 'POST', body: JSON.stringify({ email, password, ...(mode === 'register' ? { name } : {}) }),
      });
      onAuthenticated(result);
    } catch (err) { setError(err instanceof Error ? err.message : 'Unable to sign in.'); }
    finally { setBusy(false); }
  };
  return (
    <main className="auth-layout">
      <section className="auth-story">
        <div className="auth-brand"><div className="brand-mark"><BookOpen size={22} /></div><span>PageSage</span></div>
        <div className="story-copy">
          <span className="eyebrow"><Sparkles size={14} /> YOUR DOCUMENT RESEARCH SPACE</span>
          <h1>Read less.<br /><em>Understand</em> more.</h1>
          <p>Ask questions across your PDFs and get answers you can trace back to the exact page.</p>
          <div className="story-preview">
            <div className="preview-doc"><div className="preview-doc-top"><FileText size={17} /><span>research-paper.pdf</span><span className="preview-page">p. 08</span></div><div className="fake-lines"><i /><i /><i className="short" /><i /><i className="mid" /><i /><i className="short" /></div><div className="highlight-line">retrieval-augmented generation</div><div className="fake-lines bottom-lines"><i /><i className="mid" /><i /></div></div>
            <div className="preview-answer"><div className="answer-spark"><Sparkles size={15} /></div><div><b>Found in your document</b><p>“The retrieval step selects passages that are relevant to the query…”</p><span><FileCheck2 size={12} /> Source · Page 8</span></div></div>
          </div>
        </div>
        <div className="auth-foot"><ShieldCheck size={14} /> Your documents stay in your private workspace.</div>
      </section>
      <section className="auth-panel">
        <div className="auth-panel-inner">
          <div className="mobile-auth-brand"><div className="brand-mark"><BookOpen size={21} /></div><b>PageSage</b></div>
          <div className="auth-heading"><span className="eyebrow">{mode === 'login' ? 'WELCOME BACK' : 'GET STARTED'}</span><h2>{mode === 'login' ? 'Sign in to PageSage' : 'Create your workspace'}</h2><p>{mode === 'login' ? 'Pick up where your research left off.' : 'Your documents, answers and references in one place.'}</p></div>
          <form className="auth-form" onSubmit={submit}>
            {mode === 'register' && <label>Your name<input value={name} onChange={e => setName(e.target.value)} placeholder="e.g. Alex Morgan" autoComplete="name" required maxLength={80} /></label>}
            <label>Email address<input type="email" value={email} onChange={e => setEmail(e.target.value)} placeholder="you@example.com" autoComplete="email" required /></label>
            <label>Password<input type="password" value={password} onChange={e => setPassword(e.target.value)} placeholder="At least 8 characters" autoComplete={mode === 'login' ? 'current-password' : 'new-password'} minLength={8} required /></label>
            {error && <div className="inline-error"><CircleHelp size={15} />{error}</div>}
            <button className="primary-btn auth-submit" disabled={busy}>{busy ? <span className="spinner small" /> : null}{mode === 'login' ? 'Sign in' : 'Create account'}<ArrowRight size={17} /></button>
          </form>
          <div className="auth-switch">{mode === 'login' ? "Don't have an account?" : 'Already have an account?'} <button onClick={() => { setError(''); setMode(mode === 'login' ? 'register' : 'login'); }}>{mode === 'login' ? 'Create one' : 'Sign in'}</button></div>
          <div className="auth-note"><ShieldCheck size={14} /> Passwords are securely hashed. Your library is private to your account.</div>
        </div>
      </section>
    </main>
  );
}

function Workspace({ token, user, onSignOut }: { token: string; user: User; onSignOut: () => void }) {
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [stats, setStats] = useState<Stats>({ documents: 0, pages: 0, questions: 0 });
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [pdfUrl, setPdfUrl] = useState('');
  const [page, setPage] = useState(1);
  const [question, setQuestion] = useState('');
  const [search, setSearch] = useState('');
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState('');
  const [toast, setToast] = useState('');
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [chatOpen, setChatOpen] = useState(true);
  const [showAccount, setShowAccount] = useState(false);
  const [showHelp, setShowHelp] = useState(false);
  const [apiProvider, setApiProvider] = useState('extractive');
  const [activeView, setActiveView] = useState<'library' | 'reader'>('library');
  const fileInput = useRef<HTMLInputElement>(null);
  const searchInput = useRef<HTMLInputElement>(null);
  const chatEnd = useRef<HTMLDivElement>(null);
  const selected = documents.find(doc => doc.id === selectedId) || null;

  const loadWorkspace = async () => {
    const [docsResult, statsResult, configResult] = await Promise.all([
      api<{ documents: DocumentItem[] }>('/api/documents', token),
      api<Stats>('/api/stats', token),
      api<{ llm_provider: string }>('/api/config', token),
    ]);
    setDocuments(docsResult.documents); setStats(statsResult); setApiProvider(configResult.llm_provider);
  };

  useEffect(() => {
    let active = true;
    loadWorkspace().catch(err => { if (active) setError(err instanceof Error ? err.message : 'Unable to load workspace.'); });
    return () => { active = false; };
  }, [token]);

  useEffect(() => {
    if (!selectedId) { setMessages([]); setPdfUrl(''); return; }
    let cancelled = false;
    let createdUrl = '';
    setMessages([]); setPage(1); setPdfUrl(''); setError(''); setChatOpen(true); setActiveView('reader');
    Promise.all([
      api<{ messages: Message[] }>(`/api/documents/${selectedId}/messages`, token),
      apiBlob(`/api/documents/${selectedId}/file`, token),
    ]).then(([messageResult, blob]) => {
      if (cancelled) return;
      createdUrl = URL.createObjectURL(blob);
      setMessages(messageResult.messages); setPdfUrl(createdUrl);
    }).catch(err => { if (!cancelled) setError(err instanceof Error ? err.message : 'Unable to open document.'); });
    return () => { cancelled = true; if (createdUrl) URL.revokeObjectURL(createdUrl); };
  }, [selectedId, token]);

  useEffect(() => {
    const onShortcut = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k' && !selectedId) {
        event.preventDefault(); searchInput.current?.focus();
      }
    };
    window.addEventListener('keydown', onShortcut);
    return () => window.removeEventListener('keydown', onShortcut);
  }, [selectedId]);

  useEffect(() => { chatEnd.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }); }, [messages, busy]);

  const filteredDocs = useMemo(() => documents.filter(doc => `${doc.title} ${doc.filename}`.toLowerCase().includes(search.toLowerCase())), [documents, search]);

  const announce = (message: string) => {
    setToast(message); window.setTimeout(() => setToast(''), 2800);
  };

  const handleUpload = async (file?: File) => {
    if (!file) return;
    setError('');
    if (!file.name.toLowerCase().endsWith('.pdf') && file.type !== 'application/pdf') { setError('Choose a PDF file to upload.'); return; }
    setUploading(true);
    try {
      const body = new FormData(); body.append('file', file);
      const result = await api<{ document: DocumentItem; message: string }>('/api/documents', token, { method: 'POST', body });
      await loadWorkspace(); setSelectedId(result.document.id); setActiveView('reader');
      announce(result.message);
    } catch (err) { setError(err instanceof Error ? err.message : 'Upload failed.'); }
    finally { setUploading(false); if (fileInput.current) fileInput.current.value = ''; }
  };

  const onDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault(); setDragging(false); void handleUpload(event.dataTransfer.files?.[0]);
  };
  const onChooseFile = (event: ChangeEvent<HTMLInputElement>) => void handleUpload(event.target.files?.[0]);

  const ask = async (event?: FormEvent, preset?: string) => {
    event?.preventDefault();
    const value = (preset ?? question).trim();
    if (!selected || value.length < 3 || busy) return;
    setQuestion(''); setError(''); setBusy(true);
    try {
      await api(`/api/documents/${selected.id}/ask`, token, { method: 'POST', body: JSON.stringify({ question: value }) });
      const [messageResult] = await Promise.all([
        api<{ messages: Message[] }>(`/api/documents/${selected.id}/messages`, token), loadWorkspace(),
      ]);
      setMessages(messageResult.messages);
    } catch (err) { setError(err instanceof Error ? err.message : 'Unable to answer your question.'); }
    finally { setBusy(false); }
  };

  const clearConversation = async () => {
    if (!selected || !window.confirm('Clear all questions and answers for this document?')) return;
    try { await api(`/api/documents/${selected.id}/messages`, token, { method: 'DELETE' }); setMessages([]); await loadWorkspace(); announce('Conversation cleared.'); }
    catch (err) { setError(err instanceof Error ? err.message : 'Unable to clear conversation.'); }
  };

  const deleteDocument = async (doc: DocumentItem) => {
    if (!window.confirm(`Delete “${doc.title}” and its conversation? This cannot be undone.`)) return;
    try {
      await api(`/api/documents/${doc.id}`, token, { method: 'DELETE' });
      if (selectedId === doc.id) { setSelectedId(null); setActiveView('library'); }
      await loadWorkspace(); announce('Document deleted.');
    } catch (err) { setError(err instanceof Error ? err.message : 'Unable to delete document.'); }
  };

  const goToPage = (nextPage: number) => {
    const bounded = Math.max(1, Math.min(selected?.page_count || 1, Math.round(nextPage || 1)));
    setPage(bounded);
  };

  return (
    <div className={`app-shell ${sidebarOpen ? '' : 'sidebar-collapsed'}`}>
      <aside className="sidebar">
        <div className="sidebar-brand"><div className="brand-mark"><BookOpen size={20} /></div><span>PageSage</span><button className="icon-btn collapse-btn" aria-label="Collapse sidebar" onClick={() => setSidebarOpen(false)}><PanelLeftClose size={17} /></button></div>
        <button className={`nav-item ${activeView === 'library' && !selectedId ? 'active' : ''}`} onClick={() => { setSelectedId(null); setActiveView('library'); }}><FolderOpen size={17} /> My library <span className="nav-count">{documents.length}</span></button>
        <div className="sidebar-section-head"><span>YOUR DOCUMENTS</span><button className="tiny-icon-btn" aria-label="Upload PDF" onClick={() => fileInput.current?.click()}><Plus size={15} /></button></div>
        <div className="document-nav-list">
          {documents.slice(0, 7).map(doc => <button key={doc.id} className={`document-nav ${selectedId === doc.id ? 'selected' : ''}`} onClick={() => setSelectedId(doc.id)}><span className="mini-pdf"><FileText size={15} /></span><span className="document-nav-text"><b>{doc.title}</b><small>{doc.page_count} pages</small></span>{selectedId === doc.id && <span className="nav-dot" />}</button>)}
          {!documents.length && <div className="sidebar-empty">Your uploaded PDFs will appear here.</div>}
        </div>
        <div className="sidebar-bottom">
          <div className="sidebar-feature"><div className="feature-icon"><Zap size={16} /></div><div><b>Answers with receipts</b><p>Every response links back to its source page.</p></div></div>
          <div className="account-row">
            <div className="avatar">{user.name.slice(0, 1).toUpperCase()}</div><div className="account-copy"><b>{user.name}</b><small>{user.email}</small></div>
            <button className="icon-btn" aria-label="Account options" onClick={() => setShowAccount(!showAccount)}><MoreHorizontal size={18} /></button>
            {showAccount && <div className="account-popover"><button onClick={onSignOut}><LogOut size={15} /> Sign out</button></div>}
          </div>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="topbar-left">
            {!sidebarOpen && <button className="icon-btn" onClick={() => setSidebarOpen(true)} aria-label="Open sidebar"><PanelLeftOpen size={18} /></button>}
            <div className="breadcrumb"><span>Workspace</span><span className="crumb-slash">/</span><b>{selected ? selected.title : 'My library'}</b></div>
          </div>
          <div className="topbar-actions">
            <div className="provider-indicator"><span className={`provider-dot ${apiProvider !== 'extractive' ? 'ai' : ''}`} />{apiProvider === 'extractive' ? 'Grounded mode' : `${apiProvider} enabled`}</div>
            <button className="icon-btn help-btn" aria-label="About PageSage" onClick={() => setShowHelp(true)}><CircleHelp size={18} /></button>
            <div className="top-avatar" title={user.name}>{user.name.slice(0, 1).toUpperCase()}</div>
          </div>
        </header>

        {error && <div className="global-alert"><CircleHelp size={16} /> <span>{error}</span><button onClick={() => setError('')} aria-label="Dismiss error"><X size={15} /></button></div>}

        {selected ? (
          <section className="reader-view">
            <div className="reader-heading">
              <div className="reader-title-wrap"><button className="back-link" onClick={() => { setSelectedId(null); setActiveView('library'); }}><ArrowLeft size={15} /> Library</button><div className="reader-title-line"><span className="pdf-tile"><FileText size={20} /></span><div><h1>{selected.title}</h1><p>{selected.filename} <span>·</span> {selected.page_count} pages <span>·</span> {formatSize(selected.text_chars)}</p></div></div></div>
              <div className="reader-actions">{!chatOpen && <button className="soft-btn" onClick={() => setChatOpen(true)}><MessageCircle size={14} /> Show chat</button>}<span className={`status-pill ${selected.status === 'ready' ? 'ready' : 'warning'}`}><span />{selected.status === 'ready' ? 'Indexed' : 'Needs OCR'}</span><button className="soft-btn" onClick={clearConversation} disabled={!messages.length}><Trash2 size={15} /> Clear chat</button><button className="icon-btn" onClick={() => deleteDocument(selected)} title="Delete document"><MoreHorizontal size={19} /></button></div>
            </div>
            {selected.status === 'needs_ocr' && <div className="notice-banner"><FileSearch size={17} /><div><b>This PDF may be scanned.</b><span>No selectable text was found, so questions cannot be searched. OCR is not enabled in this version.</span></div></div>}
            <div className={`workspace-panels ${chatOpen ? '' : 'chat-hidden'}`}>
              <section className="pdf-panel">
                <div className="panel-toolbar"><div className="panel-label"><FileText size={15} /> DOCUMENT PREVIEW</div><div className="page-controls"><button className="tiny-icon-btn" onClick={() => goToPage(page - 1)} disabled={page <= 1} aria-label="Previous page"><ArrowLeft size={14} /></button><span>Page <input aria-label="Current page" value={page} onChange={e => goToPage(Number(e.target.value))} onBlur={() => goToPage(page)} type="number" min={1} max={selected.page_count} /> of {selected.page_count}</span><button className="tiny-icon-btn" onClick={() => goToPage(page + 1)} disabled={page >= selected.page_count} aria-label="Next page"><ArrowRight size={14} /></button></div></div>
                <div className="pdf-canvas">{pdfUrl ? <iframe title={`PDF preview of ${selected.filename}`} src={`${pdfUrl}#page=${page}&toolbar=1&navpanes=0&view=FitH`} /> : <div className="pdf-loading"><div className="spinner" />Loading document preview…</div>}</div>
                <div className="pdf-footer"><ShieldCheck size={13} /> Private preview · Original PDF is stored in your workspace</div>
              </section>
              <section className="chat-panel">
                <div className="chat-header"><div className="chat-title"><div className="chat-spark"><Sparkles size={16} /></div><div><b>Ask this document</b><small>Answers grounded in {selected.page_count} pages</small></div></div><div className="chat-head-actions"><span className="online-label"><i /> Ready</span><button className="tiny-icon-btn" onClick={() => setChatOpen(false)} title="Hide chat"><PanelLeftClose size={15} /></button></div></div>
                <div className="chat-messages">
                  {!messages.length && <div className="chat-welcome"><div className="welcome-orb"><Sparkles size={21} /></div><h3>Let's explore this document.</h3><p>Ask for a summary, find a specific detail, or compare ideas. Every answer includes page references.</p><div className="suggestions"><button onClick={() => void ask(undefined, 'Give me a concise overview of this document.')}> <FileSearch size={14} /> Summarize this document</button><button onClick={() => void ask(undefined, 'What are the main findings or conclusions?')}><Gauge size={14} /> Find the key findings</button><button onClick={() => void ask(undefined, 'List the important terms and explain them.')}><BookOpen size={14} /> Explain key terms</button></div></div>}
                  {messages.map(message => <div key={message.id} className={`message ${message.role}`}>
                    {message.role === 'assistant' && <div className="message-avatar"><Sparkles size={14} /></div>}
                    <div className="message-body">
                      <div className="message-meta"><b>{message.role === 'user' ? 'You' : 'PageSage'}</b>{message.role === 'assistant' && <span className="mode-chip">{shortMode(message.answer_mode)}</span>}<time>{new Date(message.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}</time></div>
                      <div className="message-content">{message.content.split(/(\[p\.\s*\d+\])/g).map((part, i) => {
                        const match = part.match(/^\[p\.\s*(\d+)\]$/);
                        return match ? <button key={i} className="inline-page-ref" onClick={() => goToPage(Number(match[1]))}>{part}</button> : <span key={i}>{part}</span>;
                      })}</div>
                      {message.role === 'assistant' && message.sources?.length > 0 && <div className="sources-block"><div className="sources-heading"><span><FileCheck2 size={13} /> SOURCES</span><span>{message.sources.length} pages</span></div><div className="source-list">{message.sources.map(source => <button key={`${message.id}-${source.chunk_id}`} className="source-card" onClick={() => goToPage(source.page)}><span className="source-page">p. {source.page}</span><span className="source-excerpt">{source.excerpt}</span><ArrowRight size={13} /></button>)}</div></div>}
                      {message.role === 'assistant' && message.answer_mode === 'extractive_fallback' && <div className="fallback-note">The AI provider was unavailable. These are direct excerpts from your PDF.</div>}
                    </div>
                  </div>)}
                  {busy && <div className="message assistant"><div className="message-avatar"><Sparkles size={14} /></div><div className="message-body"><div className="message-meta"><b>PageSage</b><span className="mode-chip">Searching document</span></div><div className="thinking"><i /><i /><i /><span>Finding relevant passages…</span></div></div></div>}
                  <div ref={chatEnd} />
                </div>
                <form className="composer" onSubmit={ask}><div className="composer-box"><textarea value={question} onChange={e => setQuestion(e.target.value)} onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); void ask(); } }} placeholder="Ask anything about this PDF…" rows={2} maxLength={2000} disabled={busy || selected.status !== 'ready'} /><div className="composer-bottom"><span><Sparkles size={12} /> Answers include page references</span><button className="send-btn" type="submit" disabled={busy || question.trim().length < 3 || selected.status !== 'ready'} aria-label="Send question"><Send size={16} /></button></div></div><div className="composer-hint">Enter to send · Shift + Enter for a new line</div></form>
              </section>
            </div>
          </section>
        ) : (
          <section className="library-view">
            <div className="library-hero"><div><span className="eyebrow">YOUR RESEARCH WORKSPACE</span><h1>Good research starts<br />with <em>better questions.</em></h1><p>Bring your PDFs. Find the signal. Keep every answer connected to its source.</p></div><div className="hero-art"><div className="hero-orbit orbit-one" /><div className="hero-orbit orbit-two" /><div className="hero-book"><BookOpen size={40} strokeWidth={1.5} /></div><div className="hero-tag tag-top"><Sparkles size={13} /> Ask anything</div><div className="hero-tag tag-bottom"><FileCheck2 size={13} /> Cited answers</div></div></div>
            <div className="stats-row"><StatCard icon={<FolderOpen size={17} />} label="Documents" value={stats.documents} foot="In your library" /><StatCard icon={<BookOpen size={17} />} label="Pages indexed" value={stats.pages.toLocaleString()} foot="Ready to search" /><StatCard icon={<MessageCircle size={17} />} label="Questions asked" value={stats.questions.toLocaleString()} foot="Across your documents" /></div>
            <div className="library-section-head"><div><h2>Your library</h2><p>All your uploaded research, in one place.</p></div><button className="primary-btn" onClick={() => fileInput.current?.click()}><Plus size={17} /> Add a PDF</button></div>
            <div className={`upload-zone ${dragging ? 'dragging' : ''} ${uploading ? 'uploading' : ''}`} onDragOver={e => { e.preventDefault(); setDragging(true); }} onDragLeave={() => setDragging(false)} onDrop={onDrop} onClick={() => !uploading && fileInput.current?.click()} role="button" tabIndex={0} onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') fileInput.current?.click(); }}>
              <div className="upload-icon">{uploading ? <div className="spinner" /> : <UploadCloud size={22} />}</div><div><b>{uploading ? 'Uploading and indexing your PDF…' : 'Drop a PDF here, or browse files'}</b><span>{uploading ? 'Extracting page text and preparing search.' : 'PDF files up to 20 MB · Text-based PDFs work best'}</span></div><span className="browse-btn">{uploading ? 'Please wait' : 'Browse files'}</span>
            </div>
            <div className="library-tools"><div className="library-count">{documents.length ? `${documents.length} ${documents.length === 1 ? 'document' : 'documents'}` : 'No documents yet'}</div><div className="search-box"><Search size={15} /><input ref={searchInput} placeholder="Search your library…" value={search} onChange={e => setSearch(e.target.value)} /><kbd>⌘ K</kbd></div></div>
            {filteredDocs.length ? <div className="document-grid">{filteredDocs.map(doc => <DocumentCard key={doc.id} doc={doc} onOpen={() => setSelectedId(doc.id)} onDelete={() => void deleteDocument(doc)} />)}</div> : <div className="empty-library"><div className="empty-illustration"><FileText size={25} /></div><h3>{search ? 'No matching documents' : 'Your library is ready for its first PDF'}</h3><p>{search ? 'Try another search term.' : 'Upload a paper, report, manual or book chapter to start asking questions.'}</p>{!search && <button className="soft-btn" onClick={() => fileInput.current?.click()}><FilePlus2 size={15} /> Upload your first PDF</button>}</div>}
            <div className="privacy-strip"><ShieldCheck size={16} /><span><b>Your work stays yours.</b> Documents are private to your account and are never used to train a model by PageSage.</span><button onClick={() => setShowHelp(true)}>How it works <ArrowRight size={13} /></button></div>
          </section>
        )}
        <input ref={fileInput} type="file" accept="application/pdf,.pdf" hidden onChange={onChooseFile} />
      </main>
      {toast && <div className="toast"><Check size={16} />{toast}</div>}
      {showHelp && <div className="modal-backdrop" onClick={() => setShowHelp(false)}><div className="help-modal" onClick={e => e.stopPropagation()}><button className="icon-btn modal-close" onClick={() => setShowHelp(false)}><X size={18} /></button><div className="modal-icon"><BookOpen size={22} /></div><span className="eyebrow">HOW PAGESAGE WORKS</span><h2>Answers you can verify.</h2><p>PageSage extracts selectable text from each PDF page, splits it into page-preserving passages, and retrieves the passages most relevant to your question.</p><div className="help-steps"><div><span>01</span><b>Upload a PDF</b><small>Your file is stored privately in your workspace.</small></div><div><span>02</span><b>Ask a question</b><small>Relevant passages are found using local full-text search.</small></div><div><span>03</span><b>Verify the source</b><small>Open any cited page directly in the document viewer.</small></div></div><div className="help-mode"><Sparkles size={16} /><span><b>{apiProvider === 'extractive' ? 'Grounded mode is active.' : `${apiProvider} mode is active.`}</b> {apiProvider === 'extractive' ? 'Answers quote relevant sentences exactly; no external AI service is required.' : 'An optional language model writes the answer using retrieved page passages. If unavailable, PageSage falls back to direct excerpts.'}</span></div><button className="primary-btn modal-done" onClick={() => setShowHelp(false)}>Got it</button></div></div>}
    </div>
  );
}

function StatCard({ icon, label, value, foot }: { icon: React.ReactNode; label: string; value: string | number; foot: string }) {
  return <div className="stat-card"><div className="stat-icon">{icon}</div><div className="stat-label">{label}</div><strong>{value}</strong><span>{foot}</span></div>;
}

function DocumentCard({ doc, onOpen, onDelete }: { doc: DocumentItem; onOpen: () => void; onDelete: () => void }) {
  return <article className="document-card"><button className="document-open" onClick={onOpen}><div className="document-card-top"><div className="document-file-icon"><FileText size={21} /></div><span className={`status-pill ${doc.status === 'ready' ? 'ready' : 'warning'}`}><span />{doc.status === 'ready' ? 'Indexed' : 'Needs OCR'}</span></div><h3>{doc.title}</h3><p>{doc.filename}</p><div className="document-card-meta"><span><BookOpen size={13} /> {doc.page_count} pages</span><span><MessageCircle size={13} /> {doc.question_count || 0} questions</span></div></button><div className="document-card-footer"><span><Clock3 size={12} /> Added {formatDate(doc.created_at)}</span><button className="tiny-icon-btn" title="Delete document" onClick={e => { e.stopPropagation(); onDelete(); }}><Trash2 size={14} /></button><button className="open-arrow" onClick={onOpen} aria-label={`Open ${doc.title}`}><ArrowRight size={16} /></button></div></article>;
}
