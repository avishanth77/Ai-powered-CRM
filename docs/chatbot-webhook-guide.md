# Website AI Chatbot Webhook Guide

This document explains how the **Website AI Chatbot Webhook** (`POST /api/leads/chatbot-webhook/`) works end-to-end across the CRM backend, database models, security layer, and frontend UI.

---

## 1. Overview

External website chatbots (such as `entaura.ai` or separate product sites) send visitor chat transcripts, contact details, detected intent, and AI summaries to Texol CRM over an authenticated server-to-server webhook.

Each CRM **Product** manages its own chatbot integration independently:
- **Enable / Disable** toggle (`chatbot_enabled`)
- **Unique Secret Key** (`ent_whsec_...`) sent in `X-Webhook-Secret`
- **Custom Pipeline Routing** (automatically routes new Leads into that Product's custom `Pipeline` if configured)
- **Unmatched Visitor Rule** (`CREATE_LEAD` vs `CREATE_CONTACT`)
- **Closed Lead Rule** (`NEW_LEAD` vs `ATTACH_EXISTING` for `Won` / `Lost` leads)

---

## 2. End-to-End Request Flow

```mermaid
flowchart TD
    A["External Website Backend<br/>POST /api/leads/chatbot-webhook/<br/>Header: X-Webhook-Secret"] --> B{"Valid & enabled<br/>Product secret?"}
    B -- "Missing / Invalid" --> C["401 Unauthorized"]
    B -- "Disabled / Product mismatch" --> D["403 Forbidden"]
    B -- "Valid Product" --> E{"Existing WebsiteChatSession<br/>for (product, session_id)?"}

    E -- "Yes (Idempotent Update)" --> F["Merge messages & update summary/metadata<br/>Attempt Lead match if still unlinked<br/>Return 200 OK"]
    E -- "No (New Session)" --> G{"Match Lead by normalized<br/>phone or email__iexact?"}

    G -- "Active Lead (or Closed if ATTACH_EXISTING)" --> H["Attach LeadProduct<br/>Create WebsiteChatSession<br/>Log ActivityLog + Notify Assignee<br/>Return 201 Created"]
    G -- "No Match" --> I{"Product unmatched<br/>behavior?"}

    I -- "CREATE_LEAD (Default)" --> J["Create Lead in Product Pipeline + Stage 'New'<br/>Create/Link Contact & LeadProduct<br/>Run Auto-Assignment & Stage Tasks<br/>Create WebsiteChatSession + Notify<br/>Return 201 Created"]
    I -- "CREATE_CONTACT" --> K["Create/Update unconverted Contact<br/>Store summary in Contact.lead_info<br/>Create WebsiteChatSession (lead=null)<br/>Notify Admins/Managers<br/>Return 201 Created"]
```

---

## 3. Secret Key Security & Rotation

Implemented in [backend/products/models.py](file:///d:/texol/chat%20crm/backend/products/models.py), [backend/products/serializers.py](file:///d:/texol/chat%20crm/backend/products/serializers.py), and [backend/products/views.py](file:///d:/texol/chat%20crm/backend/products/views.py):

1. **Key Format & Storage:**
   - Generated keys use the format `ent_whsec_<urlsafe_random_token>`.
   - The database **never stores the plaintext key**. Only its **SHA-256 hex digest** (`chatbot_secret_hash`), a masked preview (`chatbot_secret_preview`, e.g., `ent_whsec_Ab3d...9xYz`), and `chatbot_secret_rotated_at` are stored on `Product`.
2. **One-Time Reveal & Role Scoping:**
   - Enabling `chatbot_enabled=True` on a Product without an existing key automatically generates one and returns `generated_chatbot_secret` once in that response.
   - Rotating a key via `POST /api/products/{id}/regenerate-chatbot-secret/` immediately invalidates the old key and returns the new `chatbot_secret` once.
   - Only `ADMIN` and `MANAGER` users (or superusers) can mutate products, regenerate secret keys, or view `chatbot_secret_preview`. Regular Sales Executives receive `403 Forbidden` on key rotation and an empty `chatbot_secret_preview`.
3. **Webhook Authentication (`X-Webhook-Secret`):**
   - `WebsiteChatbotWebhookView` hashes the incoming `X-Webhook-Secret` header and checks `Product.find_by_chatbot_secret(...)` using `constant_time_compare`.
   - Missing or unknown key → `401 Unauthorized`.
   - Inactive product or `chatbot_enabled=False` → `403 Forbidden`.
   - If the payload includes `product_code` or `product_id` and it does not match the authenticated Product → `403 Forbidden`.
   - **Production rule:** Store `X-Webhook-Secret` only in your website backend's environment variables—never expose it in public browser JavaScript.

---

## 4. API Reference

### A. Receive Chatbot Webhook
`POST /api/leads/chatbot-webhook/`  
- **Auth:** `X-Webhook-Secret: <ent_whsec_...>` (CSRF-exempt, no JWT required)
- **Throttle:** `chatbot_webhook` (`120/min` in `REST_FRAMEWORK['DEFAULT_THROTTLE_RATES']`)

#### Example Request Payload
```json
{
  "source": "entaura.ai",
  "session_id": "ent_sess_98413",
  "page_url": "https://entaura.ai/pricing",
  "visitor": {
    "name": "Aarav Sharma",
    "email": "aarav.sharma@apextraders.in",
    "phone": "+91 98765 43210",
    "company": "Apex Traders"
  },
  "detected_intent": "Pricing & Enterprise Demo",
  "ai_summary": "Visitor inquired about Enterprise plan for 25 sales reps and API webhooks.",
  "product_interest": "Enterprise Plan",
  "started_at": "2026-12-07T15:40:00Z",
  "ended_at": "2026-12-07T15:45:00Z",
  "messages": [
    {
      "role": "bot",
      "text": "Hi! Welcome to entaura.ai. How can I help you today?",
      "timestamp": "2026-12-07T15:40:00Z"
    },
    {
      "role": "visitor",
      "text": "We have 25 sales reps at Apex Traders and want Enterprise pricing.",
      "timestamp": "2026-12-07T15:41:00Z"
    }
  ]
}
```

#### Flexible Field Mapping
- `session_id`: Also accepts `conversation_id` (required).
- `visitor`: Nested object or flat keys (`visitor_name`/`name`, `visitor_email`/`email`, `visitor_phone`/`phone`, `company_name`).
- `messages`: Normalizes `role` (`bot`/`assistant`/`ai`/`agent`/`system` → `"bot"`, anything else → `"visitor"`), `text` (`text`/`content`/`message`), and `timestamp` (`timestamp`/`created_at`).
- `ai_summary` / `summary`, `detected_intent` / `intent`, optional `metadata` object.

#### Status Codes
- `201 Created` — New `WebsiteChatSession` created (matched to an existing Lead, or created a new Lead / Contact).
- `200 OK` — Existing `WebsiteChatSession` updated idempotently (`created: false`).
- `400 Bad Request` — Missing `session_id`, invalid email format, non-list `messages`, or empty payload with no visitor/messages/summary.
- `401 Unauthorized` — Missing or invalid `X-Webhook-Secret`.
- `403 Forbidden` — Product disabled/inactive or `product_code`/`product_id` mismatch.

---

### B. List Website Chats for a Lead
`GET /api/leads/{id}/website-chats/`
- **Auth:** Authenticated JWT user; scoped by `LeadViewSet` permissions (Sales Executives can only access leads assigned to or created by them).
- **Response:** `{ "success": true, "data": [ ...WebsiteChatSessionSerializer... ] }` ordered by `-updated_at, -created_at`.

### C. Regenerate Product Secret Key
`POST /api/products/{id}/regenerate-chatbot-secret/`
- **Auth:** Authenticated `ADMIN` or `MANAGER` (or superuser).
- **Response:** `{ "success": true, "data": { "product_id", "chatbot_secret", "chatbot_secret_preview", "chatbot_secret_rotated_at", "chatbot_webhook_path" } }`.

---

## 5. Matching, Idempotency & Conversion Rules

### Idempotency & Incremental Updates
- `WebsiteChatSession` enforces uniqueness on `(product, session_id)` (and `(source, session_id)` when `product` is null).
- Re-sending the same `session_id` updates the existing row inside `transaction.atomic()` (`select_for_update()`):
  - If the incoming `messages` list has at least as many messages as the stored list (full transcript re-send), it replaces the transcript.
  - Otherwise, it appends only unseen `(role, text, timestamp)` messages (incremental updates).
  - If the session was previously unlinked (`lead=None`) and newly arrived contact info matches a Lead, it links that Lead automatically.

### Lead Matching
`_find_matching_lead(phone, email, closed_behavior)` searches in order:
1. **Normalized phone** (7+ digits): compares digits via exact match or 10-digit suffix match so `+91 98765 43210` matches `9876543210`.
2. **Case-insensitive email** (`email__iexact`).
3. **Active vs. Closed leads:** Open leads (not in `won`/`lost`) always take precedence. If only a `Won` or `Lost` lead matches:
   - `NEW_LEAD` (default): treats it as unmatched so a new Lead (or Contact) opens for the new inquiry.
   - `ATTACH_EXISTING`: attaches the session to the existing closed Lead.

### Pipeline Routing, Assignment & Contact Conversion
- **Option A (`CREATE_LEAD`):**
  - Resolves `LeadSource` from `product.chatbot_source_name` or payload `source` (creating it if needed).
  - Resolves `Pipeline.get_for_product(product)` so Products with a custom pipeline automatically receive the new Lead in that pipeline's initial stage (`new`).
  - Creates a `LeadProduct` item, creates or links a `Contact` (`converted_at` set), runs `assign_lead_to_salesman(..., channel='web_to_lead', product=product)`, instantiates stage tasks (`execute_stage_task_automations`), writes an `ActivityLog` entry, and notifies the assigned rep + active Admins/Managers.
- **Option B (`CREATE_CONTACT`):**
  - Creates or updates an unconverted `Contact` with summary/intent/page details in `lead_info`, creates `WebsiteChatSession(lead=None, contact=contact)`, and notifies Admins/Managers.
  - When a rep later converts that Contact via `POST /api/contacts/{id}/convert-to-lead/`, [backend/contacts/views.py](file:///d:/texol/chat%20crm/backend/contacts/views.py) automatically links all `website_chat_sessions` to the new Lead, attaches `LeadProduct`, and routes into the Product's custom pipeline (when no explicit stage was passed).

---

## 6. CRM UI & Local Testing

### Frontend Integration
- **Products Manager** ([ProductsManager.jsx](file:///d:/texol/chat%20crm/frontend/src/components/ProductsManager.jsx)): `Website Chat` status column and a Chatbot Integration panel inside the Add/Edit Product modal (toggle, Webhook URL copy, one-time Secret Key display & `Regenerate Key`, unmatched-visitor rule, closed-lead rule, source label).
- **Lead Details** ([LeadDetails.jsx](file:///d:/texol/chat%20crm/frontend/src/pages/LeadDetails.jsx), [HubSpotWebsiteChatTab.jsx](file:///d:/texol/chat%20crm/frontend/src/components/hubspot/HubSpotWebsiteChatTab.jsx)): `Website Chat` tab (shows `<source> Chat` for single-source leads) with session switcher, AI summary card, metadata grid, and visitor/bot chat bubbles.
- **Contacts** ([Contacts.jsx](file:///d:/texol/chat%20crm/frontend/src/pages/Contacts.jsx)): `Chat (N)` badge on contacts that have linked `WebsiteChatSession` records.

### Testing Locally
1. **Interactive Simulator:** Open [demo_chatbot_webhook.html](file:///d:/texol/chat%20crm/demo_chatbot_webhook.html) in a browser, paste your product's `ent_whsec_...` key, chat in the simulated `entaura.ai` widget, and submit contact details to see real-time `201` / `200` responses and jump straight to the Lead's `Website Chat` tab.
   - Note: In `DEBUG=True`, [backend/leads/apps.py](file:///d:/texol/chat%20crm/backend/leads/apps.py) enables CORS for `/api/leads/chatbot-webhook/` and [backend/config/settings.py](file:///d:/texol/chat%20crm/backend/config/settings.py) allows the `x-webhook-secret` header so local HTML test pages work directly.
2. **Automated Tests:**
   ```powershell
   cd backend
   py manage.py test leads.tests_chatbot_webhook
   ```
   Covers authentication (`401`/`403`), key rotation, Lead/Contact auto-creation, custom pipeline routing, normalized phone matching, idempotent message merging, `CREATE_CONTACT` + conversion linking, closed-lead rules, and `GET /api/leads/{id}/website-chats/` RBAC/IDOR scoping.
