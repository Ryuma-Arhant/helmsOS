import React, { useEffect, useRef, useState } from 'react';
import {
  Activity,
  ArrowRight,
  ArrowUp,
  ArrowUpRight,
  Bot,
  Boxes,
  CheckCircle2,
  ChevronDown,
  Compass,
  Cpu,
  Database,
  Layers,
  Menu,
  ShieldCheck,
  Sparkles,
  Terminal,
  X,
} from 'lucide-react';
import type { Tab } from '../navigation';

interface LandingPageProps {
  onGetStarted: (tab: Tab) => void;
}

const PHRASES = ['Shaping Futures', 'Building Tomorrow', 'Commanding Autonomy'];

const NAV_LINKS = [
  { name: 'CAPABILITIES', href: '#architecture' },
  { name: 'AGENTS', href: '#roster' },
  { name: 'DOCTRINE', href: '#doctrine' },
  { name: 'SYSTEMS', href: '#cta' },
];

const AGENT_MARQUEE = [
  { name: 'CEO ORCHESTRATOR', icon: Compass, category: 'EXECUTIVE COMMAND' },
  { name: 'PRODUCT AGENT', icon: Layers, category: 'ROADMAP & SPECS' },
  { name: 'ENGINEERING AGENT', icon: Cpu, category: 'SYSTEM ARCHITECTURE' },
  { name: 'OPERATIONS AGENT', icon: Boxes, category: 'PROCESS & EXECUTION' },
  { name: 'FINANCE AGENT', icon: Activity, category: 'RUNWAY & TREASURY' },
  { name: 'GROWTH AGENT', icon: Activity, category: 'DEMAND & GTM' },
  { name: 'POLICY ENGINE', icon: ShieldCheck, category: 'APPROVAL GATES' },
  { name: 'COMPANY VAULT', icon: Database, category: 'PERSISTENT MEMORY' },
];

interface Pillar {
  id: string;
  number: string;
  title: string;
  subtitle: string;
  description: string;
  capabilities: string[];
  tab: Tab;
}

const ARCHITECTURE_PILLARS: Pillar[] = [
  {
    id: 'ceo-workspace',
    number: '01',
    title: 'CEO Orchestration Engine',
    subtitle: 'Live SSE pipeline & multi-agent delegation',
    description:
      'Direct a central CEO Agent from a single strategic objective. Execution plans are synthesized from live company memory, streamed over Server-Sent Events, and verified step-by-step.',
    capabilities: [
      'Real-Time SSE Execution Console',
      'Hierarchical Specialist Delegation',
      'Assumption Stress-Testing',
      'Explicit Error & Fallback Control',
    ],
    tab: 'ceo-workspace',
  },
  {
    id: 'agents',
    number: '02',
    title: 'Six Specialist Departments',
    subtitle: 'CEO, Product, Engineering, Ops, Growth & Finance',
    description:
      'Inspect and configure each department agent’s role, provider override, model selection, policy permissions, and verified execution history inside a unified command surface.',
    capabilities: [
      'Per-Agent Provider & Model Overrides',
      'Active / Dormant Lifecycle States',
      'Scoped Policy Permissions',
      'Verified Tool Execution Trails',
    ],
    tab: 'agents',
  },
  {
    id: 'approvals',
    number: '03',
    title: 'PolicyEngine Approval Gates',
    subtitle: 'Human-in-the-loop founder governance',
    description:
      'Sensitive operations—expenses over threshold, payroll updates, public releases, OKR shifts, and external API mutations—automatically pause for payload inspection and founder sign-off.',
    capabilities: [
      'Live JSON Payload Inspection & Editing',
      'Approve, Reject, or Request Changes',
      'Immutable Decision & Audit History',
      'Zero Unverified State Mutations',
    ],
    tab: 'approvals',
  },
  {
    id: 'memory',
    number: '04',
    title: 'Persistent Company Memory',
    subtitle: 'SQLite state synced to Markdown Vault',
    description:
      'Maintain canonical startup context—mission, 12-month vision, OKRs, cash runway, burn rate, team directory, and constraints—synchronized continuously to inspectable Markdown artifacts.',
    capabilities: [
      'Live Runway & Burn Calculations',
      'Quarterly OKRs & Strategic Priorities',
      'Synchronized vault/COMPANY_STATE.md',
      'Repository & Operator Context',
    ],
    tab: 'memory',
  },
  {
    id: 'settings',
    number: '05',
    title: 'Multi-Provider AI Runtime',
    subtitle: 'Gemini, OpenAI, Anthropic & Local Rule Engine',
    description:
      'Switch seamlessly between frontier cloud providers or deterministic offline execution. API credentials are encrypted at rest with Fernet and never exposed to browser JavaScript.',
    capabilities: [
      'Encrypted At-Rest Credential Vault',
      'Live Handshake Connectivity Tests',
      'Configurable Execution Guardrails',
      'Deterministic Local Fallback Mode',
    ],
    tab: 'settings',
  },
];

