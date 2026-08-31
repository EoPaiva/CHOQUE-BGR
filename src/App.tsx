import { useMemo, useState, type ReactNode } from 'react'
import { Link, Navigate, Route, Routes, useLocation, useNavigate, useParams } from 'react-router-dom'
import {
  Activity, AlertTriangle, ArrowRight, BarChart3, Bell, BookOpen, Bot, Check, ChevronRight,
  CircleDot, Clock3, Command, Database, FileClock, FileText, Gauge, GitBranch, Home,
  LayoutDashboard, LockKeyhole, Menu, Network, PanelLeft, Search, Settings, Shield,
  ShieldCheck, Tags, Ticket, UserRound, Users, X,
} from 'lucide-react'
import { areas, functionMap, getFunction, type FunctionArea, type FunctionEntry } from './data/functionMap'

const iconBySlug: Record<string, typeof Activity> = {
  landing: Home, recruitment: UserRound, evaluation: FileText, application: Check, access: LockKeyhole,
  dashboard: LayoutDashboard, readiness: Gauge, patrols: Network, shifts: Clock3, 'live-personnel': Users,
  members: Users, career: Shield, qualifications: ShieldCheck, training: BookOpen, activity: Activity,
  requests: FileText, 'inbox-tickets': Ticket, discipline: AlertTriangle, 'recruits-admin': UserRound,
  'tags-identity': Tags, 'special-units': Shield, financial: BarChart3, 'analytics-reports': BarChart3,
  'changes-audit': FileClock, 'system-status': Network, settings: Settings, security: LockKeyhole,
  maintenance: Bot, 'discord-sync': GitBranch,
}

function App() {
  return <Routes><Route path="/*" element={<LabShell />} /></Routes>
}

function LabShell() {
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const [query, setQuery] = useState('')
  const [toast, setToast] = useState('')
  const location = useLocation()
  const visible = useMemo(() => query.trim() ? functionMap.filter((item) => `${item.title} ${item.description} ${item.area}`.toLowerCase().includes(query.toLowerCase())) : functionMap, [query])
  const notify = (message: string) => { setToast(message); window.setTimeout(() => setToast(''), 2200) }

  return <div className="lab-app">
    <aside className={`sidebar ${sidebarOpen ? '' : 'sidebar--collapsed'}`}>
      <div className="brand"><div className="crest">⚔</div>{sidebarOpen && <div><strong>CHOQUE</strong><small>UI LAB / MOCK CONSOLE</small></div>}</div>
      <div className="sidebar-scroll">
        <Link className={`nav-link ${location.pathname === '/' ? 'active' : ''}`} to="/"><Home size={16} />{sidebarOpen && 'Visão do laboratório'}</Link>
        {areas.map((area) => <div className="nav-group" key={area}>
          {sidebarOpen && <p className="nav-heading">{area}</p>}
          {visible.filter((item) => item.area === area).map((item) => {
            const Icon = iconBySlug[item.slug] ?? CircleDot
            return <Link key={item.slug} className={`nav-link ${location.pathname === `/lab/${item.slug}` ? 'active' : ''}`} to={`/lab/${item.slug}`} title={item.title}><Icon size={15} />{sidebarOpen && item.title}</Link>
          })}
        </div>)}
      </div>
      <button className="collapse-button" onClick={() => setSidebarOpen((value) => !value)} aria-label={sidebarOpen ? 'Recolher menu' : 'Expandir menu'}><PanelLeft size={16} />{sidebarOpen && 'Recolher menu'}</button>
    </aside>
    <main className="main-area">
      <header className="topbar">
        <button className="icon-button mobile-menu" onClick={() => setSidebarOpen((value) => !value)} aria-label="Abrir menu"><Menu size={18} /></button>
        <div><span className="eyebrow">AMBIENTE ISOLADO</span><strong className="topbar-title">Centro de teste frontend</strong></div>
        <div className="topbar-actions"><label className="search"><Search size={15} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Buscar função..." aria-label="Buscar função" />{query && <button onClick={() => setQuery('')} aria-label="Limpar busca"><X size={13} /></button>}</label><span className="mock-pill"><span className="status-dot" /> MOCKS LOCAIS</span><button className="icon-button" onClick={() => notify('Nenhuma notificação pendente')} aria-label="Notificações"><Bell size={17} /></button></div>
      </header>
      <div className="content"><RoutesOutlet notify={notify} /></div>
    </main>
    {toast && <div className="toast" role="status"><Check size={15} />{toast}</div>}
  </div>
}

