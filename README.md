# PDF Editor

Simple online PDF cleaner that improves scanned pages, removes noise, enhances contrast, sharpness, and compresses documents.  
Built with **Flask**, **PyMuPDF**, **OpenCV**, and **Pillow**.

## Features
- Page-by-page preview
- Auto enhancement (contrast, sharpness, denoise)
- Manual controls: brightness, contrast, sharpness
- Crop tool
- Selection enhancement
- Clear area tool
- Rotate pages
- Deskew scanned pages
- Background removal
- Adjustable PDF compression
- Undo / Redo system
- Optional page-size alignment to the most common detected format
- Delete pages and reorder them before export
- Optional one-time checkout to unlock batch editing for larger PDFs and higher compression quality

## Tech Stack
- Python 3
- Flask
- PyMuPDF
- OpenCV
- Pillow
- Gunicorn (VPS deployment)

## PDF tools and project structure
- `/pdf-cleaner/` is the existing Cleaner. Its interface is in
  `templates/index.html`, `static/script.js`, and `static/style.css`.
- `/pdf-cleaner/merge/` combines 2–20 PDFs in the displayed order.
  Its interface is in `templates/pdf_merge/` and `static/pdf_merge/`.
- `/pdf-cleaner/split/` extracts page ranges into one PDF or a ZIP containing
  one PDF per range. Its interface is in `templates/pdf_split/`.
- `/pdf-cleaner/redact/` lets users mark areas on page previews. Its interface
  is in `templates/pdf_redact/` and `static/pdf_redact/`; processing is in
  `services/redaction_service.py`.
- `templates/pdf_tools/` and `static/pdf_tools/` hold their shared layout and
  styling; `services/pdf_tools.py` implements their PDF operations. Routes are
  registered in `app.py`. Existing Cleaner processing remains in
  `services/pdf_service.py` and its editor state in `services/page_store.py`.

Merge and Splitter process uploads for each request independently of the
Cleaner session, with no application-level persistent document storage.
Requests are limited to 200 MB and 100 total pages; Merge accepts at most 20
files. Password-protected PDFs are not supported. These operations copy PDF
pages without rendering them as images, but document-level properties such as
bookmarks, forms, and signatures may not survive and should be checked.
The existing `/pdf-cleaner/` proxy covers all four paths; no separate nginx
location is required. Integration cards, legal notices, translations and
sitemap entries are maintained in the separate `sackofhacks` repository.

Redactor renders every page, paints selected pixels black, and builds a new
PDF exclusively from those images. Original PDF text layers, annotations,
attachments, forms, metadata, bookmarks and signatures are not copied. This
also means all text becomes non-selectable and quality may change. It cannot
identify confidential content automatically: users must mark all sensitive
areas and check every page and the downloaded result. It processes each
request independently of the Cleaner session, with uploads up to 25 MB,
50 pages and bounded render dimensions; password-protected PDFs are not
supported. The browser sends the source file to the server for each preview
and export request. The application does not persist it in the Cleaner
database, though the web stack may use temporary files.

## Deployment
The GitHub Actions workflow tests Python 3.10 and 3.14 for pull requests targeting
`main` and pushes to `main`. A push to `main` is deployed to the VPS over SSH
only after the tests pass. Configure the `SSH_PRIVATE_KEY`, `SSH_USER`,
`SSH_HOST`, and `SSH_KNOWN_HOSTS` repository secrets for deployment.
`SSH_KNOWN_HOSTS` must contain the verified host key line for the VPS (obtain
and verify its fingerprint through a trusted channel). The VPS must have the
application at `/var/www/pdfcleaner` and a `pdfcleaner` systemd service
configured. Deployments upload an archive of the tested commit rather than
running `git pull` on the VPS, so local changes in the server checkout cannot
block a release. The archive replaces tracked application files but leaves
`.git`, the virtual environment, and runtime data such as `instance/`, `pages/`,
and `uploads/` untouched. After restarting the service, the workflow checks
that the app responds locally before reporting a successful deployment.

Install the pinned dependencies with `python -m pip install -r requirements.txt`
and run the application with `gunicorn app:app`.

### Serving under a URL prefix
To serve the editor at `https://sackofhacks.com/pdf-cleaner/` behind Nginx, proxy
`/pdf-cleaner/` to the app with the URI suffix stripped and set
`X-Forwarded-Prefix: /pdf-cleaner`. Keep Gunicorn bound to localhost so only
the trusted Nginx proxy can supply this header. The editor uses this prefix for
its static assets and API requests; the existing root route remains unchanged.

### Contact feedback email
The Sack of Hacks contact form posts to `/pdf-cleaner/feedback`, which is
handled by this Flask service. Configure SMTP through a systemd override rather
than committing credentials. Run `systemctl edit pdfcleaner` and add:

