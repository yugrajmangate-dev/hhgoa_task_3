# EtherFace: Face Search and Blockchain Verification

EtherFace is an end-to-end verification pipeline built for HH Goa 2026 Task 3:

```text
Face scan -> face detection/encoding -> live Google Lens search
          -> select a matching web/social post -> SHA-256 fingerprint
          -> blockchain transaction -> read-back integrity verification
```

The main pipeline is available in the authenticated admin console under
**Verification pipeline**. Member enrollment and audit dashboards are supplementary.

## How the pipeline works

1. **Face detection:** the backend validates that the uploaded image contains exactly
   one face. It uses `face_recognition`/dlib when available and supports MediaPipe as
   a demonstration fallback.
2. **Genuine web search:** EtherFace crops the detected face, compresses it below the
   provider limit, uploads it to SerpAPI's Image API, and performs a fresh Google Lens
   visual-match search. Results come from Google Lens at runtime, not the seed manifest.
   Social platforms are ranked first.
3. **Content fingerprint:** the selected result's title, source URL, image URL,
   provider, and match metadata are serialized canonically and hashed with SHA-256.
4. **Blockchain anchor:** the 32-byte hash is submitted to `ContentRegistry.sol`.
5. **Re-verification:** EtherFace recomputes the metadata hash, reads the contract,
   and reports `verified` only when both records match.

Only the hash and an internal metadata URI are placed on-chain. Face encodings and
image bytes are never written to the blockchain.

## Technology

- Frontend: React, TypeScript, Vite
- API: FastAPI, SQLAlchemy, SQLite
- Face processing: dlib/face-recognition or MediaPipe
- Live search: Google Lens through SerpAPI Image API
- Blockchain: Solidity contract on a local Hardhat network
- Integrity fingerprint: SHA-256

## Prerequisites

- Docker Desktop with Compose v2
- A SerpAPI account and API key: <https://serpapi.com/manage-api-key>
- A public image of a consenting person that also appears in a web/social post

Do not search for private individuals or use biometric images without consent.

## Quick start with Docker

Choose an admin password. This command asks for it and prints its hash:

```powershell
docker compose build
docker compose run --rm --no-deps --entrypoint python backend -m app.auth_service
```

Create `.env` in the repository root. Keep the single quotes, because the hash contains `$`:

```dotenv
SERPAPI_API_KEY=your_serpapi_key
FACE_BACKEND=auto
ADMIN_PASSWORD_HASH='paste the hash here'
```

Then run:

```powershell
docker compose up --build -d
docker compose ps
```

Docker starts a local Hardhat chain, deploys the contract, starts the API, and serves
the frontend. Open <http://localhost:5173/admin> and sign in
as `admin@faceverify.local` with your password. Without `ADMIN_PASSWORD_HASH`, admin sign-in
stays closed.

Select **Verification pipeline** in the sidebar.

Useful commands:

```powershell
docker compose logs -f
docker compose restart
docker compose down
```

`docker compose down` preserves SQLite data. Add `-v` only when intentionally
removing all local records.

## Manual setup

Use Python 3.11 and Node.js 22.13 or newer.

### 1. Start and deploy the blockchain

```powershell
cd chain
npm.cmd install
npm.cmd run node
```

In another terminal:

```powershell
cd chain
npm.cmd run deploy
```

Deployment writes `backend/chain/deployed_address.json`, which the API reads.

### 2. Start the API

```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:SERPAPI_API_KEY = "your_serpapi_key"
$env:FACE_BACKEND = "mediapipe"
# Prints the hash of the admin password you type
.\.venv\Scripts\python.exe -m app.auth_service
$env:ADMIN_PASSWORD_HASH = 'paste the hash here'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Use `requirements-dlib.txt` instead when dlib is available.

### 3. Start the frontend

```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

Open <http://localhost:5173/admin>. API docs are at <http://localhost:8000/docs>.

## Pipeline API

All pipeline endpoints require an admin bearer token.

- `POST /api/admin/pipeline/search`: detects one face, performs a live Lens search,
  and stores returned metadata.
- `POST /api/admin/pipeline/{discovery_id}/anchor`: hashes and submits the selected
  discovery to the deployed contract.
- `GET /api/admin/pipeline/{discovery_id}/verify`: recomputes the hash and compares
  it with the contract record.

## Smart contract

[`chain/contracts/ContentRegistry.sol`](chain/contracts/ContentRegistry.sol) maps a
`bytes32` content hash to the submitting address, block timestamp, and metadata URI.
A hash can be registered only once. The default network is a local Hardhat simulated
blockchain, which is permitted by the task brief.

The contract can be deployed to Polygon Amoy with `npm run deploy:amoy` after
configuring `AMOY_RPC_URL` and `PRIVATE_KEY`.

## Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q

cd ..\chain
npm.cmd install
npm.cmd test

cd ..\frontend
npm.cmd install
npm.cmd run lint
npm.cmd run build
```

The automated search test mocks only the external network boundary while testing face
validation, result persistence, and hashing. For submission, demonstrate one real
search with a configured SerpAPI key. Set `RUN_CHAIN_TESTS=1` to enable the optional
live-chain backend test while Hardhat is running.

## Known limitations

- Reverse-image results depend on Google Lens coverage and the selected source image.
- The search provider receives a temporary cropped face image. SerpAPI image IDs
  expire after ten minutes, but this is still external biometric processing.
- MediaPipe mode is less accurate than a production face-recognition model.
- There is no liveness detection; a photograph can spoof the face input.
- The local Hardhat ledger resets when its container is recreated.
- Social platforms may restrict or remove posts, so source links can disappear.
- Production use requires explicit consent, retention controls, encryption, rate
  limiting, and applicable privacy-law review.

## Submission recording checklist

Record one continuous, unedited run:

1. Briefly show this README and the pipeline description.
2. Show `docker compose ps` with frontend, backend, and Hardhat healthy.
3. Open the admin portal and sign in.
4. Open **Verification pipeline**.
5. Upload or capture a face and click **Detect face and search web**.
6. Show the face provider and live Google Lens result count.
7. Open the selected source link to prove it is a real web/social post.
8. Return to EtherFace and show the selected result's SHA-256 fingerprint.
9. Click **Anchor selected result** and show transaction hash, contract, and block.
10. Click **Read chain and verify** and hold the **Integrity verified** result.
11. Optionally show the transaction in the Hardhat terminal and the API docs.

Before submitting, test the recording link in an incognito window and ensure your
GitHub repository is public or shared with reviewers.