function RoutesOutlet({ notify }: { notify: (message: string) => void }) {
  // Kept separate so the shell owns global controls while pages own their local state.
  return <Routes>
    <Route path="/" element={<LabHome />} />
    <Route path="/lab/:slug" element={<MappedModule notify={notify} />} />
    <Route path="/landing" element={<LandingReference notify={notify} />} />
    <Route path="/recrutamento" element={<RecruitmentReference notify={notify} />} />
    <Route path="/recrutamento/avaliacao" element={<EvaluationReference notify={notify} />} />
    <Route path="/recrutamento/enviado" element={<ApplicationReference notify={notify} />} />
    <Route path="*" element={<LabHome />} />
  </Routes>
}

function LabHome() {
  const [area, setArea] = useState<FunctionArea | 'Todas'>('Todas')
  const grouped = area === 'Todas' ? areas : [area]
  return <div className="page-stack">
    <section className="hero-panel">
      <div><span className="eyebrow">CHOQUE UI LAB · MAPA FUNCIONAL</span><h1>O sistema inteiro,<br /><em>simulado com intenção.</em></h1><p>Uma superfície de teste para explorar cada capacidade existente no bot CHOQUE — do recrutamento ao controle operacional, da disciplina à sincronização Discord.</p><div className="hero-actions"><Link className="button button--primary" to="/landing">Abrir referências <ArrowRight size={15} /></Link><span className="quiet-note"><span className="status-dot" /> Sem conexões externas</span></div></div>
      <div className="hero-scan"><span>CAPACIDADES MAPEADAS</span><strong>{functionMap.length.toString().padStart(2, '0')}</strong><small>superfícies de produto</small><div className="scan-lines" /></div>
    </section>
    <section className="toolbar"><div><span className="eyebrow">NAVEGAÇÃO POR DOMÍNIO</span><h2>Mapa do produto</h2></div><div className="segmented">{(['Todas', ...areas] as const).map((item) => <button key={item} className={area === item ? 'selected' : ''} onClick={() => setArea(item)}>{item}</button>)}</div></section>
    {grouped.map((group) => <section className="module-section" key={group}><div className="section-label"><span>{group}</span><i /></div><div className="module-grid">{functionMap.filter((item) => item.area === group).map((item) => <ModuleCard item={item} key={item.slug} />)}</div></section>)}
  </div>
}

function ModuleCard({ item }: { item: FunctionEntry }) {
  const Icon = iconBySlug[item.slug] ?? CircleDot
  const referenceRoute = item.slug === 'landing' ? '/landing' : item.slug === 'recruitment' ? '/recrutamento' : item.slug === 'evaluation' ? '/recrutamento/avaliacao' : item.slug === 'application' ? '/recrutamento/enviado' : `/lab/${item.slug}`
  return <Link to={referenceRoute} className="module-card"><div className="module-card-top"><span className="module-icon"><Icon size={17} /></span><span className="chip">{item.status === 'Somente sistema' ? 'INTERNO' : 'MOCK READY'}</span></div><h3>{item.title}</h3><p>{item.description}</p><div className="module-card-bottom"><span>{item.sourceModules.length} fontes mapeadas</span><ChevronRight size={15} /></div></Link>
}

