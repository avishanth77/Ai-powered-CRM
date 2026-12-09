# TEXOL Configurable PLD CRM — PLD Overview & Current CRM Gap Analysis

This document summarizes what **PLD** means in the **TEXOL Configurable PLD CRM Platform Master Specification (v1.0)** and compares what is already implemented in the current CRM codebase against what is missing from the specification.

---

## 1. What Is PLD in the PDF?

In the PDF, **PLD** stands for **Product-Led Development** (*"Operationalise TEXOL's configurable Product-Led Development process"*, Page 1).

Rather than forcing every product through one generic sales checklist, **PLD** is a **configurable, product-specific qualification and sales engine**. Admins and Product Managers configure rules per product (`VanForces™`, `TaskForces ERP`, `EntAura.AI`, `AL Mawasil`, `SpeakOrder`, and future products) without writing new code.

### 1.1 End-to-End PLD Funnel (Section 5.4)
```text
Target Account → Lead → Product Interest → ICP Qualification
  → Problem Identification → PLD Score → Discovery
  → Product / Use-Case Mapping → Demo → POC / Pilot (optional)
  → SQL → Opportunity → Proposal → Negotiation → Won / Lost
  → Implementation → Adoption → Expansion / Referral
```

### 1.2 Per-Product Configurable Components (Section 6.1)
Under each `Product`, the PLD Engine configures:
- **ICP Profile:** Target criteria, weights, thresholds, and required evidence (e.g., FMCG with field vans for `VanForces`, enterprises with ERPs for `EntAura.AI`).
- **Problem Library:** Product-specific operational pains (e.g., *low outlet coverage*, *manual payroll*, *fragmented business context*).
- **Capability Mapping:** Links customer problems to product modules, capabilities, and use cases.
- **Qualification Questions & Templates:** Product-specific forms and KPIs for Discovery, Demo, and POC/Pilot.
- **Automation Rules & Stage Gates:** Product-level transitions and gating rules.

### 1.3 Weighted 7-Dimension PLD Score (Section 6.2)
The specification scores leads out of 100 across configurable weighted dimensions (example `VanForces` weights):

| Dimension | Example Weight | Evidence Example |
| :--- | :---: | :--- |
| **ICP Fit** | 20% | Industry, size, field sales, distribution model |
| **Problem Severity** | 20% | Documented operational pain and impact |
| **Business Value** | 15% | Expected measurable improvement |
| **Decision-Maker Access** | 15% | Economic buyer / buying committee identified |
| **Timeline** | 10% | Expected purchase window |
| **Technical Fit** | 10% | ERP, offline, integration and deployment fit |
| **Commercial Potential** | 10% | Expected contract/subscription value |

Configurable classification bands: `0–30 Nurture`, `31–60 Development`, `61–80 Qualified PLD`, `81–100 High Priority`.

### 1.4 Evidence-Based Stage Gates (Section 6.3)
Leads cannot advance to key stages unless minimum evidence is recorded:
- **ICP Qualified:** Required ICP criteria complete
- **Problem Confirmed:** At least one problem selected + evidence/impact
- **Discovery Complete:** Discovery fields + stakeholders + next action
- **Demo Complete:** Participants + use case + feedback + next action
- **POC Ready:** Scope + users + duration + success criteria + owner
- **SQL:** Problem, impact, solution, decision process, timeline, next commercial action
- **Opportunity:** Value, close date, products, stage, owner, probability/rule

