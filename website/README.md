# Ride Saathi waitlist website

Plain HTML, CSS and JavaScript, with a server-only Vercel function at
`/api/waitlist`. The Android app and Python backend are separate services.

## Run and check

Use Node.js 24. From `website/`:

```sh
npm test
npm run build
cp .env.example .env.local
# Fill in the two Resend values locally, then:
npm run dev:vercel
```

`npm run dev:vercel` builds the static files and starts the Vercel CLI (which
may ask you to sign in/link a project). The script is deliberately not named
`dev`: Vercel treats that name as the application's development command and
rejects it if it invokes `vercel dev` recursively. The empty `devCommand` in
`vercel.json` selects Vercel's static serving with API functions, overriding any
development command saved in Project Settings. Restart this command after
editing static files to rebuild `public/`.
For a visual-only preview, run `python3 -m http.server 8080 --directory public`
after building. A static file server cannot save waitlist submissions.
The build copies only an allowlist of public files to `public/`.

## Set up Resend

1. Create a dedicated segment named **Ride Saathi waitlist** in Resend.
2. Create an API key with permission to manage Contacts and Segments (a
   sending-only key will not work).
3. Set `RESEND_API_KEY` and `RESEND_WAITLIST_SEGMENT_ID` in Vercel's project
   environment variables. Use a separate segment for Preview deployments if
   you enable signups there. Never put the key in browser JavaScript.

The endpoint stores each email as a Resend contact in this segment. Existing
contacts are added to the segment without overriding their unsubscribe status.
Repeated signups do not create duplicate contacts. The UI reports success only
after Resend accepts the save. Provider failures allow retrying; addresses and
provider responses are not logged by the application.

This flow collects emails; it does not send a welcome email or verify ownership
with double opt-in. Send launch announcements to the waitlist segment through
Resend Broadcasts, using a verified sending domain and unsubscribe links.
Resend Contacts/Segments is the source of truth for the signup list and count.

References: [Create Contact](https://resend.com/docs/api-reference/contacts/create-contact),
[Add Contact to Segment](https://resend.com/docs/api-reference/contacts/add-contact-to-segment).

## Deploy to Vercel

1. Import this repository into Vercel and set **Root Directory** to `website`.
2. Select the **Other** framework preset. `vercel.json` configures the build
   command (`npm run build`), output (`public`) and Node function.
3. Add the Resend environment variables above for the intended deployment
   environments, then deploy. Redeploy after changing environment variables.
4. Open **Analytics** in the Vercel project and enable **Web Analytics**.
5. Submit an email you control on the deployed website; verify it appears in
   the Resend waitlist segment. Repeat the signup and confirm it stays one contact.
6. Visit the website and check the Vercel Analytics dashboard for traffic.

The previous `/download`, `/download/` and `/download/index.html` URLs redirect
to the waitlist. The static fallback also redirects for hosts without Vercel's
routing. No APK links remain on the website; existing GitHub releases are not
removed by this change.

The form includes a honeypot and same-origin browser checks. Before promoting
widely, configure a Vercel Firewall rate-limit rule for POST `/api/waitlist`
(for example, 5 requests per minute per IP), with thresholds appropriate to your
traffic and plan. These controls do not verify email ownership. Provider rate
limits or outages produce a retryable error instead of a false success.

## Analytics

`analytics.js` loads Vercel Web Analytics for pageviews and visitor statistics,
including traffic sources and device breakdowns in its dashboard. Localhost is
excluded. Query strings and fragments are stripped before events are sent;
signup emails and form values are never passed to analytics. No paid custom
events are required: use Resend segment counts for signups and Vercel for visits.

Analytics requires a Vercel deployment with Web Analytics enabled. It will not
collect data from a static local preview, and blockers can affect counts.
See [Vercel Web Analytics setup](https://vercel.com/docs/analytics/quickstart).