```ini
[Service]
Environment="FEEDBACK_SMTP_HOST=smtp.example.com"
Environment="FEEDBACK_SMTP_PORT=587"
Environment="FEEDBACK_SMTP_USERNAME=your-smtp-user"
Environment="FEEDBACK_SMTP_PASSWORD=your-smtp-app-password"
Environment="FEEDBACK_FROM_EMAIL=your-verified-sender@example.com"
Environment="FEEDBACK_TO_EMAIL=vovchak.v@gmail.com"
```

Use the SMTP provider's TLS submission endpoint and an app-specific password
or SMTP credential. Then run `systemctl daemon-reload` and
`systemctl restart pdfcleaner`. The endpoint accepts same-host form
submissions, validates message fields, and does not store a separate feedback
database. The provider and recipient mailbox retain delivered messages under
their own policies.

The Sack of Hacks site and its other tools are deployed separately from this
repository and from `vovchak.io`. Keep their deployment and nginx configuration
independent. Update the site's privacy and terms pages separately; they are not
served by this PDF Cleaner repository. Set Stripe's webhook destination to
`https://sackofhacks.com/pdf-cleaner/billing/webhook` rather than relying on a
redirect, and set the PDF Cleaner service's `PUBLIC_BASE_URL` to
`https://sackofhacks.com/pdf-cleaner`.

## Storage
- Session state is stored in SQLite at `instance/pdf_state.sqlite3` by default.
- Set `FLASK_SECRET_KEY` to a stable secret in production. `PAGE_STORE_PATH` can override the database path.
- Uploads are limited to 200 MB and 100 pages. At the 1-pixel-per-point preview scale, a page may contain at most 20 million pixels and a document at most 100 million pixels; larger PDFs are rejected before page rendering.
- Mixed page sizes are detected after upload. Users can align pages to the most common size or keep the original sizes; alignment preserves portrait/landscape orientation, fits and centers content without cropping.
- Payment controls remain disabled unless `PAYMENTS_ENABLED=true` and Stripe API, webhook, and HTTPS public URL settings are configured. Checkout uses a base price of €0.99 EUR per PDF. Where supported, Stripe Adaptive Pricing displays the available local currency and final amount at Checkout before the customer confirms.
- A responsive Google AdSense display unit is shown in the editor sidebar after AdSense serves it. The publisher consent message must be configured and published in AdSense; ads may not appear until site/ad-unit review and consent settings are effective.
- Unchanged pages retain their original PDF content. Edited pages are exported as JPEG images, so their text/vector content is rasterized; the editor displays this warning before editing.
- Multiple workers on one host can share the SQLite database. Multiple app instances need a shared database and storage location.

## Tests
Install development dependencies with `python -m pip install -r requirements-dev.txt`,
install Chromium for browser tests with `python -m playwright install chromium`,
then run the test suite with `python -m pytest -q`.

## One-time payments
Create and verify a Stripe account. The application creates a one-time
€0.99 EUR base-price Checkout line item for unlocking one PDF. Where supported,
Stripe Adaptive Pricing displays the available local currency and final amount
before the customer confirms. Enable Adaptive Pricing in Stripe Dashboard
separately for Test mode and Live mode. Add these server environment
variables: `PAYMENTS_ENABLED=true`, `STRIPE_SECRET_KEY`,
`STRIPE_WEBHOOK_SECRET`, and
`PUBLIC_BASE_URL` to the public editor URL, such as
`https://sackofhacks.com/pdf-cleaner`.
Register `<PUBLIC_BASE_URL>/billing/webhook` in Stripe for the
`checkout.session.completed` and `checkout.session.async_payment_succeeded`
events. Store secret values only in the VPS or deployment secret manager,
never in source control. Payment restrictions remain off until all required
settings are present.

When moving the editor to a different domain or URL prefix, update
`PUBLIC_BASE_URL` and the Stripe webhook endpoint together. For the current
deployment, use `https://sackofhacks.com/pdf-cleaner` and
`https://sackofhacks.com/pdf-cleaner/billing/webhook`. A newly created webhook
endpoint has its own signing secret; update `STRIPE_WEBHOOK_SECRET` to that
endpoint's `whsec_...` value and restart the service. Restart the service after
changing `PUBLIC_BASE_URL` as well, then start a new checkout; existing Stripe
Checkout sessions keep the return URL they were created with.

When enabled, documents above 20 pages or 25 MB, batch edits of more than 3
pages, and export quality below 70 require one-time unlocking. The document
entitlement is granted only after a verified Stripe checkout and is scoped to
the uploaded PDF and browser session.

## License
MIT