const BRAND_VALUES = [
  'AUTONOMOUS OPERATIONS',
  'POLICY-GATED CONTROL',
  'COMPANY MEMORY',
  'CEO ORCHESTRATION',
  'VERIFIED EXECUTION',
  'RUNWAY INTELLIGENCE',
  'SPECIALIST SWARMS',
  'SOVEREIGN VAULT',
];

export const LandingPage: React.FC<LandingPageProps> = ({ onGetStarted }) => {
  const [scrolled, setScrolled] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [currentPhraseIndex, setCurrentPhraseIndex] = useState(0);
  const [displayedText, setDisplayedText] = useState('');
  const [isDeleting, setIsDeleting] = useState(false);
  const [activePillarIndex, setActivePillarIndex] = useState(0);

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const magneticAreaRef = useRef<HTMLDivElement | null>(null);
  const magneticBtnRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 40);
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  // Typewriter effect matching Experiment 3 Hero
  useEffect(() => {
    const currentPhrase = PHRASES[currentPhraseIndex];
    let timer: ReturnType<typeof setTimeout>;

    if (!isDeleting) {
      if (displayedText.length < currentPhrase.length) {
        timer = setTimeout(() => {
          setDisplayedText(currentPhrase.slice(0, displayedText.length + 1));
        }, 95);
      } else {
        timer = setTimeout(() => setIsDeleting(true), 2100);
      }
    } else if (displayedText.length > 0) {
      timer = setTimeout(() => {
        setDisplayedText(currentPhrase.slice(0, displayedText.length - 1));
      }, 55);
    } else {
      setIsDeleting(false);
      setCurrentPhraseIndex((prev) => (prev + 1) % PHRASES.length);
    }

    return () => clearTimeout(timer);
  }, [displayedText, isDeleting, currentPhraseIndex]);

  // Generative neural constellation & editorial grid canvas matching Experiment 3 Hero
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    let animationId: number;
    let width = (canvas.width = canvas.parentElement?.clientWidth || window.innerWidth);
    let height = (canvas.height = canvas.parentElement?.clientHeight || window.innerHeight);

    const handleResize = () => {
      if (!canvas.parentElement) return;
      width = canvas.width = canvas.parentElement.clientWidth;
      height = canvas.height = canvas.parentElement.clientHeight;
    };

    window.addEventListener('resize', handleResize);

    const nodes = Array.from({ length: 42 }, () => ({
      x: Math.random() * width,
      y: Math.random() * height,
      vx: (Math.random() - 0.5) * 0.45,
      vy: (Math.random() - 0.5) * 0.45,
      radius: Math.random() * 2 + 1,
    }));

    let time = 0;

    const render = () => {
      time += 0.01;
      ctx.clearRect(0, 0, width, height);

      // Subtle editorial grid lines
      ctx.strokeStyle = 'rgba(10, 10, 10, 0.035)';
      ctx.lineWidth = 1;
      const step = 60;
      for (let x = 0; x < width; x += step) {
        ctx.beginPath();
        ctx.moveTo(x, 0);
        ctx.lineTo(x, height);
        ctx.stroke();
      }
      for (let y = 0; y < height; y += step) {
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(width, y);
        ctx.stroke();
      }

      // Neural constellation nodes and edges
      for (let i = 0; i < nodes.length; i++) {
        const n = nodes[i];
        n.x += n.vx;
        n.y += n.vy;

        if (n.x < 0 || n.x > width) n.vx *= -1;
        if (n.y < 0 || n.y > height) n.vy *= -1;

        ctx.fillStyle = 'rgba(10, 10, 10, 0.45)';
        ctx.beginPath();
        ctx.arc(n.x, n.y, n.radius, 0, Math.PI * 2);
        ctx.fill();

        for (let j = i + 1; j < nodes.length; j++) {
          const m = nodes[j];
          const dist = Math.hypot(n.x - m.x, n.y - m.y);
          if (dist < 140) {
            ctx.strokeStyle = `rgba(10, 10, 10, ${0.14 * (1 - dist / 140)})`;
            ctx.beginPath();
            ctx.moveTo(n.x, n.y);
            ctx.lineTo(m.x, m.y);
            ctx.stroke();
          }
        }
      }

      // Abstract cybernetic curvature
      const centerX = width / 2;
      const centerY = height / 2;
      ctx.strokeStyle = 'rgba(10, 10, 10, 0.1)';
      ctx.lineWidth = 1.5;

      for (let f = 0; f < 5; f++) {
        ctx.beginPath();
        const offsetX = (f - 2) * 50;
        ctx.moveTo(centerX + offsetX, centerY + 180);
        ctx.bezierCurveTo(
          centerX + offsetX + Math.sin(time + f) * 25,
          centerY + 30,
          centerX + offsetX * 1.5 + Math.cos(time + f * 0.8) * 35,
          centerY - 80,
          centerX + offsetX * 1.8,
          centerY - 160 + Math.sin(time + f * 1.2) * 20,
        );
        ctx.stroke();
      }

      animationId = requestAnimationFrame(render);
    };

    render();

    return () => {
      cancelAnimationFrame(animationId);
      window.removeEventListener('resize', handleResize);
    };
  }, []);

  const scrollToSection = (href: string) => {
    setMobileMenuOpen(false);
    const el = document.querySelector(href);
    if (el) el.scrollIntoView({ behavior: 'smooth' });
  };

  const handleMagneticMove = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!magneticBtnRef.current || !magneticAreaRef.current) return;
    const rect = magneticAreaRef.current.getBoundingClientRect();
    const dx = e.clientX - (rect.left + rect.width / 2);
    const dy = e.clientY - (rect.top + rect.height / 2);
    magneticBtnRef.current.style.transform = `translate(${dx * 0.25}px, ${dy * 0.25}px)`;
  };

  const handleMagneticLeave = () => {
    if (!magneticBtnRef.current) return;
    magneticBtnRef.current.style.transform = 'translate(0px, 0px)';
  };

  const currentPillar = ARCHITECTURE_PILLARS[activePillarIndex];

  return (
    <div className="relative min-h-screen w-full bg-[#F5F3EF] text-[#0A0A0A] flex flex-col">
      {/* Persistent SVG Grain Overlay */}
      <div className="grain-overlay" aria-hidden="true" />

      {/* Floating Navigation */}
      <header
        className={`fixed top-0 left-0 right-0 z-50 transition-all duration-500 ${
          scrolled
            ? 'bg-[#F5F3EF]/85 backdrop-blur-md border-b border-[rgba(10,10,10,0.12)] py-4 shadow-sm'
            : 'bg-transparent py-7'
        }`}
      >
        <div className="max-w-7xl mx-auto px-6 sm:px-8 lg:px-12 flex items-center justify-between">
          <button
            type="button"
            onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })}
            className="text-xl sm:text-2xl font-black uppercase tracking-[0.2em] text-[#0A0A0A] transition-opacity hover:opacity-75"
          >
            HELMOS
          </button>

          <nav className="hidden md:flex items-center space-x-10" aria-label="Primary Navigation">
            {NAV_LINKS.map((link) => (
              <a
                key={link.name}
                href={link.href}
                onClick={(e) => {
                  e.preventDefault();
                  scrollToSection(link.href);
                }}
                className="relative text-[11px] font-bold uppercase tracking-[0.25em] text-[#0A0A0A]/80 hover:text-[#0A0A0A] transition-colors py-1 group"
              >
                {link.name}
                <span className="absolute bottom-0 left-0 w-full h-[1.5px] bg-[#0A0A0A] origin-bottom-right scale-x-0 group-hover:scale-x-100 group-hover:origin-bottom-left transition-transform duration-300 ease-out" />
              </a>
            ))}
          </nav>

          <div className="flex items-center space-x-4">
            <button
              type="button"
              onClick={() => onGetStarted('overview')}
              className="group relative inline-flex items-center gap-2 px-5 sm:px-6 py-2.5 rounded-full border border-[#0A0A0A]/90 bg-[#0A0A0A] text-[#F5F3EF] text-[11px] font-bold uppercase tracking-[0.2em] transition-all duration-300 hover:bg-transparent hover:text-[#0A0A0A] cursor-pointer"
            >
              <span>GET STARTED</span>
              <ArrowUpRight className="w-3.5 h-3.5 transition-transform duration-300 group-hover:translate-x-0.5 group-hover:-translate-y-0.5" />
            </button>

            <button
              type="button"
              onClick={() => setMobileMenuOpen(!mobileMenuOpen)}
              className="md:hidden p-2 text-[#0A0A0A] cursor-pointer"
              aria-label={mobileMenuOpen ? 'Close menu' : 'Open menu'}
            >
              {mobileMenuOpen ? <X className="w-6 h-6" /> : <Menu className="w-6 h-6" />}
            </button>
          </div>
        </div>
      </header>

      {/* Mobile Fullscreen Menu */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-40 bg-[#F5F3EF] flex flex-col justify-between px-8 py-24 md:hidden">
          <div className="flex flex-col space-y-8 mt-12">
            <span className="text-[10px] uppercase font-bold tracking-[0.3em] text-[#6F6F6B]">// NAVIGATION</span>
            {NAV_LINKS.map((link) => (
              <a
                key={link.name}
                href={link.href}
                onClick={(e) => {
                  e.preventDefault();
                  scrollToSection(link.href);
                }}
                className="text-4xl font-black uppercase tracking-tight text-[#0A0A0A] hover:opacity-60 transition-opacity"
              >
                {link.name}
              </a>
            ))}
          </div>

          <div className="border-t border-[rgba(10,10,10,0.14)] pt-8 flex flex-col gap-4">
            <span className="text-[10px] uppercase font-bold tracking-[0.3em] text-[#6F6F6B]">// COMMAND RUNTIME</span>
            <button
              type="button"
              onClick={() => {
                setMobileMenuOpen(false);
                onGetStarted('overview');
              }}
              className="w-full py-4 text-center rounded-full bg-[#0A0A0A] text-[#F5F3EF] font-bold text-xs uppercase tracking-[0.25em]"
            >
              GET STARTED
            </button>
          </div>
        </div>
      )}

      {/* Hero Section */}
      <section
        id="hero"
        className="relative min-h-screen w-full flex flex-col justify-between items-center text-center overflow-hidden pt-28 pb-12 px-6 sm:px-8 select-none"
      >
        {/* Background Layers: Canvas + Halftone Dot Matrix + Soft Vignette */}
        <div className="absolute inset-0 pointer-events-none z-0 overflow-hidden bg-[#F5F3EF]">
          <canvas ref={canvasRef} className="absolute inset-0 w-full h-full opacity-65 mix-blend-multiply" />
          <div className="absolute inset-0 halftone-overlay pointer-events-none" />
          <div className="absolute inset-0 bg-gradient-to-b from-[#F5F3EF]/70 via-transparent to-[#F5F3EF]" />
        </div>

        {/* Top Header Tag */}
        <div className="relative z-10 inline-flex items-center gap-2.5 px-4 py-1.5 rounded-full border border-[rgba(10,10,10,0.14)] bg-[#F5F3EF]/70 backdrop-blur-sm text-[11px] font-bold uppercase tracking-[0.3em] text-[#0A0A0A]/80 mt-4">
          <Sparkles className="w-3 h-3 text-[#0A0A0A]" />
          <span>NEXT-GEN AUTONOMOUS STARTUP OPERATING SYSTEM</span>
        </div>

        {/* Center Typography Block */}
        <div className="relative z-10 w-full max-w-7xl mx-auto flex flex-col items-center justify-center my-auto py-8">
          <h1 className="w-full max-w-6xl text-center text-[38px] sm:text-[64px] md:text-[82px] lg:text-[98px] xl:text-[114px] font-black uppercase tracking-tighter leading-[0.95] text-[#0A0A0A]">
            YOUR STARTUP, ORCHESTRATED
          </h1>

          {/* Dynamic Typewriter Interaction */}
          <div className="mt-6 sm:mt-8 flex items-center justify-center min-h-[52px]">
            <div className="text-xl sm:text-3xl md:text-5xl font-extrabold tracking-tight uppercase text-[#0A0A0A]/90 flex items-center">
              <span>{displayedText}</span>
              <span className="inline-block w-[3px] sm:w-[4px] h-[1.1em] bg-[#0A0A0A] ml-1 animate-pulse" />
            </div>
          </div>

          {/* Editorial Sub-text */}
          <p className="mt-6 max-w-xl text-xs sm:text-sm md:text-base font-normal text-[#6F6F6B] uppercase tracking-[0.2em] leading-relaxed">
            Directing autonomous CEO orchestration, six specialist department agents, persistent company memory, and policy-gated execution.
          </p>

          {/* Primary Get Started CTA */}
          <div className="mt-10 flex flex-wrap items-center justify-center gap-4">
            <button
              type="button"
              onClick={() => onGetStarted('overview')}
              className="group inline-flex items-center gap-4 px-9 sm:px-11 py-4 sm:py-5 rounded-full bg-[#0A0A0A] text-[#F5F3EF] text-xs sm:text-sm font-black uppercase tracking-[0.25em] transition-all duration-300 hover:bg-[#1E1E1E] hover:scale-[1.02] shadow-xl cursor-pointer"
            >
              <span>GET STARTED</span>
              <span className="w-7 h-7 rounded-full bg-[#F5F3EF] text-[#0A0A0A] flex items-center justify-center transition-transform duration-300 group-hover:translate-x-0.5 group-hover:-translate-y-0.5">
                <ArrowUpRight className="w-4 h-4" />
              </span>
            </button>
          </div>
        </div>

        {/* Bottom Floating Bar */}
        <div className="relative z-10 w-full max-w-7xl mx-auto flex items-center justify-between border-t border-[rgba(10,10,10,0.14)] pt-6">
          <div className="hidden sm:flex flex-col text-left">
            <span className="text-[10px] font-bold uppercase tracking-[0.25em] text-[#6F6F6B]">DEPARTMENTS</span>
            <span className="text-xs font-bold uppercase tracking-[0.15em] text-[#0A0A0A]">
              CEO // PRODUCT // ENG // OPS // GROWTH // FIN
            </span>
          </div>

          <button
            type="button"
            onClick={() => scrollToSection('#roster')}
            className="mx-auto sm:mx-0 flex flex-col items-center gap-2 group cursor-pointer"
            aria-label="Scroll to content"
          >
            <span className="text-[10px] font-bold uppercase tracking-[0.3em] text-[#0A0A0A]/70 group-hover:text-[#0A0A0A] transition-colors">
              SCROLL DOWN
            </span>
            <div className="w-8 h-8 rounded-full border border-[rgba(10,10,10,0.16)] flex items-center justify-center transition-transform group-hover:scale-110">
              <ChevronDown className="w-4 h-4 text-[#0A0A0A] animate-bounce" />
            </div>
          </button>

          <div className="hidden sm:flex flex-col text-right">
            <span className="text-[10px] font-bold uppercase tracking-[0.25em] text-[#6F6F6B]">GOVERNANCE</span>
            <span className="text-xs font-bold uppercase tracking-[0.15em] text-[#0A0A0A]">
              POLICYENGINE & VERIFIED VAULT
            </span>
          </div>
        </div>
      </section>

      {/* Infinite Scrolling Agent & Subsystem Marquee */}
      <section
        id="roster"
        className="relative w-full border-t border-[rgba(10,10,10,0.14)] bg-[#F5F3EF] py-16 overflow-hidden select-none"
      >
        <div className="max-w-7xl mx-auto px-6 sm:px-8 mb-8 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <span className="inline-block w-2 h-2 rounded-full bg-[#0A0A0A]" />
            <span className="text-[11px] font-bold uppercase tracking-[0.25em] text-[#6F6F6B]">
              AUTONOMOUS ROSTER & SUBSYSTEMS
            </span>
          </div>
          <p className="text-[11px] font-bold uppercase tracking-[0.2em] text-[#0A0A0A]/80">
            SIX SPECIALIST AGENTS COORDINATED BY PERSISTENT COMPANY MEMORY
          </p>
        </div>

        <div className="relative w-full overflow-hidden">
          <div className="absolute top-0 left-0 bottom-0 w-24 sm:w-44 z-10 pointer-events-none bg-gradient-to-r from-[#F5F3EF] via-[#F5F3EF]/80 to-transparent" />
          <div className="absolute top-0 right-0 bottom-0 w-24 sm:w-44 z-10 pointer-events-none bg-gradient-to-l from-[#F5F3EF] via-[#F5F3EF]/80 to-transparent" />

          <div className="flex w-max animate-marquee-left">
            {[...AGENT_MARQUEE, ...AGENT_MARQUEE].map((item, idx) => {
              const Icon = item.icon;
              return (
                <div
                  key={`${item.name}-${idx}`}
                  className="flex items-center gap-3 px-8 sm:px-12 py-3 grayscale opacity-55 hover:grayscale-0 hover:opacity-100 transition-all duration-300"
                >
                  <div className="p-2 rounded-lg border border-[#0A0A0A]/15 bg-[#EAE7E1]/60">
                    <Icon className="w-5 h-5 sm:w-6 sm:h-6 text-[#0A0A0A]" />
                  </div>
                  <div className="flex flex-col">
                    <span className="text-sm sm:text-base font-black tracking-[0.15em] text-[#0A0A0A] whitespace-nowrap">
                      {item.name}
                    </span>
                    <span className="text-[9px] font-bold tracking-[0.2em] text-[#6F6F6B] whitespace-nowrap">
                      {item.category}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* Core Architecture Interactive List & Sticky Media Reveal */}
      <section
        id="architecture"
        className="relative w-full border-t border-[rgba(10,10,10,0.14)] bg-[#F5F3EF] py-24 sm:py-32 overflow-hidden select-none"
      >
        <div className="max-w-7xl mx-auto px-6 sm:px-8 lg:px-12">
          <div className="flex flex-col md:flex-row md:items-end justify-between mb-16 sm:mb-20 gap-6 border-b border-[rgba(10,10,10,0.14)] pb-8">
            <div>
              <span className="text-[11px] font-bold uppercase tracking-[0.3em] text-[#6F6F6B] flex items-center gap-2 mb-3">
                <Sparkles className="w-3.5 h-3.5 text-[#0A0A0A]" />
                // 02 — CORE ARCHITECTURE
              </span>
              <h2 className="text-3xl sm:text-5xl lg:text-6xl font-black uppercase tracking-tight text-[#0A0A0A] max-w-2xl leading-none">
                ENGINEERED FOR FOUNDERS.
              </h2>
            </div>
            <p className="text-xs sm:text-sm font-medium uppercase tracking-[0.2em] text-[#6F6F6B] max-w-md">
              Hover each domain to inspect HelmOS operational capabilities, then jump directly into the dashboard module.
            </p>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-12 gap-12 lg:gap-16 items-start">
            {/* Left Column: Interactive Module List */}
            <div className="lg:col-span-5 flex flex-col divide-y divide-[rgba(10,10,10,0.12)]">
              {ARCHITECTURE_PILLARS.map((pillar, index) => {
                const isActive = activePillarIndex === index;
                return (
                  <div
                    key={pillar.id}
                    onMouseEnter={() => setActivePillarIndex(index)}
                    onClick={() => setActivePillarIndex(index)}
                    className={`py-7 sm:py-8 transition-all duration-300 cursor-pointer group flex flex-col justify-between ${
                      isActive ? 'opacity-100 pl-4 bg-[#EAE7E1]/50 rounded-lg pr-3' : 'opacity-55 hover:opacity-85 pl-0'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex items-baseline gap-4">
                        <span className="text-xs font-mono font-bold tracking-widest text-[#6F6F6B]">
                          {pillar.number}
                        </span>
                        <div>
                          <h3 className="text-xl sm:text-2xl font-black uppercase tracking-tight text-[#0A0A0A] transition-transform duration-300 group-hover:translate-x-1">
                            {pillar.title}
                          </h3>
                          <p className="text-xs font-medium tracking-wider text-[#6F6F6B] mt-1 uppercase">
                            {pillar.subtitle}
                          </p>
                        </div>
                      </div>
                      <div
                        className={`w-8 h-8 rounded-full border border-[rgba(10,10,10,0.16)] flex items-center justify-center shrink-0 transition-all duration-300 ${
                          isActive
                            ? 'bg-[#0A0A0A] text-[#F5F3EF] scale-110'
                            : 'text-[#0A0A0A] group-hover:border-[#0A0A0A]'
                        }`}
                      >
                        <ArrowRight className="w-3.5 h-3.5" />
                      </div>
                    </div>

                    {isActive && (
                      <div className="mt-4 lg:hidden flex flex-col gap-3">
                        <p className="text-xs text-[#0A0A0A]/80 leading-relaxed">{pillar.description}</p>
                        <button
                          type="button"
                          onClick={() => onGetStarted(pillar.tab)}
                          className="self-start inline-flex items-center gap-2 px-4 py-2 rounded-full bg-[#0A0A0A] text-[#F5F3EF] text-[10px] font-bold uppercase tracking-[0.2em]"
                        >
                          OPEN MODULE <ArrowUpRight className="w-3 h-3" />
                        </button>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>

            {/* Right Column: Sticky Editorial Preview Card */}
            <div className="hidden lg:block lg:col-span-7 sticky top-28 h-[560px] rounded-2xl overflow-hidden border border-[rgba(10,10,10,0.16)] bg-[#0A0A0A] text-[#F5F3EF] shadow-lg">
              <div className="relative w-full h-full flex flex-col justify-between p-10">
                {/* Halftone & radial editorial texture inside dark showcase */}
                <div
                  className="absolute inset-0 opacity-25 pointer-events-none"
                  style={{
                    backgroundImage: 'radial-gradient(circle at center, rgba(245, 243, 239, 0.35) 1px, transparent 1px)',
                    backgroundSize: '9px 9px',
                  }}
                />
                <div className="absolute -right-24 -top-24 w-80 h-80 rounded-full bg-[#F5F3EF]/10 blur-3xl pointer-events-none" />

                <div className="relative z-10 flex items-center justify-between">
                  <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-[#F5F3EF] text-[10px] font-bold uppercase tracking-[0.25em] text-[#0A0A0A]">
                    <Bot className="w-3.5 h-3.5" />
                    <span>SYSTEM MODULE: {currentPillar.number}</span>
                  </div>
                  <span className="text-[10px] font-mono font-bold uppercase tracking-widest text-[#F5F3EF]/75">
                    STATUS: ACTIVE_NODE
                  </span>
                </div>

                <div className="relative z-10 flex flex-col gap-6">
                  <div>
                    <h4 className="text-3xl font-black uppercase tracking-tight text-[#F5F3EF] mb-3">
                      {currentPillar.title}
                    </h4>
                    <p className="text-sm sm:text-base text-[#F5F3EF]/80 leading-relaxed max-w-xl">
                      {currentPillar.description}
                    </p>
                  </div>

                  <div className="grid grid-cols-2 gap-3 pt-5 border-t border-[#F5F3EF]/20">
                    {currentPillar.capabilities.map((cap) => (
                      <div key={cap} className="flex items-center gap-2 text-xs font-medium text-[#F5F3EF]/90">
                        <CheckCircle2 className="w-3.5 h-3.5 text-[#F5F3EF] shrink-0" />
                        <span className="truncate">{cap}</span>
                      </div>
                    ))}
                  </div>

                  <div className="pt-2">
                    <button
                      type="button"
                      onClick={() => onGetStarted(currentPillar.tab)}
                      className="inline-flex items-center gap-2.5 px-6 py-3 rounded-full bg-[#F5F3EF] text-[#0A0A0A] text-[11px] font-black uppercase tracking-[0.22em] hover:bg-[#EAE7E1] transition-colors cursor-pointer"
                    >
                      <span>OPEN IN DASHBOARD</span>
                      <ArrowUpRight className="w-3.5 h-3.5" />
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Doctrine & Marquee Band */}
      <section
        id="doctrine"
        className="relative w-full border-t border-[rgba(10,10,10,0.14)] bg-[#F5F3EF] pt-24 sm:pt-32 pb-20 sm:pb-24 overflow-hidden select-none"
      >
        <div className="max-w-7xl mx-auto px-6 sm:px-8 lg:px-12">
          <div className="flex items-center gap-3 mb-8 sm:mb-12">
            <Terminal className="w-4 h-4 text-[#0A0A0A]" />
            <span className="text-[11px] font-bold uppercase tracking-[0.3em] text-[#6F6F6B]">
              // 03 — MANIFESTO & THE HELMOS DOCTRINE
            </span>
          </div>

          <div className="max-w-5xl">
            <p className="text-2xl sm:text-4xl md:text-5xl lg:text-[52px] font-black uppercase tracking-tight leading-[1.12] text-[#0A0A0A]">
              Founders should command strategy, not babysit disconnected tools. HelmOS unifies your CEO Agent, six specialist departments, persistent company memory, and deterministic approval gates into one verifiable startup operating system.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-8 sm:gap-12 mt-16 sm:mt-24 pt-12 border-t border-[rgba(10,10,10,0.14)]">
            <div>
              <div className="flex items-center gap-2 mb-3">
                <span className="w-2 h-2 rounded-full bg-[#0A0A0A]" />
                <span className="text-xs font-mono font-bold tracking-widest text-[#6F6F6B]">PRINCIPLE // 01</span>
              </div>
              <h3 className="text-xl sm:text-2xl font-black uppercase tracking-tight text-[#0A0A0A] mb-2">
                RADICAL AUTONOMY
              </h3>
              <p className="text-xs sm:text-sm text-[#6F6F6B] uppercase tracking-wider leading-relaxed">
                Delegate multi-step objectives across Product, Engineering, Ops, Growth, and Finance with live SSE visibility.
              </p>
            </div>

            <div>
              <div className="flex items-center gap-2 mb-3">
                <span className="w-2 h-2 rounded-full bg-[#0A0A0A]" />
                <span className="text-xs font-mono font-bold tracking-widest text-[#6F6F6B]">PRINCIPLE // 02</span>
              </div>
              <h3 className="text-xl sm:text-2xl font-black uppercase tracking-tight text-[#0A0A0A] mb-2">
                GOVERNED EXECUTION
              </h3>
              <p className="text-xs sm:text-sm text-[#6F6F6B] uppercase tracking-wider leading-relaxed">
                Every high-impact action pauses at PolicyEngine for payload review, modification, and explicit founder sign-off.
              </p>
            </div>

            <div>
              <div className="flex items-center gap-2 mb-3">
                <span className="w-2 h-2 rounded-full bg-[#0A0A0A]" />
                <span className="text-xs font-mono font-bold tracking-widest text-[#6F6F6B]">PRINCIPLE // 03</span>
              </div>
              <h3 className="text-xl sm:text-2xl font-black uppercase tracking-tight text-[#0A0A0A] mb-2">
                SOVEREIGN MEMORY
              </h3>
              <p className="text-xs sm:text-sm text-[#6F6F6B] uppercase tracking-wider leading-relaxed">
                Structured SQLite records synced continuously with inspectable Markdown Vault artifacts and encrypted keys.
              </p>
            </div>
          </div>
        </div>

        <div className="relative w-full mt-20 sm:mt-28 pt-8 pb-4 overflow-hidden border-y border-[rgba(10,10,10,0.14)] bg-[#EAE7E1]">
          <div className="absolute top-0 left-0 bottom-0 w-24 sm:w-48 z-10 pointer-events-none bg-gradient-to-r from-[#EAE7E1] via-[#EAE7E1]/80 to-transparent" />
          <div className="absolute top-0 right-0 bottom-0 w-24 sm:w-48 z-10 pointer-events-none bg-gradient-to-l from-[#EAE7E1] via-[#EAE7E1]/80 to-transparent" />

          <div className="flex w-max animate-marquee-fast">
            {[...BRAND_VALUES, ...BRAND_VALUES].map((val, idx) => (
              <div
                key={`${val}-${idx}`}
                className="flex items-center gap-6 sm:gap-10 px-6 sm:px-10 text-3xl sm:text-6xl md:text-7xl lg:text-8xl font-black uppercase tracking-tighter text-[#0A0A0A]"
              >
                <span>{val}</span>
                <span className="text-[#0A0A0A]/30 font-light">—</span>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Bottom Magnetic Get Started CTA */}
      <section
        id="cta"
        className="relative w-full border-t border-[rgba(10,10,10,0.14)] bg-[#F5F3EF] py-28 sm:py-40 overflow-hidden select-none"
      >
        <div className="absolute inset-0 pointer-events-none overflow-hidden">
          <div className="absolute -top-32 left-1/4 w-96 h-96 bg-[#EAE7E1] rounded-full blur-3xl opacity-70 animate-pulse" />
          <div
            className="absolute -bottom-32 right-1/4 w-[500px] h-[500px] bg-neutral-300 rounded-full blur-3xl opacity-40 animate-pulse"
            style={{ animationDuration: '6s' }}
          />
          <div className="absolute inset-0 halftone-overlay opacity-25" />
        </div>

        <div className="relative z-10 max-w-7xl mx-auto px-6 sm:px-8 lg:px-12 flex flex-col items-center text-center">
          <div className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full border border-[rgba(10,10,10,0.14)] bg-[#F5F3EF]/80 backdrop-blur-sm text-[11px] font-bold uppercase tracking-[0.3em] text-[#6F6F6B] mb-8">
            <Sparkles className="w-3.5 h-3.5 text-[#0A0A0A]" />
            <span>RUNTIME READY // COMMAND CENTER</span>
          </div>

          <div className="max-w-5xl">
            <h2 className="text-4xl sm:text-7xl md:text-8xl lg:text-[104px] font-black uppercase tracking-tighter leading-[0.95] text-[#0A0A0A]">
              Enter The Operating System.
            </h2>
          </div>

          <p className="mt-8 max-w-xl text-xs sm:text-sm md:text-base font-normal uppercase tracking-[0.25em] text-[#6F6F6B] leading-relaxed">
            Launch your Command Center to orchestrate CEO workflows, inspect specialist outputs, and approve governed actions.
          </p>

          <div
            ref={magneticAreaRef}
            onMouseMove={handleMagneticMove}
            onMouseLeave={handleMagneticLeave}
            className="mt-12 p-10 flex items-center justify-center"
          >
            <button
              ref={magneticBtnRef}
              type="button"
              onClick={() => onGetStarted('overview')}
              className="group relative inline-flex items-center gap-4 px-10 sm:px-14 py-5 sm:py-6 rounded-full bg-[#0A0A0A] text-[#F5F3EF] text-sm sm:text-base font-black uppercase tracking-[0.25em] transition-all duration-300 hover:bg-neutral-800 shadow-2xl cursor-pointer"
            >
              <span>GET STARTED</span>
              <div className="w-8 h-8 rounded-full bg-[#F5F3EF] text-[#0A0A0A] flex items-center justify-center transition-transform group-hover:translate-x-1 group-hover:-translate-y-1">
                <ArrowUpRight className="w-4 h-4" />
              </div>
            </button>
          </div>
        </div>
      </section>

      {/* Editorial Footer */}
      <footer className="relative w-full border-t border-[rgba(10,10,10,0.14)] bg-[#EAE7E1] text-[#0A0A0A] select-none">
        <div className="max-w-7xl mx-auto px-6 sm:px-8 lg:px-12 py-16 sm:py-20">
          <div className="border-b border-[rgba(10,10,10,0.14)] pb-10 mb-10 flex flex-col md:flex-row md:items-end justify-between gap-6">
            <div>
              <span className="text-[10px] font-bold uppercase tracking-[0.3em] text-[#6F6F6B] block mb-2">
                AUTONOMOUS STARTUP OPERATING SYSTEM
              </span>
              <span className="text-4xl sm:text-6xl font-black uppercase tracking-[0.2em] text-[#0A0A0A]">
                HELMOS
              </span>
            </div>

            <button
              type="button"
              onClick={() => onGetStarted('overview')}
              className="inline-flex items-center gap-2 px-6 py-3 rounded-full border border-[rgba(10,10,10,0.18)] bg-[#F5F3EF] text-xs font-mono font-bold uppercase tracking-wider hover:bg-[#0A0A0A] hover:text-[#F5F3EF] transition-colors cursor-pointer"
            >
              <span>OPEN COMMAND CENTER</span>
              <ArrowUpRight className="w-3.5 h-3.5" />
            </button>
          </div>

          <div className="flex flex-col sm:flex-row items-center justify-between gap-4 text-[10px] font-mono uppercase tracking-widest text-[#6F6F6B]">
            <div>© {new Date().getFullYear()} HELMOS. MONOCHROME EDITORIAL AI ARCHITECTURE.</div>
            <button
              type="button"
              onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })}
              className="inline-flex items-center gap-1 text-[#0A0A0A] font-bold hover:opacity-75 transition-opacity cursor-pointer"
            >
              <span>BACK TO APEX</span>
              <ArrowUp className="w-3 h-3" />
            </button>
          </div>
        </div>
      </footer>
    </div>
  );
};
