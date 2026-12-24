// Contratos espejo de packages/contracts (KnowledgePacket 1.0.0 / ExperienceSpec 1.0.0).
export type Stance = "supports" | "challenges" | "contextualizes" | "qualifies";

export interface BibRef {
  id: string; slug: string; authors: string[]; title: string; container_title?: string | null;
  publisher?: string | null; year?: number | null; edition?: string | null; identifiers: Record<string, string>;
  identifier_check: string;
}

export interface EvidenceItem {
  id: string; stance: Stance; fragment: string; locator: string;
  document: { id: string; title: string; slug?: string | null; license_code: string; review_status: string; kind: string };
  reference?: BibRef | null; verification: string; verification_notes: string[];
  citation_key?: number | null; tier?: string | null;
}

export interface BibEntry {
  key: number; ref_id?: string | null; document_id?: string | null; authors: string[]; year?: number | string | null; title: string;
  container_title?: string | null; doi?: string | null; url?: string | null; tier: string; tier_label: string;
  identifier_check?: string | null; cited_by?: number | null; retracted: boolean; connector?: string | null; apa: string; chicago: string;
}

export interface Perspective { label: string; tradition: string; summary: string; held_by: string }

export interface PacketClaim {
  id: string; slug: string; statement: string; statement_sha256: string; asserted_by: string; discipline: string;
  category: string; category_label: string; is_event: boolean;
  date?: { start: number | null; end: number | null; precision: string; precision_label: string; label: string } | null;
  place?: { name: string; lat?: number | null; lon?: number | null } | null;
  subject?: string | null; illustration_kind?: string | null; consensus_note: string; insufficient_evidence_note: string;
  future_research_note: string; review_status: string; evidence: EvidenceItem[]; perspectives: Perspective[];
  origin?: "curated" | "llm_extracted"; generated_by?: { provider?: string; model?: string; title?: string };
}

export interface AnswerPoint { label: string; datum: string; measures: string; exact: boolean; explanation: string; certainty: "high" | "medium" | "low" | "none"; claim_ids: string[] }
export interface Answer { science: AnswerPoint; others: AnswerPoint[]; model: string | null; text?: string; text_claim_ids?: string[] }

export interface CouncilPoint { text: string; claim_ids: string[]; kind: string; author: string }
export interface Council {
  members: { code: string; name: string; role: string; claims: number; found?: number }[]; views: CouncilPoint[]; agreements: CouncilPoint[]; tensions: CouncilPoint[];
  objections: CouncilPoint[]; defenses?: CouncilPoint[]; conclusion: CouncilPoint | null; balance: { total?: number; notes?: string[] }; model: string | null;
}

export interface Studio {
  story: { title: string; paragraphs: CouncilPoint[] } | null;
  nodes: { id: string; kind: "lugar" | "nombre"; claim_ids: string[] }[]; edges: { a: string; b: string; claim_ids: string[] }[];
  atlas: MapSpec["points"];
  games: { id: string; title: string; instructions: string; options: string[]; items: { text: string; claim_id: string; answer: string }[] }[];
  images: { url: string; page_url: string; title: string; author: string; license: string; license_url: string; subject: string; claim_ids: string[] }[];
  people?: { name: string; who: string; text: string; claim_ids: string[]; record: { who: string; born: string; died: string; url: string; article: string } | null }[];
  narration: { text: string; claim_ids: string[] }[];
  language: { easy?: string; english?: string; readability?: string | null; readability_score?: number | null };
  review: { verdict: string; headline: CouncilPoint | null; missing: string[]; by_ai: boolean } | null;
}

export interface KnowledgePacket {
  packet_version: string; run_id: string; question: string; topic: string | null; generated_at: string;
  claims: PacketClaim[]; excluded_claims: { claim_id: string; reason: string }[]; uncertainties: string[]; answer?: Answer | null; council?: Council | null; studio?: Studio | null;
  limitations: string[]; coverage: { by_era?: Record<string, number>; gaps?: string[] }; sha256: string;
  bibliography?: BibEntry[];
  bibliography_metrics?: { references?: number; by_tier?: Record<string, number>; claims_with_peer_reviewed_support_pct?: number;
    claims_with_expert_support_pct?: number; evidence_excluded_retracted?: number; doi_resolved?: number };
  dimensions?: {
    library?: { claims_curated: number };
    question?: { wide: boolean };
    memory?: { claims: number; runs: string[] };
    published?: { documents: number; sources: string[]; queries: string[]; candidates_seen: number;
      mode?: string; catalog_matches?: number | null; full_texts?: number; subquestions?: string[] };
    experts?: { experts: { name: string; h_index: number; institution?: string }[]; documents: number; note?: string | null };
    llm?: { model: string | null; provider?: string | null; error?: string | null; proposed: number; accepted: number; unanswered: string; readings?: number; readings_failed?: number;
      fragments_read?: number; dates_removed?: number };
    operations?: {
      route?: { provider: string; model: string | null; reason: string };
      bridge?: { checked: { library: string; ok: boolean }[] };
      extract_recovery?: { recovered: string[] };
      licenses?: { works_by_license: Record<string, number> };
      identifiers?: { distinct_works: number; same_work: number[][] };
    };
  };
}

