# Seed schema (one YAML list per batch file)

```yaml
- name: Bolna
  website: https://www.bolna.ai          # company's own site
  domain: bolna.ai                       # web domain, no www
  city: Bengaluru                        # HQ / India engineering city
  sector: Voice AI                       # short label
  tags: [voice-agents, llm-infra]        # 2-5 kebab-case tags
  stage: seed                            # pre-seed|seed|series-a|series-b|series-c+|bootstrapped|unknown
  founded_year: 2024                     # int or null
  headcount_band: "11-50"                # 1-10|11-50|51-200|201-500|500+|unknown
  yc_batch: F25                          # or null
  description: Platform for building production voice AI agents.   # own words, 1-2 sentences
  hiring_signal: "Founder posted ML engineer hiring call (Nov 2026)"  # or null
  github_org: bolna-ai                   # or null
  why_work_here: Voice agents are the hardest agent-reliability problem; tiny team, real infra.  # one honest line for an applied LLM/agents/evals engineer
  rubric: {eng_depth: 5, stage_fit: 5, hiring: 4, accessibility: 4, sector_fit: 5}   # 1-5 each
  sources: [https://..., https://...]    # every company fact above must be supported by one of these
  founders:
    - name: Prateek Sachan
      role: Co-founder & CTO
      location: Bengaluru                # or null
      education:
        - {institution: "IIT Bombay", degree: "B.Tech", field: "Computer Science", year: 2016}   # unknown subfields -> null
      past_companies: [Zomato, BrowserStack]
      interests: []                      # only if the person publicly states them
      hometown: null                     # only if publicly stated
      bio: One factual sentence.
      links: {linkedin: null, x: null, website: null, github: null}   # URLs only, never scraped
      public_email: null                 # ONLY if the person/company published it on their own site; else null
      sources: [https://...]             # every founder fact must be supported by one of these
```

Rules: no fabrication; unknown = null; sources must be real URLs you actually opened; no LinkedIn scraping (recording a LinkedIn URL found via search is fine, reading its contents is not); respect robots/ToS.
