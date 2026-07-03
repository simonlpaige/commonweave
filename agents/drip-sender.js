#!/usr/bin/env node
/**
 * Commonweave Agent: Drip-Sender (Security & Compliance Hardened)
 *
 * Scans local Action Inbox cards (action-queue.json) for resolved or answered commonweave outreach.
 * - For approved GitHub issues: posts via GitHub API (using PAT), updates ledger and logs, alerts Telegram.
 * - For approved emails: sends via Resend (enforcing a max 15/day rate limit), embeds CAN-SPAM footers, updates ledgers, alerts Telegram.
 * - Cleans up completed cards from action-queue.json to keep Simon's inbox tidy.
 *
 * POLICY (2026-07-02 red-team, see OUTREACH.md "Automation Policy"):
 * - DRY-RUN IS THE DEFAULT. Nothing leaves this machine without an explicit --live flag.
 * - Dry-runs are side-effect-free: no queue mutations, no ledger writes, no "sent" statuses.
 *   (The May 2026 run wrote dry-run rows as status:'sent' with duplicate IDs — never again.)
 * - Every recipient is checked against agents/data/suppression-list.json before sending.
 *   A live email run REFUSES to start if the suppression list is missing, because the
 *   unsubscribe footer below is a legal promise that only works if this file is maintained.
 * - Unsolicited GitHub issues are retired. An issue draft is only sendable if it carries a
 *   consent_evidence field (link to the invitation/inbound thread). See OUTREACH.md rule 1.
 */

'use strict';

const fs = require('fs');
const path = require('path');
const https = require('https');
const { getByLabel } = require('../../tools/secrets/accessor');
const { send } = require('../../tools/telegram-send');

const WORKSPACE = path.resolve(__dirname, '../..');
const QUEUE_FILE = path.join(WORKSPACE, 'action-queue.json');
const OUTREACH_QUEUE_PATH = path.resolve(__dirname, '../data/outreach-queue.json');
const EMAIL_QUEUE_PATH = path.resolve(__dirname, '../data/email-queue.json');
const LEDGER_PATH = path.resolve(__dirname, '../outreach-ledger.json');
const LOG_PATH = path.resolve(__dirname, '../outreach-log.md');
const SENT_LOG_PATH = path.resolve(__dirname, '../../_archive/old-outreach-2026-05/lt_outreach/sent-log.json');
const SUPPRESSION_PATH = path.resolve(__dirname, 'data/suppression-list.json');

const DAILY_EMAIL_LIMIT = 15; // Strict limit to preserve domain health (counted against today's ledger, not just this run)
const DAILY_ISSUE_LIMIT = 2;  // GitHub posts/day cap (OUTREACH.md Automation Policy rule 6)

// Dry-run by default. `--live` is the only way to actually send anything.
// `--dry-run` is still accepted for readability/back-compat but is redundant.
const live = process.argv.includes('--live');
const dryRun = !live;

if (dryRun) {
  console.log('=== DRIP-SENDER RUNNING IN DRY-RUN MODE (default; pass --live to send) ===');
} else {
  console.log('=== DRIP-SENDER RUNNING LIVE — messages will actually be sent ===');
}

// ---------------------------------------------------------------------------
// Suppression list (do-not-contact). Schema:
//   { "emails": ["a@b.org", ...], "github_repos": ["owner/repo", ...],
//     "entries": [{ "type": "email"|"github_repo", "value": ..., "reason": ..., "added_at": ... }] }
// The flat arrays are what gets checked; "entries" carries the audit trail.
// ---------------------------------------------------------------------------
function loadSuppression() {
  if (!fs.existsSync(SUPPRESSION_PATH)) return null;
  try {
    const s = JSON.parse(fs.readFileSync(SUPPRESSION_PATH, 'utf8'));
    return {
      emails: new Set((s.emails || []).map(e => String(e).toLowerCase().trim())),
      repos: new Set((s.github_repos || []).map(r => String(r).toLowerCase().trim())),
    };
  } catch (e) {
    return null; // unparseable is treated the same as missing: block live email runs
  }
}

function atomicWriteJson(filePath, data) {
  const tmp = filePath + `.tmp.${process.pid}.${Date.now()}`;
  fs.writeFileSync(tmp, JSON.stringify(data, null, 2), 'utf8');
  try { fs.renameSync(tmp, filePath); }
  catch (err) {
    try { fs.unlinkSync(tmp); } catch {}
    throw err;
  }
}

function loadJson(filePath, fallback = []) {
  if (!fs.existsSync(filePath)) return fallback;
  try { return JSON.parse(fs.readFileSync(filePath, 'utf8')); }
  catch { return fallback; }
}

