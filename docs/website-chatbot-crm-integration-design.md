# Website AI Chatbot (`entaura.ai` & Multi-Product) ↔ CRM Integration Design

**Status:** Discussion & UI Mockup Complete (Not yet implemented in CRM codebase)  
**Interactive UI Preview:** [entaura_chat_crm_preview.html](../entaura_chat_crm_preview.html)

---

## 1. Feature Goal
Connect website AI chatbot sections (starting with **entaura.ai**, and supporting multiple products) directly into **Texol CRM** so every website visitor chat—including visitor contact info, AI summary, intent, and full message transcript—is captured and **attached against the relevant Lead** (and synced to Contacts).

---

## 2. Multi-Product Chatbot Integration (Per-Product Setup)
Because the CRM already supports multiple **Products** and per-product custom **Pipelines**, each Product can manage its own website chatbot connection independently:

- **In Add / Edit Product (`ProductsManager`):**
  - Toggle: **Enable Website Chatbot Integration** (`ON` / `OFF`).
  - **Webhook URL:** Shared CRM intake endpoint (e.g., `POST /api/leads/chatbot-webhook/`).
  - **Per-Product Secret Key:** Unique secret token generated for that specific product (e.g., one key for `entaura.ai`, a separate key for `Product B`).
  - **Matching & Routing Behavior:**
    - Automatically identifies which Product the chat came from using its Secret Key / `product_code`.
    - Attaches that Product to the matched or newly created Lead.
    - Routes new Leads into that Product's custom Pipeline (if configured).

---

## 3. How the Secret Key Security Works
The CRM webhook URL must be reachable from the external website backend without a logged-in user session. The **Secret Key** acts as a private password between each website server and the CRM:

1. **Key Generation:** The CRM generates a strong random key per product (e.g., `ent_whsec_...`), stored on the Product/integration record (hashed or securely stored).
2. **Server-Side Storage Only:** Store the Secret Key in the website's **backend** environment variables (never inside public frontend browser JavaScript).
3. **Header Verification:** Every webhook `POST` from `entaura.ai` sends the key in `X-Webhook-Secret`.
4. **CRM Validation:**
   - Valid key → identifies the exact Product and processes the chat.
   - Missing/invalid key → rejected immediately (`401`/`403`) without modifying CRM data.
5. **Key Rotation:** A **Regenerate Secret Key** action lets admins invalidate a compromised key anytime without losing existing Leads or past chat transcripts.

*(Note: Why server-to-server webhook is preferred over open browser POST — because authenticated server requests can safely attach chat logs directly against existing Leads without allowing anonymous spoofing/injection.)*

---

## 4. Lead Matching & Idempotency Flow
When `entaura.ai` sends a chat payload:

1. **Idempotency via `session_id`:**
   - Each chat uses the external `session_id` / `conversation_id` from the chatbot platform.
   - Duplicate webhooks or ongoing chat updates update the existing chat session record rather than creating duplicates.
2. **Match Existing Lead:**
   - Look up existing Leads by normalized `phone` or case-insensitive `email`.
   - Attach the chat session directly to the matched Lead, log an entry in `ActivityLog`, and notify the Lead's assigned sales rep.
3. **When No Matching Lead Exists Yet (Configurable per Product / Setting):**
   - **Option A:** Auto-create a new `Lead` (Stage: `New` in that Product's pipeline, Source: e.g. `entaura.ai Chatbot`) + linked `Contact`.
   - **Option B:** Create an unconverted `Contact` first (with chat details in `lead_info`) for sales review before turning into a Lead.

---

## 5. Planned Data Model & CRM UI

### Proposed Backend Model (`WebsiteChatSession`)
Linked via `ForeignKey(Lead)` (and optional `ForeignKey(Product)` / `ForeignKey(Contact)`):
- `session_id` (unique per source/product for idempotency)
- `lead` (`ForeignKey` to `leads.Lead`)
- `product` (`ForeignKey` to `products.Product`, nullable)
- `visitor_name`, `visitor_email`, `visitor_phone`
- `messages` (`JSONField`: list of `{ role: "visitor" | "bot", text, timestamp }`)
- `ai_summary`, `detected_intent`, `product_interest`, `page_url`
- `started_at`, `ended_at`, `created_at`, `updated_at`

### Proposed Webhook JSON Payload
```json
{
  "source": "entaura.ai",
  "session_id": "ent_sess_98413",
  "page_url": "https://entaura.ai/pricing",
  "visitor": {
    "name": "Aarav Sharma",
    "email": "aarav.sharma@apextraders.in",
    "phone": "+91 98765 43210"
  },
  "detected_intent": "Pricing & Enterprise Demo",
  "ai_summary": "Visitor inquired about Enterprise plan for 25 sales reps and API webhooks.",
  "messages": [
    { "role": "bot", "text": "Hi! Welcome to entaura.ai. How can I help you today?", "timestamp": "2026-12-07T15:40:00Z" },
    { "role": "visitor", "text": "We have 25 sales reps at Apex Traders...", "timestamp": "2026-12-07T15:41:00Z" }
  ]
}
```

### CRM Frontend UI Placement
- **Lead Details (`LeadDetails.jsx`):** New **`entaura.ai Chat` / `Website Chat`** tab alongside `Overview`, `Activities`, `Stage Tasks`, `Notes`, and `Files`, showing:
  - AI conversation summary card (intent, product interest, origin page, session ID).
  - Full chat transcript rendered in visitor/bot conversation bubbles.
- **Products Manager (`ProductsManager.jsx`):** Per-product **Website Chatbot Integration** toggle, Webhook URL copy field, Secret Key management (copy/regenerate), and unmatched-visitor rule (`Auto-create Lead` vs `Create Contact first`).

---

## 6. Open Questions to Confirm Before Implementation
1. **Trigger timing:** Does `entaura.ai` send the chat once when the session ends / visitor submits contact details, or incrementally on new messages?
2. **Sender architecture:** Can `entaura.ai` send from its backend with `X-Webhook-Secret`, or only from the browser widget?
3. **Unmatched visitor behavior:** Should new visitors auto-create a **Lead + Contact**, or start as an unconverted **Contact**?
4. **Closed Leads (`Won` / `Lost`):** If a returning visitor already has a closed Lead, should new chats attach to that Lead or open a new Lead?
5. **Exact payload fields:** Confirm the actual JSON field names `entaura.ai` produces so the CRM webhook serializer maps them seamlessly.
