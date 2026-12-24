"use client";
// Retratos de los agentes: su foto si existe (public/agentes) y, si no, un dibujo propio hecho en el navegador.
// Cada uno sale de su código, así que un agente tiene siempre la misma cara. El emblema dice su oficio.

import { usePhoto } from "@/components/Portraits";

const ICONS: Record<string, string> = {
  book: "M4 5c3-1 6-1 8 1 2-2 5-2 8-1v13c-3-1-6-1-8 1-2-2-5-2-8-1zM12 6v13",
  scroll: "M7 4h11v13a3 3 0 0 1-3 3H6a3 3 0 0 0 3-3V6a2 2 0 0 0-4 0v2h4M12 8h3M12 12h3",
  telescope: "M3 9l12-5 2 5-12 5zM11 12l-4 9M11 12l5 9M17 5l3-1 1 4-3 1",
  atom: "M12 12m-1.6 0a1.6 1.6 0 1 0 3.2 0a1.6 1.6 0 1 0 -3.2 0M12 3c3 0 3 18 0 18S9 3 12 3M4.2 7.5C5.700 4.900 21.300 13.900 19.800 16.500S2.700 10.100 4.200 7.500M19.800 7.500C21.300 10.100 5.700 19.100 4.200 16.500S18.300 4.900 19.800 7.500",
  leaf: "M5 19C4 10 10 4 20 4c0 10-6 16-15 15M5 19l9-9",
  dna: "M7 3c0 6 10 12 10 18M17 3c0 6-10 12-10 18M8.500 7h7M8.500 17h7M10 12h4",
  brain: "M12 5C10 2 5 4 6 8c-3 1-3 6 0 7-1 4 4 6 6 3 2 3 7 1 6-3 3-1 3-6 0-7 1-4-4-6-6-3zM12 5v13",
  mountain: "M3 19l6-11 4 6 2-3 6 8zM9 8l2 4-2-1-2 1",
  flask: "M9 3h6M10 3v6l-5 9a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-9V3M8 15h8",
  cross: "M12 3v18M6 8h12",
  chalice: "M6 4h12c0 6-3 8-6 8s-6-2-6-8zM12 12v7M8 20h8",
  crescent: "M16 4a9 9 0 1 0 4 13 8 8 0 0 1-4-13zM18 7l.7 1.6 1.800.200-1.300 1.200.400 1.800-1.600-.900-1.600.900.400-1.800-1.300-1.200 1.800-.200z",
  lamp: "M12 3v4M5 9c0 5 3 6 7 6s7-1 7-6M12 15v5M7 20h10M5 9V6M19 9V6M8.500 10V6M15.500 10V6",
  wheel: "M12 12m-8 0a8 8 0 1 0 16 0a8 8 0 1 0 -16 0M12 4v16M4 12h16M6.300 6.300l11.400 11.400M17.700 6.300L6.300 17.700",
  scale: "M12 4v16M7 20h10M5 7h14M5 7l-3 7h6zM19 7l-3 7h6z",
  lens: "M10 10m-6 0a6 6 0 1 0 12 0a6 6 0 1 0 -12 0M14.500 14.500L21 21",
  column: "M4 6l8-3 8 3zM6 9v9M10 9v9M14 9v9M18 9v9M4 20h16",
  globe: "M12 12m-9 0a9 9 0 1 0 18 0a9 9 0 1 0 -18 0M3 12h18M12 3c4 4 4 14 0 18-4-4-4-14 0-18",
  pulse: "M3 12h4l2-6 4 12 2-6h6",
  sigma: "M17 5H7l6 7-6 7h10",
  bars: "M4 20V11M10 20V5M16 20v-7M3 20h18M21 20V8",
  chip: "M7 7h10v10H7zM9 3v4M15 3v4M9 17v4M15 17v4M3 9h4M3 15h4M17 9h4M17 15h4",
  feather: "M20 4C10 4 6 12 6 18c6 0 14-4 14-14zM4 21L15 9",
  chat: "M4 5h16v11H10l-5 4v-4H4z",
  palette: "M12 3a9 9 0 1 0 0 18c3 0 0-4 3-4h3c5-4 1-14-6-14zM8 10h.100M12 7h.100M16 10h.100",
  razor: "M4 20L18 6l2-2v5L9 20zM13 11l3 3",
  people: "M9 8m-3 0a3 3 0 1 0 6 0a3 3 0 1 0 -6 0M3 20c0-8 12-8 12 0M17 11m-2.500 0a2.500 2.500 0 1 0 5 0a2.500 2.500 0 1 0 -5 0M15 20c1-5 6-5 6 0",
  clock: "M12 12m-9 0a9 9 0 1 0 18 0a9 9 0 1 0 -18 0M12 7v5l4 2",
  pin: "M12 21c-9-10-7-18 0-18s9 8 0 18zM12 9m-2 0a2 2 0 1 0 4 0a2 2 0 1 0 -4 0",
  graph: "M6 6m-2 0a2 2 0 1 0 4 0a2 2 0 1 0 -4 0M18 9m-2 0a2 2 0 1 0 4 0a2 2 0 1 0 -4 0M9 18m-2 0a2 2 0 1 0 4 0a2 2 0 1 0 -4 0M8 7l8 2M7 8l2 8M11 17l6-6",
  image: "M4 5h16v14H4zM4 17l5-6 4 4 3-3 4 5M16 9h.100",
  sound: "M4 9h4l5-4v14l-5-4H4zM16 9c2 2 2 4 0 6M19 6c4 4 4 8 0 12",
  check: "M12 3l8 3v6c0 5-4 8-8 9-4-1-8-4-8-9V6zM8 12l3 3 5-6",
  gear: "M12 12m-3 0a3 3 0 1 0 6 0a3 3 0 1 0 -6 0M12 2v4M12 18v4M2 12h4M18 12h4M5 5l3 3M16 16l3 3M19 5l-3 3M8 16l-3 3",
  gavel: "M9 4l7 7M6 7l7 7M7.500 5.500l7 7M10 11l-7 7M13 20h8",
};