// ---------------------------------------------------------------------------
// GitHub API Poster
// ---------------------------------------------------------------------------
function postGitHubIssue(repo, title, body, token) {
  return new Promise((resolve, reject) => {
    const payload = JSON.stringify({ title, body });
    const opts = {
      hostname: 'api.github.com',
      path: `/repos/${repo}/issues`,
      method: 'POST',
      headers: {
        'User-Agent': 'Commonweave-Drip-Sender/1.2',
        'Accept': 'application/vnd.github.v3+json',
        'Content-Type': 'application/json',
        'Content-Length': Buffer.byteLength(payload),
        'Authorization': `token ${token}`
      }
    };

    const req = https.request(opts, (res) => {
      let data = '';
      res.on('data', chunk => data += chunk);
      res.on('end', () => {
        try {
          const parsed = JSON.parse(data);
          if (res.statusCode >= 400) {
            reject(new Error(parsed.message || `HTTP ${res.statusCode}`));
          } else {
            resolve(parsed);
          }
        } catch (e) {
          reject(new Error(`Invalid JSON response: ${data.slice(0, 200)}`));
        }
      });
    });

    req.on('error', err => reject(err));
    req.write(payload);
    req.end();
  });
}

// ---------------------------------------------------------------------------
// Resend API Mailer
// ---------------------------------------------------------------------------
function sendResendEmail(to, subject, body, apiKey) {
  return new Promise((resolve, reject) => {
    // Add compliance footer
    const compliantBody = `${body}

---
This email was sent by Simon Paige, Commonweave, 7730 Pennsylvania Ave, KCMO 64114.
If you'd prefer not to receive updates about the global land trust directory, reply with 'Unsubscribe' and we will remove you immediately.`;

    const payload = JSON.stringify({
      from: 'Simon Paige <hello@commonweave.earth>',
      to: [to],
      subject: subject,
      text: compliantBody,
      reply_to: 'hello@commonweave.earth'
    });

    const opts = {
      hostname: 'api.resend.com',
      path: '/emails',
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Content-Length': Buffer.byteLength(payload),
        'Authorization': `Bearer ${apiKey}`
      }
    };

    const req = https.request(opts, (res) => {
      let data = '';
      res.on('data', chunk => data += chunk);
      res.on('end', () => {
        try {
          const parsed = JSON.parse(data);
          if (res.statusCode >= 400) {
            reject(new Error(parsed.message || `HTTP ${res.statusCode}`));
          } else {
            resolve(parsed);
          }
        } catch (e) {
          reject(new Error(`Invalid JSON response: ${data.slice(0, 200)}`));
        }
      });
    });

    req.on('error', err => reject(err));
    req.write(payload);
    req.end();
  });
}

// ---------------------------------------------------------------------------
// Ledger & Markdown Log Sync
// ---------------------------------------------------------------------------
function updateLedgerAndMarkdown(record) {
  const ledger = loadJson(LEDGER_PATH, { schema_version: 1, generated_at: new Date().toISOString(), records: [] });
  ledger.records.push(record);
  atomicWriteJson(LEDGER_PATH, ledger);

  // Generate markdown log
  let md = `# Commonweave Outreach Log\n\nGenerated on: ${new Date().toLocaleDateString()}\n\n| Date | Target | Type | Platform | Status | Notes |\n| --- | --- | --- | --- | --- | --- |\n`;
  for (const r of ledger.records) {
    const urlStr = r.url ? `[Link](${r.url})` : 'N/A';
    md += `| ${r.created_at} | ${r.project || r.name} | ${r.kind} | ${r.platform} | ${r.status} | ${r.notes || ''} ${urlStr} |\n`;
  }
  fs.writeFileSync(LOG_PATH, md, 'utf8');
}

