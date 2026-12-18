# Learni account and billing emails

Import the [workflow](learni-account-mail.json) into the isolated n8n test instance. Configure the webhook HTTP Header Auth credential with the header `Authorization` and value `Bearer <N8N_WEBHOOK_SECRET>`. Configure Brevo separately through the mail node's HTTP Header Auth credential. Set `N8N_BASE_URL`, `N8N_WEBHOOK_SECRET` and the verified Brevo sender `LEARNI_BREVO_SENDER_EMAIL` in the API's server environment.

The JavaScript Code runner needs access to the built-in `crypto` module. The workflow derives the HMAC key from the bearer header already verified by n8n, so it does not need access to the instance environment. Keep environment access blocked. If external task runners are enabled, set the module allowlist on the JavaScript runner. [n8n Code module allowlists](https://docs.n8n.io/hosting/configuration/configuration-examples/modules-in-code-node/)

After Header Auth, the workflow verifies the timestamp and SHA-256 HMAC over the exact `signed_body` string. The allowed clock difference is two minutes. It handles sign-in codes and subscription confirmation and cancellation. Firebase sends verification and password reset emails directly. Disable execution payload storage so sign-in codes are excluded from workflow history.

PostgreSQL stores billing notifications in an outbox in the webhook transaction. An API worker retries failed deliveries and passes a stable idempotency key to Brevo. Brevo's documented deduplication window is 30 minutes. A delivery whose outcome stays unknown past that window can produce a duplicate. [Brevo idempotency](https://developers.brevo.com/docs/heterogenous-versions-batch-emails)

Verify valid, expired and altered envelopes and a temporary Brevo failure in the isolated instance. Roll out the signed-envelope workflow and the matching API together so login-code delivery stays available. Test with a verified internal sender and recipients from the approved test list.