*(Note: In the current CRM codebase, `backend/pld/` implements a simpler version using `PLDProblem`, `PLDScoringConfig`, `PLDAssessment`, and `PLDStageGate`, which [PROJECT_CONTEXT_MEMORY.md](file:///d:/texol/chat%20crm/docs/PROJECT_CONTEXT_MEMORY.md) previously labeled "Problem-Led Discovery", whereas the PDF expands this into the full **Product-Led Development** platform.)*

---

## 2. Current CRM Baseline (Already Built)

- **Core CRM Flow:** `Contacts → Leads → Customers` (`accounts`, `contacts`, `leads`, `customers`)
- **Products & Pipelines:** `Product`, `LeadProduct`, `CustomerProduct`, and per-product custom `Pipeline`s (`products`, `leads.Pipeline`)
- **Qualification & Gates:** Product-scoped `ICPQuestion`, stage-scoped `PLDProblem`, `PLDStageGate`, stage-specific `CustomPropertyDefinition`s, and automated `StageTaskRule`s
- **Comms, Intake & AI:** Team `Chat`, `FollowUp`s & Calendar, `ActivityLog`, `Notifications`, `Web-to-Lead`, `WebsiteChatSession` webhook, `Telegram`, and AI Call Summaries + AI Assistant (`ai`)

---

## 3. Missing Features Compared to the PDF

### 3.1 Partner Framework & Partner Portal *(Phase 3 — Missing)*
Currently, "Partner" only exists as a label (`Lead.LeadType.PARTNER` and a `Partner` lead source). Missing from Section 8 of the PDF:
- **Partner Master & Lifecycle:** `Partner` organisations with lifecycle states (`PROSPECT → ONBOARDING → ENABLED → AUTHORISED → ACTIVE → SUSPENDED/INACTIVE`), type, territory, owner, and commercial terms.
- **Partner Users & Isolated Portal:** `PartnerUser` logins scoped strictly to their own partner organisation (other partners' leads, internal margins, and confidential internal notes/comments hidden server-side).
- **Partner–Product Authorisation:** `PARTNER_PRODUCT` mapping authorised/certified products, territories, validity dates (`valid_from`/`valid_to`), and commission/revenue share %.
- **Deal Registration & Conflict Protection:** `DEAL_REGISTRATION` workflow (`SUBMITTED → DUPLICATE CHECK → TEXOL REVIEW → ACCEPTED → ACTIVE → OPPORTUNITY / EXPIRED / REJECTED`) checking customer + product + territory conflicts and enforcing protection windows.
- **Partner Enablement, Commissions & KPIs:** `PARTNER_CERTIFICATION`, `PARTNER_COMMISSION`, `PARTNER_ACTIVITY`, and Partner Dashboard/analytics.

### 3.2 Separate Accounts & Opportunities Layer *(Sections 5.1, 9, 11 — Missing)*
- **Accounts / Organizations:** Today company info is a text field (`company_name`) on `Contact`, `Lead`, and `Customer`. There is no shared `Account` entity supporting customer/prospect/partner/vendor classifications and multi-contact hierarchies before conversion.
- **Separate Opportunities:** Today `Lead` covers the entire funnel through `Won`/`Lost`. There is no separate `Opportunity` entity created after `SQL` qualification (`OPPORTUNITY` + `OPPORTUNITY_PRODUCT`).
- **Account–Product Health & Expansion:** `CustomerProduct` tracks status (`ACTIVE`/`TRIAL`/`CANCELLED`/`EXPIRED`), but lacks `renewal_date`, `health_score`, and automated expansion/cross-sell workflows.

### 3.3 Deeper Product & PLD Engine Features *(Sections 6, 7, 9.2–9.4, 26.4 — Missing)*
- **Product Hierarchy:** `Product → Module → Capability → Use Case → Problem Mapping` (currently `Product` is a flat record).
- **Configuration Versioning:** `Draft` vs. `Published` `PRODUCT_CONFIGURATION` versions linked to each PLD decision so historical scores remain reproducible.
- **Structured Discovery, Demo & POC/Pilot Modules:** Dedicated `Discovery` (pain/impact/stakeholders/constraints), `Demo` (template, participants, objections, fit), and `POC` state machine (`PLANNED → APPROVED → ACTIVE → REVIEW → COMPLETED / FAILED / CANCELLED` with baseline & target KPIs).
- **7-Dimension Weighted PLD Score:** Current `PLDProblem` sums selected problem points rather than computing weighted dimension scores across ICP, Problem Severity, Business Value, Decision-Maker Access, Timeline, Technical Fit, and Commercial Potential.

### 3.4 Additional User Roles & Commercial Permissions *(Sections 4.2, 19.1 — Missing)*
- Currently only 3 roles exist (`ADMIN`, `MANAGER`, `EXECUTIVE`).
- Missing roles: `Partner Manager`, `Partner User`, `Presales`, `Marketing`, `Product Manager`, `Customer Success`, and `Finance/Operations`.
- Missing field-level permissioning for sensitive commercial fields (margins, internal pricing, commissions) and logged PII export controls.

### 3.5 Campaigns, Guardrails, Outbound Webhooks & Telemetry *(Sections 5.1, 15, 17, 18.3 — Missing)*
- **Campaigns & ROI:** `Campaign` entity with dates, budget, and ROI calculation (`Attributed Won Revenue / Campaign Cost`).
- **Next-Action & Inactivity Guardrails:** Strict enforcement that active leads must have an owner and next action (`BR-001` / `BR-002`), plus automated escalation after configured days of inactivity.
- **Outbound CRM Webhooks:** Event emissions (`lead.created`, `pld.score.changed`, `poc.completed`, `opportunity.won`, `partner.deal_registered`, `account_product.health.changed`, etc.).
- **Product Telemetry:** Usage/health/expansion signal ingestion (Phase 7).

### 3.6 Specialized Dashboards, Multi-Currency & Localization *(Sections 16, 20, 21 — Missing)*
- Dedicated views for **PLD Funnel / Leakage**, **Partner Contribution**, **Cross-Sell / Expansion**, and **Customer Success** health.
- Cross-product multi-currency normalization in reporting/analytics and **Arabic / i18n** localization.