const EMBLEM: Record<string, keyof typeof ICONS> = {
  hebrew_specialist: "scroll", hellenist_textual_critic: "lens", biblical_historian: "book", comparative_theologian: "globe", philosopher_of_religion: "column",
  cosmologist: "telescope", fundamental_physicist: "atom", evolutionary_biologist: "leaf", archaeologist: "column", neuro_psychologist: "brain", psychologist: "people",
  psychiatrist: "brain", physician: "pulse", historian: "clock", church_historian: "cross", judaism_scholar: "lamp", islam_scholar: "crescent", asian_religions_scholar: "wheel",
  anthropologist: "people", geneticist: "dna", geologist: "mountain", chemist: "flask", mathematician: "sigma", statistician: "bars", artificial_intelligence_expert: "chip",
  ethicist: "scale", jurist: "gavel", philosopher_of_science: "lens", historian_of_science: "telescope", linguist: "chat", arts_scholar: "palette",
  catholic_theologian: "chalice", orthodox_theologian: "cross", protestant_theologian: "book", patristics_scholar: "feather", christian_apologist: "cross",
  muslim_apologist: "crescent", jewish_apologist: "lamp", naturalist_critic: "razor", logic_analyst: "sigma", methodological_skeptic: "lens", hypothesis_advocate: "chat",
  consensus_analyst: "people", citation_verifier: "check", impartiality_auditor: "scale", council_chair: "gavel",
  intent_interpreter: "chat", dag_planner: "graph", execution_supervisor: "lens", model_router: "gear", budget_custodian: "scale", failure_recovery: "gear",
  universal_librarian: "book", bibliographic_discoverer: "lens", repository_connector: "graph", license_analyst: "check", identifier_normalizer: "sigma", provenance_auditor: "check",
  web_harvester: "globe", pedagogical_architect: "book", historical_scriptwriter: "feather", timeline_director: "clock", educational_game_designer: "gear",
  historical_cartographer: "pin", graph_designer: "graph", illustration_director: "image", audio_video_producer: "sound", biographer: "feather", contract_validator: "check",
  visual_auditor: "image", accessibility_localization: "globe", final_editorial_auditor: "check",
};

const SKIN = ["#f6d3b8", "#eebd98", "#d99f76", "#bd8058", "#94603f", "#6f452d"];
const HAIR = ["#1d1613", "#3b2417", "#6b4023", "#9a6a35", "#c9a05c", "#8e8b88", "#d8d5cf", "#7a2e1d"];
const WEAR = ["#1f2a44", "#3a2e4f", "#5b2333", "#1f4d45", "#4a3b2a", "#2d3b50", "#553018", "#31322f"];

function hash(s: string): number {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
  return h >>> 0;
}
export const hueOf = (code: string) => hash(code + "·tono") % 360;
export const colorOf = (code: string) => `hsl(${hueOf(code)} 58% 46%)`;

const HAIRSTYLES = [
  "M28 45C24 18 76 18 72 45C66 30 58 34 44 31C38 36 31 36 28 45Z",                                   // corto ladeado
  "M27 66C18 20 82 20 73 66L68 66C72 48 70 38 62 33C52 40 38 38 33 34C28 42 29 54 32 66Z",           // melena
  "M29 42C28 22 72 22 71 42C68 34 60 31 50 31C40 31 32 34 29 42Z",                                   // muy corto
  "M27 46a9 9 0 0 1 4-15 10 10 0 0 1 13-10 11 11 0 0 1 18 2 10 10 0 0 1 11 14 9 9 0 0 1 0 10c-3-9-9-13-12-14-9 5-24 3-28 2-3 3-5 6-6 11Z", // rizado
  "M28 46C22 20 78 20 72 46C68 34 58 30 50 30C42 30 32 34 28 46ZM50 9a9 9 0 1 1-.1 0Z",              // recogido
  "M30 38C32 30 40 27 44 27C36 33 33 40 31 50C29 46 29 42 30 38ZM70 38C68 30 60 27 56 27C64 33 67 40 69 50C71 46 71 42 70 38Z", // entradas
];