export const TIER_STYLE: Record<string, string> = {
  expert_peer_reviewed: "bg-emerald-100 text-emerald-900 dark:bg-emerald-900/40 dark:text-emerald-200",
  peer_reviewed: "bg-sky-100 text-sky-900 dark:bg-sky-900/40 dark:text-sky-200",
  published: "bg-stone-200 text-stone-900 dark:bg-stone-700 dark:text-stone-100",
  preprint: "bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-200",
  editorial: "bg-violet-100 text-violet-900 dark:bg-violet-900/40 dark:text-violet-200",
  user: "bg-stone-100 text-stone-800 dark:bg-stone-800 dark:text-stone-200",
};

export interface Question {
  id: string; claim_id: string; kind: string; prompt: string; options: string[]; correct_index: number; explanation: string;
}
export interface Mission { id: string; title: string; objective: string; questions: Question[]; pass_threshold: number }
export interface Stage {
  id: string; index: number; title: string; range_label: string; intro: string; event_claim_ids: string[]; mission?: Mission | null;
}
export interface Illustration {
  kind: string; alt: string;
  provenance: { creator: string; kind: string; license: string; is_reconstruction: boolean; notice: string; source_url?: string | null };
}
export interface TimelineEvent {
  claim_id: string; title: string; sort_key: number; date_label: string; precision: string; stage_id: string;
  narration: string; illustration: Illustration; place_name?: string | null;
}
export interface MapSpec {
  kind: "schematic"; notice: string; bounds: { min_lat: number; max_lat: number; min_lon: number; max_lon: number };
  points: { name: string; lat: number; lon: number; claim_ids: string[] }[];
}
export interface ExperienceSpec {
  spec_version: string; modality: "article" | "comparison_matrix" | "timeline" | "gamified_timeline"; title: string;
  language: string; packet_sha256: string; gamified: boolean; academic_mode_available: boolean;
  narration: { engine?: string; paid?: boolean; optional?: boolean };
  stages: Stage[]; events: TimelineEvent[]; map?: MapSpec | null;
  sections: { heading: string; intro: string; claim_ids: string[] }[]; notices: string[];
}

export interface Experience {
  id: string; run_id: string; owner_id: string; modality: string; title: string; status: string;
  knowledge_packet: KnowledgePacket; knowledge_packet_sha256: string; experience_spec: ExperienceSpec;
  created_at: string; published_at: string | null;
}

export interface Progress { completed_missions: string[]; answers: Record<string, Record<string, number>>; score: number; unlocked_stage: number }

export interface ClaimRow {
  id: string; slug: string; statement: string; asserted_by: string; discipline: string; category: string; category_label: string;
  is_event: boolean; date_start: number | null; date_end: number | null; date_precision: string; date_precision_label: string;
  date_label: string; consensus_note: string; insufficient_evidence_note: string; future_research_note: string;
  review_status: string; place_name: string | null; subject_name: string | null;
  evidence: {
    id: string; stance: Stance; exact_fragment: string; locator: string; document_id: string; document_title: string;
    license_code: string; verification_status: string; reference_slug: string | null; reference_title: string | null;
    reference_authors: string[] | null; reference_year: number | null;
  }[];
  perspectives: Perspective[];
}

export const STANCE_LABEL: Record<Stance, string> = {
  supports: "Respalda", challenges: "Cuestiona", contextualizes: "Contextualiza", qualifies: "Matiza",
};

export const CATEGORY_STYLE: Record<string, string> = {
  empirical_fact: "bg-emerald-100 text-emerald-900 dark:bg-emerald-900/40 dark:text-emerald-200",
  historical_document: "bg-sky-100 text-sky-900 dark:bg-sky-900/40 dark:text-sky-200",
  scholarly_consensus: "bg-indigo-100 text-indigo-900 dark:bg-indigo-900/40 dark:text-indigo-200",
  scientific_hypothesis: "bg-violet-100 text-violet-900 dark:bg-violet-900/40 dark:text-violet-200",
  philosophical_argument: "bg-fuchsia-100 text-fuchsia-900 dark:bg-fuchsia-900/40 dark:text-fuchsia-200",
  theological_interpretation: "bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-200",
  religious_belief: "bg-orange-100 text-orange-900 dark:bg-orange-900/40 dark:text-orange-200",
  contested: "bg-rose-100 text-rose-900 dark:bg-rose-900/40 dark:text-rose-200",
  uncorroborated: "bg-stone-200 text-stone-900 dark:bg-stone-700 dark:text-stone-100",
  open_question: "bg-yellow-100 text-yellow-900 dark:bg-yellow-900/40 dark:text-yellow-200",
};