function MappedModule({ notify }: { notify?: (message: string) => void }) {
  const { slug = '' } = useParams()
  const item = getFunction(slug)
  if (!item) return <Navigate to="/" replace />
  const Icon = iconBySlug[item.slug] ?? CircleDot
  const fire = (action: string) => notify?.(`${action}: simulação concluída`)
  return <div className="page-stack"><div className="breadcrumb"><Link to="/">UI LAB</Link><ChevronRight size={13} />{item.area}<ChevronRight size={13} />{item.title}</div><section className="module-header"><div className="module-title"><span className="module-icon module-icon--large"><Icon size={24} /></span><div><span className="eyebrow">{item.area.toUpperCase()} · CAPACIDADE MAPEADA</span><h1>{item.title}</h1><p>{item.description}</p></div></div><span className="mock-pill"><span className="status-dot" /> {item.status}</span></section><div className="workspace-grid"><section className="panel"><div className="panel-heading"><div><span className="eyebrow">SUPERFÍCIE DE TESTE</span><h2>Fluxo simulado</h2></div><span className="panel-code">MOCK/{item.slug.toUpperCase()}</span></div><div className="metric-row"><Metric label="Estado atual" value="ONLINE" tone="good" /><Metric label="Eventos" value="312" /><Metric label="Última ação" value="agora" /></div><div className="action-list">{item.actions.map((action, index) => <button className={`action-row ${index === 0 ? 'action-row--primary' : ''}`} key={action} onClick={() => fire(action)}><span className="action-index">0{index + 1}</span><span>{action}</span><ArrowRight size={15} /></button>)}</div><div className="simulation-note"><AlertTriangle size={15} /><div><strong>Modo demonstração</strong><p>{item.simulatedState}. As ações não escrevem no banco, não chamam Discord e não enviam dados para fora do navegador.</p></div></div></section><aside className="panel panel--dark"><div className="panel-heading"><div><span className="eyebrow">ORIGEM DA CAPACIDADE</span><h2>Fontes mapeadas</h2></div><Database size={16} /></div><div className="source-list">{item.sourceModules.map((source) => <div className="source-row" key={source}><FileText size={14} /><code>{source}</code></div>)}</div><div className="panel-divider" /><span className="eyebrow">ESTADOS VISUAIS</span><div className="state-tags"><span>loading</span><span>empty</span><span>error</span><span>success</span><span>permission</span></div></aside></div></div>
}

function Metric({ label, value, tone }: { label: string; value: string; tone?: 'good' }) { return <div className="metric"><span>{label}</span><strong className={tone === 'good' ? 'good' : ''}>{value}</strong></div> }

function ReferenceFrame({ children, title, note, notify }: { children: ReactNode; title: string; note: string; notify?: (message: string) => void }) {
  return <div className="reference-page"><div className="reference-toolbar"><div><span className="eyebrow">REFERÊNCIA VISUAL</span><strong>{title}</strong><small>{note}</small></div><div className="reference-actions"><button className="button button--ghost" onClick={() => notify?.('Reference Mode: 50% de opacidade')}><CircleDot size={14} /> Reference Mode</button><Link className="button button--ghost" to="/">Voltar ao mapa</Link></div></div>{children}</div>
}

function Brand() { return <div className="reference-brand"><div className="crest">⚔</div><strong>CHOQUE</strong></div> }

function LandingReference({ notify }: { notify?: (message: string) => void }) { return <ReferenceFrame title="Landing Page" note="Imagem 5 · composição pública" notify={notify}><div className="landing-reference"><img src="/references/hero-operators.png" alt="Operadores da CHOQUE em cenário tático" /><div className="landing-overlay" /><div className="landing-nav"><Brand /><nav><a href="#inicio">INÍCIO</a><a href="#sobre">SOBRE</a><a href="#requisitos">REQUISITOS</a><a href="#processo">PROCESSO</a><a href="#contato">CONTATO</a></nav><button className="outline-button" onClick={() => notify?.('Login simulado aberto')}>ENTRAR</button></div><div className="landing-copy"><span className="eyebrow green-text">DISCIPLINA · HONRA · LEALDADE</span><h1>CHOQUE</h1><p>Uma estrutura forte é construída<br />por pessoas determinadas.</p><button className="button button--primary" onClick={() => notify?.('Candidatura iniciada')}>INICIAR CANDIDATURA <ArrowRight size={16} /></button><span className="scroll-hint">Saiba mais sobre o processo ↓</span></div><div className="landing-stats">{[['12.482','HORAS TOTAIS'],['312','NOVOS MEMBROS'],['84','POR SIMULAÇÃO'],['1.284','CURSOS CONCLUÍDOS']].map(([value, label]) => <div key={label}><strong>{value}</strong><span>{label}</span></div>)}</div></div></ReferenceFrame> }

