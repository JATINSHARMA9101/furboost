---
title: FurBoost
emoji: 🐾
colorFrom: green
colorTo: yellow
sdk: docker
app_port: 7860
pinned: false
---

# FurBoost · Listing review & micro-sponsor demo

FurBoost runs the LightGBM model exported by its companion Kaggle notebook on fresh listing descriptions and photo counts. It never calls PetFinder.my. No photo pixels, adoption decisions, payment data, or predicted donation outcomes are involved. The sponsor amount is chosen by the rescuer, not by the model.

## Deploy
Create a **Public** Hugging Face Space using the **Docker → Blank** template on **CPU Basic**. Upload these files and your notebook's original `furboost_bundle.zip` to the top level. Use the original archive unchanged; do not upload historical data or secrets. The report is inside the ZIP. Also upload the same files to your public GitHub source repository. Neither host needs an API key for this demo.

Run locally if desired: `pip install -r requirements.txt` then `python app.py`, and open `http://127.0.0.1:7860`. Or build with `docker build -t furboost .` and run `docker run --rm -p 7860:7860 furboost`. Both need the notebook ZIP beside the source files. The Python-only command uses a development server; the Space uses Gunicorn.

## How to try it
Use **Load example**, or enter a fictional pet, description, and photo count. Pick a verified-purpose category and tier for the mock card. **Review listing & preview card**, download the PNG, then try **Simulate sponsorship**. This creates no charge, no transfer, no public campaign page, and no persistent record. The downloaded card is labeled as a simulation. Inputs are sent to the demo server for processing; use fictional details and never enter contact, payment, or sensitive information. The app does not retain form submissions or send them to a third party.

## Model and safeguards
The service checks the v1 feature contract, checks that the bundled feature source exactly matches the vetted notebook source, checks the native LightGBM feature names and sanity-tests the model. The bundled Python is never executed. The historical label is a missing recorded adoption within 30 days (including unknown outcomes), not pet readiness or a prediction of current fundraising. The UI shows the historical output and flags only if LightGBM beats both baselines on the exported holdout AP; this is a conservative demo policy, not statistical proof of usefulness. Checklist cues are heuristic and may miss language, context or negation. Do not use the output to deny exposure, a sponsor opportunity, or an adoption.

Per-browser signed-cookie quotas (12 reviews or 6 simulations per minute), a process-wide quota (90 POSTs per minute), payload limits, an origin/form token, four server threads, bounded token lifetime, and short receipt replay protection limit abuse. Per-browser quotas are not verified identity or CAPTCHA; the process-wide quota is shared, and state resets on restart. Do not use as a real payment or payout system. A production pilot would need verified payees, payment-provider safeguards, authorization, abuse monitoring and durable reconciliation.
