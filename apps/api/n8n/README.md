# Learni account and billing mail workflow

Import `learni-account-mail.json` into the **Personal** project in n8n. Configure the imported nodes before activating:

1. On **Learni signed webhook**, select or create an HTTP Header Auth credential with header `Authorization` and value `Bearer <N8N_WEBHOOK_SECRET>`.
2. On **Send transactional email with Brevo**, select or create an HTTP Header Auth credential with header `api-key` and the Brevo API key.
3. Set the same random `N8N_WEBHOOK_SECRET` in `apps/api/.env`, and set `LEARNI_BREVO_SENDER_EMAIL` there to a sender address verified in Brevo. The API passes that configured sender to the workflow; this does not require n8n Variables.
4. Test the imported workflow with synthetic data while it remains unpublished. Verify the Header Auth credential and Brevo API credential are the intended ones, and confirm the sender is verified. Publish only after that controlled test succeeds. The production webhook path is `/webhook/learni-account-mail`.

The API sends JSON with a Bearer secret over HTTPS. It also emits `X-Learni-Timestamp` and `X-Learni-Signature`; the imported workflow does **not** validate those HMAC headers. Only the webhook's n8n Header Auth credential is checked. Do not rely on HMAC verification until a verifier is added and tested. The workflow only sends allow-listed events. Subscription events are emitted by the Stripe adapter; Supabase Auth confirmation and password-reset messages require custom SMTP to be configured separately in Supabase (Brevo SMTP credentials).

Stripe setup later: configure `/v1/webhooks/stripe` in Stripe and subscribe to `customer.subscription.created`, `customer.subscription.updated`, and `customer.subscription.deleted`. Set the signing secret as `STRIPE_WEBHOOK_SECRET`; the subscription should include `metadata.learni_user_id` (or `metadata.user_id`).