function RecruitmentReference({ notify }: { notify?: (message: string) => void }) { const [step, setStep] = useState(1); return <ReferenceFrame title="Processo de recrutamento" note="Imagem 2 · identificação" notify={notify}><div className="recruitment-reference"><aside className="recruitment-visual"><img src="/references/hero-operators.png" alt="Operador da CHOQUE" /><button className="button button--ghost" onClick={() => notify?.('Processo encerrado no mock')}>SAIR DO PROCESSO</button></aside><section className="recruitment-content"><Brand /><h1>PROCESSO DE RECRUTAMENTO</h1><div className="stepper">{['IDENTIFICAÇÃO','REQUISITOS','AVALIAÇÃO','REVISÃO','ENVIO'].map((label, index) => <button key={label} className={step === index + 1 ? 'current' : step > index + 1 ? 'done' : ''} onClick={() => setStep(index + 1)}><span>{index + 1}</span><small>{label}</small></button>)}</div><div className="form-panel"><span className="eyebrow">ETAPA {step}</span><h2>{['IDENTIFICAÇÃO','REQUISITOS','AVALIAÇÃO','REVISÃO','ENVIO'][step - 1]}</h2><p>Preencha seus dados corretamente.</p><div className="form-grid"><label>Nome Completo<input placeholder="Digite seu nome completo" /></label><label>Data de Nascimento<input placeholder="DD / MM / AAAA" /></label><label>Discord ID<input placeholder="Ex: usuario#1234" /></label><label>E-mail<input placeholder="Digite seu e-mail" type="email" /></label></div><button className="button button--primary form-next" onClick={() => { if (step < 5) setStep(step + 1); else notify?.('Candidatura enviada no mock') }}>{step < 5 ? 'PRÓXIMA ETAPA' : 'ENVIAR CANDIDATURA'} <ArrowRight size={15} /></button></div></section></div></ReferenceFrame> }

function EvaluationReference({ notify }: { notify?: (message: string) => void }) { const [selected, setSelected] = useState('D'); return <ReferenceFrame title="Avaliação" note="Imagem 1 · questão 12/30" notify={notify}><div className="evaluation-reference"><div className="evaluation-top"><Brand /><div className="evaluation-icons"><Bell size={18} /><Settings size={18} /><LockKeyhole size={18} /></div></div><div className="progress-line"><strong>12 <span>/ 30</span></strong><div><i style={{ width: '40%' }} /></div><span>40%</span></div><div className="evaluation-columns"><section className="question-panel"><h1><span>12.</span> Durante uma abordagem policial, o cidadão inicia uma discussão exaltada e desacata a equipe. Qual deve ser sua postura?</h1><div className="answers">{[['A','Manter a calma e tentar acalmar o cidadão.'],['B','Responder à altura para impor autoridade.'],['C','Detê-lo e abordá-lo imediatamente.'],['D','Manter postura firme e profissional, seguindo os protocolos da corporação.']].map(([letter, text]) => <button key={letter} className={selected === letter ? 'answer selected' : 'answer'} onClick={() => setSelected(letter)}><b>{letter}</b><span>{text}</span>{selected === letter && <Check size={18} />}</button>)}</div></section><aside className="info-panel"><h2>ⓘ &nbsp; INFORMAÇÃO</h2><p>Leia a situação com atenção e escolha a alternativa mais adequada de acordo com os princípios da CHOQUE.</p><div className="info-nav"><span>NAVEGAÇÃO</span><div><button className="button button--ghost" onClick={() => notify?.('Questão anterior carregada no mock')}>Anterior</button><button className="button button--primary" onClick={() => notify?.(`Resposta ${selected} confirmada no mock`)}>Próxima</button></div></div></aside></div><span className="exit-link">⇥ &nbsp; SAIR DA SIMULAÇÃO</span></div></ReferenceFrame> }

function ApplicationReference({ notify }: { notify?: (message: string) => void }) { return <ReferenceFrame title="Candidatura enviada" note="Imagem 3 · estado de sucesso" notify={notify}><div className="application-reference"><div className="application-top"><Brand /><h1>CANDIDATURA ENVIADA</h1></div><div className="application-grid"><section className="success-panel"><div className="success-shield">✓</div><h2>Sua candidatura foi enviada com sucesso!</h2><label>ID Candidato</label><strong className="candidate-id">CHQ-2026-00142</strong><span className="date-label">Data e hora</span><p>25/05/2026 <b>•</b> 21:47</p></section><aside className="timeline-panel"><h2>PRÓXIMAS ETAPAS</h2>{['Candidatura recebida','Em análise','Entrevista','Resultado final'].map((label, index) => <div className={`timeline-item ${index < 2 ? 'done' : ''}`} key={label}><span>{index === 0 ? '✓' : index === 1 ? '◉' : '○'}</span><div><strong>{label}</strong>{index === 1 && <small>Aguarde a análise da equipe responsável.</small>}</div></div>)}</aside></div><div className="application-actions"><button className="button button--ghost" onClick={() => notify?.('Candidaturas abertas no mock')}>IR PARA MINHAS CANDIDATURAS</button><Link className="button button--ghost" to="/">VOLTAR AO INÍCIO</Link></div></div></ReferenceFrame> }

export default App