export function Avatar({ code, size = 48, title, badge = true, className = "" }: { code: string; size?: number; title?: string; badge?: boolean; className?: string }) {
  const photo = usePhoto(code);
  const h = hash(code), pick = <T,>(list: T[], shift: number) => list[(h >>> shift) % list.length];
  const moderator = code === "user";
  const hue = hueOf(code), skin = pick(SKIN, 3), hair = pick(HAIR, 7), wear = pick(WEAR, 11), style = (h >>> 15) % HAIRSTYLES.length;
  const glasses = (h >>> 19) % 3 === 0, beard = style !== 1 && style !== 4 && (h >>> 21) % 4 === 0, collar = (h >>> 23) % 2 === 0;
  const icon = ICONS[EMBLEM[code] ?? "feather"];
  const id = `av-${code}`;
  // Quien modera es una persona real: su propia foto o, si no la pone, el mazo. No se le inventa una cara.
  if (moderator) return (
    <svg width={size} height={size} viewBox="0 0 100 100" className={`shrink-0 ${className}`} role="img" aria-label={title ?? "Quien modera"} data-avatar={code}>
      <circle cx="50" cy="50" r="48" fill="#8a2c0d" />
      {photo ? <><clipPath id="av-user-c"><circle cx="50" cy="50" r="45" /></clipPath><image href={photo} x="5" y="5" width="90" height="90" preserveAspectRatio="xMidYMid slice" clipPath="url(#av-user-c)" /><circle cx="50" cy="50" r="46" fill="none" stroke="#f2c14e" strokeWidth="3" /></>
      : <><circle cx="50" cy="50" r="41" fill="none" stroke="#f2c14e" strokeWidth="3" />
      <path d={ICONS.gavel} transform="translate(20 20) scale(2.5)" fill="none" stroke="#fdf3dc" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" /></>}
    </svg>);
  return (
    <svg width={size} height={size} viewBox="0 0 100 100" className={`shrink-0 ${className}`} role="img" aria-label={title ?? "Avatar"} data-avatar={code}>
      <defs>
        <linearGradient id={id} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor={`hsl(${hue} 72% 72%)`} /><stop offset="1" stopColor={`hsl(${(hue + 50) % 360} 62% 38%)`} />
        </linearGradient>
        <clipPath id={`${id}-c`}><circle cx="50" cy="50" r="48" /></clipPath>
      </defs>
      <circle cx="50" cy="50" r="48" fill={`url(#${id})`} />
      {photo ? <image href={photo} x="2" y="2" width="96" height="96" preserveAspectRatio="xMidYMid slice" clipPath={`url(#${id}-c)`} /> : <g clipPath={`url(#${id}-c)`}>
        <circle cx="78" cy="18" r="26" fill="#fff" opacity=".13" />
        <path d="M14 100C16 72 84 72 86 100Z" fill={wear} />
        <path d="M43 64h14v14c-4 5-10 5-14 0Z" fill={skin} />
        {collar && <path d="M40 76l10 10 10-10 4 3-14 17-14-17Z" fill="#fbf6ee" opacity=".92" />}
        {style === 1 && <path d={HAIRSTYLES[1]} fill={hair} />}
        <ellipse cx="50" cy="48" rx="21" ry="24" fill={skin} />
        <circle cx="29" cy="50" r="4" fill={skin} /><circle cx="71" cy="50" r="4" fill={skin} />
        {beard && <path d="M29 50C30 82 70 82 71 50C66 64 60 60 50 60C40 60 34 64 29 50Z" fill={hair} />}
        <path d={HAIRSTYLES[style]} fill={hair} />
        <path d="M37 43q5-3 9 0M54 43q5-3 9 0" stroke={hair} strokeWidth="2" fill="none" strokeLinecap="round" />
        <circle cx="42" cy="49" r="2.6" fill="#2a1b12" /><circle cx="58" cy="49" r="2.6" fill="#2a1b12" />
        <path d="M50 50q-2 7 1 8" stroke="#000" strokeOpacity=".18" strokeWidth="1.6" fill="none" strokeLinecap="round" />
        <path d="M43 63q7 5 14 0" stroke={beard ? "#fbe9df" : "#8c3f33"} strokeWidth="2.2" fill="none" strokeLinecap="round" />
        {glasses && <g stroke="#2a1b12" strokeWidth="1.7" fill="none"><circle cx="42" cy="49" r="7" /><circle cx="58" cy="49" r="7" /><path d="M49 48q1-2 2 0" /></g>}
      </g>}
      <circle cx="50" cy="50" r="48" fill="none" stroke="#fff" strokeOpacity=".55" strokeWidth="2" />
      {badge && <g transform="translate(62 62)"><circle cx="18" cy="18" r="18" fill="#fffdf9" stroke={colorOf(code)} strokeWidth="3" />
        <path d={icon} transform="translate(6 6)" fill="none" stroke="#3b2a1c" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" /></g>}
    </svg>);
}
