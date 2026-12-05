export const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api";
export const DEMO = process.env.NEXT_PUBLIC_DEMO_MODE === "true";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function demoGet<T>(path: string): Promise<T> {
  const { demoResolve } = await import("./demo");
  return demoResolve<T>(path);
}

export async function get<T>(path: string): Promise<T> {
  if (DEMO) return demoGet<T>(path);
  const res = await fetch(`${API}${path}`, { cache: "no-store" });
  if (!res.ok) throw new ApiError(res.status, (await res.json().catch(() => ({}))).detail ?? res.statusText);
  return res.json();
}

export async function send<T>(path: string, method: "POST" | "PUT" | "PATCH" | "DELETE", body?: unknown): Promise<T> {
  if (DEMO) throw new ApiError(403, "Read-only demo. Clone the repo to run it locally with Ollama.");
  const res = await fetch(`${API}${path}`, {
    method,
    headers: body instanceof FormData ? undefined : { "Content-Type": "application/json" },
    body: body instanceof FormData ? body : body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) throw new ApiError(res.status, (await res.json().catch(() => ({}))).detail ?? res.statusText);
  return res.json();
}

export type Reason = { kind: string; label: string; strength: number; user_fact_id: number | null; fact_id: number | null };
export type Breakdown = { commonality: number; semantic: number; preference: number; signal: number };

export type CompanyCard = {
  id: number; slug: string; name: string; domain: string; website: string; city: string; sector: string;
  tags: string[]; stage: string; founded_year: number | null; headcount_band: string; yc_batch: string | null;
  hiring_signal: string | null; github_org: string | null;
};

export type PersonRow = {
  rank: number; id: number; name: string; role: string; location: string | null; company: CompanyCard;
  score: number; breakdown: Breakdown; reasons: Reason[];
  email: { address: string; status: string; confidence: number } | null;
  stage: string; links: Record<string, string>;
};

export type Fact = {
  id: number; subject_type: string; subject_id: number; kind: string; value: string; normalized: string;
  detail: string; source_url: string; retrieved_at: string;
};

export type EmailCandidate = {
  id: number; address: string; pattern: string; prior: number; evidence: string; mx_ok: boolean | null;
  provider: string; smtp_result: string; catch_all: boolean | null; status: string; confidence: number;
  reason: string; is_best: boolean;
};

export type OutreachEvent = { id: number; person_id: number; draft_id: number | null; type: string; at: string; meta: Record<string, unknown>; person?: string };

export type PersonDetail = {
  person: { id: number; name: string; role: string; location: string | null; hometown: string | null; bio: string;
    links: Record<string, string>; public_email: string | null; sources: string[]; stage: string };
  company: CompanyCard & { description: string; why_work_here: string; rubric: Record<string, number>; sources: string[];
    github: Record<string, unknown> };
  facts: Record<string, Fact[]>;
  company_facts: Fact[];
  score: number | null; breakdown: Breakdown; reasons: Reason[];
  emails: EmailCandidate[];
  drafts: { id: number; kind: string; subject: string; status: string; created_at: string }[];
  events: OutreachEvent[];
  colleagues: { id: number; name: string; role: string }[];
};

export type UserFact = { id: number; kind: string; value: string; normalized: string; detail: string; source: string; confidence: number };
export type ProfilePayload = {
  profile: { name: string; email: string; headline: string; answers: Record<string, unknown>; preferences: Record<string, unknown> };
  facts: Record<string, UserFact[]>;
  has_cv: boolean;
};

export type Sentence = { paragraph: number; text: string; fact_ids: string[] };
export type Citation = { who: string; kind: string; value: string; detail: string; source: string; url: string | null; retrieved_at?: string };
export type Checks = {
  words?: number; avg_sentence_words?: number; links?: number; personal_hooks?: number; grounded?: boolean;
  spam_words?: string[]; issues?: string[]; email_confidence?: number | null; verdict?: string;
  unsupported?: { index: number; reason: string; by: string }[]; judge?: string; revisions?: number; edited?: boolean;
};
export type DraftRow = {
  id: number; person_id: number; kind: string; subject: string; body: string; status: string; error: string;
  revision: number; checks: Checks; proof_of_work: string; to_address: string; message_id: string;
  created_at: string; updated_at: string;
  person: { id: number; name: string; role: string; stage: string };
  company: { id: number; name: string; domain: string };
};
export type DraftDetail = DraftRow & {
  sentences: Sentence[]; hooks: Record<string, unknown> & { reasons?: Reason[]; angle?: string };
  citations: Record<string, Citation>;
  runs: { id: number; graph: string; status: string; started_at: string }[];
};

export type RunEvent = {
  run_id?: number; type: string; node?: string; ts: number; status?: string; ms?: number; output?: unknown;
  error?: string | null; label?: string; waiting_on?: string[];
};
export type RunSummary = {
  id: number; graph: string; status: string; started_at: string; finished_at: string | null; draft_id: number | null;
  person: string | null; nodes: number; ms: number; retries: number;
};
export type GraphShape = { nodes: string[]; edges: [string, string][] };

export type Health = {
  ok: boolean;
  ollama: { reachable: boolean; models: string[]; required: Record<string, boolean> };
  send_mode: string; self_email_set: boolean; smtp: { host: string; auth: boolean }; imap: boolean;
  models: { gen: string; judge: string; embed: string };
};