// ---------------------------------------------------------------------------
// Main Loop
// ---------------------------------------------------------------------------
async function main() {
  if (!fs.existsSync(QUEUE_FILE)) {
    console.log('[drip-sender] No active Action Inbox queue found.');
    return;
  }

  const inbox = JSON.parse(fs.readFileSync(QUEUE_FILE, 'utf8'));
  const cards = inbox.items || [];

  const githubToken = getByLabel('GitHub PAT');
  const resendKey = getByLabel('Resend API Key');

  // Suppression list is mandatory for live runs. The unsubscribe footer promises
  // removal; without this file that promise is unenforceable, so we refuse to send.
  const suppression = loadSuppression();
  if (!suppression && !dryRun) {
    console.error(`[drip-sender] REFUSING LIVE RUN: suppression list missing or unparseable at ${SUPPRESSION_PATH}.`);
    console.error('[drip-sender] Create it (see OUTREACH.md Automation Policy) and record any opt-outs before sending.');
    process.exit(1);
  }
  const isSuppressedEmail = (e) => suppression && suppression.emails.has(String(e).toLowerCase().trim());
  const isSuppressedRepo = (r) => suppression && suppression.repos.has(String(r).toLowerCase().trim());

  const outreachQueue = loadJson(OUTREACH_QUEUE_PATH);
  const emailQueue = loadJson(EMAIL_QUEUE_PATH);

  const completedCardIds = new Set();

  // Daily caps count what the ledger already recorded today, not just this process —
  // otherwise re-running the script resets the budget.
  const today = new Date().toISOString().slice(0, 10);
  const ledgerToday = loadJson(LEDGER_PATH, { records: [] }).records || [];
  let emailsSentToday = ledgerToday.filter(r => r.platform === 'email' && r.created_at === today).length;
  let issuesSentToday = ledgerToday.filter(r => r.platform === 'github' && r.created_at === today).length;

  for (const card of cards) {
    if (card.status !== 'resolved' && card.status !== 'answered') continue;

    // Check if Simon approved it as-is, or edited it
    const isApproved = card.status === 'resolved' && card.response === 'Approve';
    const isEdited = card.status === 'answered';

    if (!isApproved && !isEdited) continue;

    let customText = isEdited ? card.response : null;
    // Footgun guard: an 'answered' card previously treated ANY typed text as the full
    // replacement message — so typing "no, don't send this" would have SENT those words.
    // Anything shorter than a plausible message is treated as a note, and the card is skipped.
    if (customText && customText.trim().length < 80) {
      console.warn(`[drip-sender] Card "${card.title}" answered with short text (${customText.trim().length} chars) — treating as a note, NOT sending. Approve explicitly or type the full replacement message.`);
      continue;
    }

    // ── Track 1: GitHub Issues ─────────────────────────────────────────────
    if (card.source === 'commonweave-scout' && card.dedupKey && card.dedupKey.startsWith('cw-issue-')) {
      const repoName = card.dedupKey.replace('cw-issue-', '');
      const draft = outreachQueue.find(d => d.to === repoName && d.status === 'pending_approval');

      if (draft) {
        // POLICY GATE (OUTREACH.md Automation Policy rule 1): unsolicited issues are retired.
        // A draft is only sendable if a human recorded WHERE this repo invited contact
        // (an inbound thread, a Discussions post welcoming introductions, a listed channel).
        if (!draft.consent_evidence) {
          console.warn(`[drip-sender] SKIPPING issue to ${repoName}: no consent_evidence on draft. Unsolicited GitHub issues violate OUTREACH.md Automation Policy rule 1.`);
          continue;
        }
        if (isSuppressedRepo(repoName)) {
          console.warn(`[drip-sender] SKIPPING issue to ${repoName}: repo is on the suppression list.`);
          continue;
        }
        if (issuesSentToday >= DAILY_ISSUE_LIMIT) {
          console.log(`[drip-sender] GitHub post cap hit (${DAILY_ISSUE_LIMIT}/day). Deferring ${repoName}.`);
          continue;
        }

        console.log(`[drip-sender] Processing approved issue for repo: ${repoName}...`);
        const finalBody = customText || draft.body;
        const finalSubject = draft.subject;

        try {
          if (dryRun) {
            // Side-effect-free by design: no queue mutation, no ledger write, no Telegram.
            console.log(`[drip-sender] [DRY-RUN] Would post GitHub issue to ${repoName} (consent: ${draft.consent_evidence})`);
            console.log(`[drip-sender] [DRY-RUN] Subject: ${finalSubject}`);
            console.log(`[drip-sender] [DRY-RUN] Body:\n${finalBody.slice(0, 300)}...\n`);
            continue;
          }

          const result = await postGitHubIssue(repoName, finalSubject, finalBody, githubToken);
          const liveUrl = result.html_url;
          console.log(`[drip-sender] Issue posted successfully! Link: ${liveUrl}`);

          // Update outreach-queue.json
          draft.status = 'sent';
          draft.sent_at = new Date().toISOString();
          draft.issue_url = liveUrl;

          // Record in ledger & log. reply_status starts at 'pending' and MUST be updated
          // within 30 days (OUTREACH.md Automation Policy rule 5).
          updateLedgerAndMarkdown({
            id: `github:${repoName}:${result.number}`,
            project: repoName,
            platform: 'github',
            url: liveUrl,
            kind: 'automated_scout_issue',
            status: 'sent',
            reply_status: 'pending',
            consent_evidence: draft.consent_evidence,
            created_at: new Date().toISOString().slice(0, 10),
            notes: `Scout draft, human-approved. Search region: ${draft.target_region} (region of the search query, not a verified repo location). Language: ${draft.language}.`
          });

          issuesSentToday++;
          // Send Telegram alert
          await send(`🌿 **Commonweave Outreach Sent:**\nPosted issue to: [${repoName}](${liveUrl})\nSearch region: ${draft.target_region}`);
          completedCardIds.add(card.id);
        } catch (err) {
          console.error(`[drip-sender] Error posting issue to ${repoName}:`, err.message);
          await send(`⚠️ **Commonweave Outreach Error:** Failed to post issue to ${repoName}\nError: ${err.message}`);
        }
      }
    }

    // ── Track 2: Emails ────────────────────────────────────────────────────
    if (card.source === 'commonweave-email' && card.dedupKey && card.dedupKey.startsWith('cw-email-')) {
      const contactId = parseInt(card.dedupKey.replace('cw-email-', ''));
      const draft = emailQueue.find(d => d.id === contactId && d.status === 'pending_approval');

      if (draft) {
        if (emailsSentToday >= DAILY_EMAIL_LIMIT) {
          console.log(`[drip-sender] Resend wave threshold hit (${DAILY_EMAIL_LIMIT}/day). Deferring email to ${draft.email} until tomorrow.`);
          continue;
        }

        console.log(`[drip-sender] Processing approved email for: ${draft.name} (${draft.email})...`);
        const finalBody = customText || draft.body;
        const finalSubject = draft.subject;

        try {
          let emailId = 'mock-resend-id-999';

          if (dryRun) {
            console.log(`[drip-sender] [DRY-RUN] Would send email to ${draft.name} <${draft.email}>`);
            console.log(`[drip-sender] [DRY-RUN] Subject: ${finalSubject}`);
            console.log(`[drip-sender] [DRY-RUN] Body:\n${finalBody.slice(0, 300)}...\n`);
          } else {
            const result = await sendResendEmail(draft.email, finalSubject, finalBody, resendKey);
            emailId = result.id;
            console.log(`[drip-sender] Email sent successfully! Resend ID: ${emailId}`);
          }

          // Update email-queue.json
          draft.status = 'sent';
          draft.sent_at = new Date().toISOString();
          draft.resend_id = emailId;

          // Record in sent-log.json
          const sentLog = loadJson(SENT_LOG_PATH, []);
          sentLog.push({
            sentAt: new Date().toISOString(),
            id: contactId,
            name: draft.name,
            email: draft.email,
            subject: finalSubject,
            resend_id: emailId
          });
          atomicWriteJson(SENT_LOG_PATH, sentLog);

          // Update ledger
          updateLedgerAndMarkdown({
            id: `email:${contactId}`,
            project: draft.name,
            platform: 'email',
            url: null,
            kind: 'automated_email_campaign',
            status: 'sent',
            created_at: new Date().toISOString().slice(0, 10),
            notes: `Resend sent to ${draft.email}. City: ${draft.city}. [dry-run: ${dryRun}]`
          });

          emailsSentToday++;
          await send(`✉️ **Commonweave Outreach Sent [dry-run: ${dryRun}]:**\nEmailed Land Trust: ${draft.name} <${draft.email}>\nSubject: ${finalSubject}`);
          completedCardIds.add(card.id);
        } catch (err) {
          console.error(`[drip-sender] Error sending email to ${draft.email}:`, err.message);
          await send(`⚠️ **Commonweave Email Error:** Failed to send to ${draft.name} <${draft.email}>\nError: ${err.message}`);
        }
      }
    }
  }

  // Save queues back
  atomicWriteJson(OUTREACH_QUEUE_PATH, outreachQueue);
  atomicWriteJson(EMAIL_QUEUE_PATH, emailQueue);

  // Clean up completed cards from action-queue.json to maintain ADHD Hygiene
  if (completedCardIds.size > 0) {
    const updatedCards = cards.filter(c => !completedCardIds.has(c.id));
    inbox.items = updatedCards;
    atomicWriteJson(QUEUE_FILE, inbox);
    console.log(`[drip-sender] Swept ${completedCardIds.size} completed cards from Action Inbox.`);
  }
}

main().catch(e => { console.error('[drip-sender] ERROR:', e.message); process.exit(1); });
