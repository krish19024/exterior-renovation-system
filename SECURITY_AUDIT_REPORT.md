# SECURITY AUDIT REPORT

**Project:** Facade Planner (exterior renovation planning system)
**Audit date:** 25 December 2026
**Audit type:** Read-only source review. No fixes were made.
**State reviewed:** Branch `redesign`, including staged changes that are not committed yet

---

## 1. Executive Summary

### Project overview

Facade Planner is a web application for home owners. A user uploads a photo of a house, marks walls and other parts, tries materials, and gets areas, costs and a PDF report. Visitors start as guests without signing up and can register later. Pretrained AI models run on the server. Two optional paid AI services are switched off by default.

### Technologies

| Layer | Technology |
|---|---|
| Frontend | React 19, Vite 8, Tailwind 4, react-router 7, axios, konva, three, gsap |
| Backend | Python 3.12, FastAPI 0.168.4, Starlette 1.11.2, uvicorn 0.58.0, Pydantic 2 |
| Data | SQLAlchemy 2.1.10 with SQLite; private files on disk |
| Images, AI and PDF | Pillow, OpenCV, ONNX Runtime, reportlab |
| Optional services | OpenAI or Stability (images), Anthropic (request reading) |
| Deployment | Docker, a Hugging Face Space, GitHub Actions |

### Completion status

The audit is complete for the scope in section 3. It is a static review: nothing was attacked or executed to prove a weakness. Checks that were skipped are listed in sections 4 and 16.

### Findings by severity

| Severity | Total | Confirmed | Potential |
|---|---:|---:|---:|
| Critical | 0 | 0 | 0 |
| High | 0 | 0 | 0 |
| Medium | 4 | 3 | 1 |
| Low | 11 | 9 | 2 |
| Informational | 8 | 4 | 4 |
| **Total** | **23** | **16** | **7** |

"Confirmed" means the weakness is visible in the code or configuration. It does not mean that it was exploited.

### Overall assessment

Access control is the strongest part. Every project route goes through one ownership check, and no route was found that shows one user's data to another. No SQL injection, cross-site scripting, command execution or exposed secret was found in the inspected scope.

The main weakness is abuse protection. There are no request limits, no body size limit and no storage quota, while anyone can become a guest for free. These matter most before the application is opened to the public.

---

## 2. Overall Security Assessment

**Moderate security concerns identified**

Three confirmed Medium findings affect availability and password guessing on a public server. One potential Medium finding applies only when the server runs on Windows. Nothing Critical or High was identified. This does not mean the application is completely secure.

---

## 3. Audit Scope and Methodology

### Areas inspected

- All backend routes, authentication, sessions, request schemas, database models and startup code
- Backend services: images, AI models, assistant, planner, estimation, rendering and PDF report
- Frontend: API client, routing, session start, upload, address parameters, links and HTML output
- Dockerfiles, `.dockerignore`, `.gitignore`, the GitHub Actions workflow, `.env.example` and deployment documentation
- Python requirements, installed Python package versions and the npm lockfile
- Tracked files, staged changes and the full Git history, for secrets
- Metadata of all tracked JPG and PNG images

### Areas that do not exist in this project

No payment processing, webhooks, administrator role, GraphQL, WebSocket endpoints, OAuth login, JWT or email sending was found.

### Standards used as reference

- OWASP Top 10 (2025)
- OWASP API Security Top 10 (2023)
- OWASP Secure Coding Practices and OWASP Cheat Sheets
- MITRE CWE
- FastAPI, Starlette, SQLAlchemy, React and Docker guidance

### Methods

- **Manual review:** Requests were followed from the route to the database, file system or AI model.
- **Static analysis:** Text searches for risky functions, raw SQL, unsafe HTML, deserialisation, outbound requests and file paths. No dedicated static analyser was available.
- **Dependency review:** 238 npm packages and 58 Python packages were looked up by name and version in the public OSV database.
- **Secret scan:** Pattern search over tracked files, staged changes and every commit, with matches redacted.
- **Verification:** The installed FastAPI, Starlette and Python library code was read where a finding depended on framework behaviour. A few isolated checks of standard library and Pydantic behaviour were run without loading the application.

### Limitations

See section 16.

---

## 4. Tools and Checks Performed

| Tool or check | Available | Version | Status | Area | Result or reason |
|---|---|---|---|---|---|
| Manual code review | Yes | n/a | Performed | Backend, frontend, deployment | Main source of the findings |
| Text search (grep, ripgrep) | Yes | Not recorded | Performed | Whole repository | No unsafe HTML, `eval`, `exec`, `pickle` or subprocess use in application code |
| Git | Yes | 2.55.0 | Performed, read-only | Status, tracked files, history | Used for the baseline and the secret scan |
| Custom secret pattern scan | Yes | n/a | Performed | Tracked files, staged changes, full history | One match: a documentation placeholder. No real secret found |
| OSV database lookup | Yes | API v1 | Performed | 296 package versions | Advisories for 2 packages: Pillow and pip |
| npm lockfile review | Yes | Lockfile v3 | Performed | `frontend/package-lock.json` | 51 entries without an integrity hash (SEC-012) |
| Image metadata check | Yes | Pillow 13.0.0 | Performed | Tracked JPG and PNG images | No EXIF or GPS data |
| `npm audit` | Yes | npm 11.19.0 | Skipped | npm packages | May write cache and log files. OSV was used instead |
| Semgrep | No | n/a | Skipped | Static analysis | Not installed |
| Bandit | No | n/a | Skipped | Python static analysis | Not installed |
| CodeQL | No | n/a | Skipped | Static analysis | Not installed |
| Gitleaks | No | n/a | Skipped | Secrets | Not installed. The custom scan was used instead |
| pip-audit, Safety | No | n/a | Skipped | Python packages | Not installed. OSV was used instead |
| OSV-Scanner | No | n/a | Skipped | Packages | Not installed. The OSV API was used directly |
| Trivy, Hadolint, Checkov | No | n/a | Skipped | Containers and infrastructure | Not installed. Dockerfiles were read by hand |
| Test suite, build, linters | Yes | n/a | Skipped | Runtime behaviour | Running application code was not allowed |
| Dynamic or penetration testing | n/a | n/a | Skipped | Running application | Not allowed by the audit rules |

The OSV lookup sent only public package names and versions. No project name, source code or personal data was sent. Its results were kept outside the repository.

---

## 5. Security Findings

File paths are relative to the repository root.

### Critical

No Critical findings were identified in the inspected scope.

### High

No High findings were identified in the inspected scope.

### Medium

### [SEC-001] No rate limiting on sign-in, registration and guest creation

- **Finding ID:** SEC-001
- **Severity:** Medium
- **Verification Status:** Confirmed
- **Confidence:** High
- **Category:** Authentication
- **OWASP Mapping:** A07:2025 Authentication Failures; API2:2023 Broken Authentication
- **CWE Mapping:** CWE-307 Improper Restriction of Excessive Authentication Attempts
- **Affected File:** `backend/app/routes/auth.py`
- **Affected Lines:** 17-24, 27-39, 42-52

**Description:** The sign-in, registration and guest routes accept any number of requests. No limiter, delay, lockout or CAPTCHA exists in the application, its middleware or the deployment files.

**Security Risk:** An attacker can guess passwords without being slowed down. Each attempt also runs the scrypt password function, which costs the server memory and processor time.

**Potential Exploitation Scenario:** An attacker tries leaked email and password pairs against the sign-in route. Users who reused a password could lose their account.

**Evidence:**

```python
@router.post("/login", ...)
def login(body: Login, ...):
    user = db.scalar(select(User).filter_by(email=body.email))
    if not auth.verify_password(...):
        raise HTTPException(401, "Email or password is incorrect.")
```

**Recommended Solution:** Limit attempts per client address and per account, with growing delays. Return status 429 when a limit is reached. Read the client address only from a trusted proxy (see SEC-016).

**Verification Notes:** Routes, `main.py` and requirements were checked for a limiter. A hosting provider may add its own limits, which could not be checked.

---

### [SEC-002] Request bodies have no size limit and are read before authentication

- **Finding ID:** SEC-002
- **Severity:** Medium
- **Verification Status:** Confirmed
- **Confidence:** High
- **Category:** API
- **OWASP Mapping:** A06:2025 Insecure Design; API4:2023 Unrestricted Resource Consumption
- **CWE Mapping:** CWE-770 Allocation of Resources Without Limits; CWE-400 Uncontrolled Resource Consumption
- **Affected File:** `backend/app/main.py`, `backend/app/routes/projects.py`, `backend/app/schemas/api.py`
- **Affected Lines:** `main.py` 42-48; `projects.py` 53-54; `api.py` 51, 64, 71, 118

**Description:** The application does not set `max_body_size`, and the installed FastAPI version leaves bodies unlimited without it. FastAPI reads the whole body before it runs the sign-in check. The 15 MB photo limit is applied only after the full upload has been received. Several lists, such as outline points, also have no maximum length in the schema.

**Security Risk:** A visitor who is not signed in can fill temporary disk space with a large upload, or memory with a large JSON body.

**Potential Exploitation Scenario:** Someone sends several very large requests to a public server. The small server runs out of disk or memory and stops answering other users.

**Evidence:**

```python
app = FastAPI(title=..., version="1.0.0", ...)   # no max_body_size

limit = get_settings().max_upload_mb * 1024 * 1024
data = file.file.read(limit + 1)                 # body already received here

polygon: list[Point]                             # no max_length
```

**Recommended Solution:** Set `max_body_size` on the application, slightly above the photo limit, with a much smaller limit for JSON routes. Add maximum lengths to the listed schema fields. Set a matching limit in the reverse proxy.

**Verification Notes:** The order of reading and authentication was confirmed in the installed FastAPI `routing.py`. Outlines are limited to 400 points later, in `backend/app/utils/geometry.py:42`, after the body has been parsed. A hosting proxy may add its own limit.

---

### [SEC-003] Guests can use storage and AI processing without a quota

- **Finding ID:** SEC-003
- **Severity:** Medium
- **Verification Status:** Confirmed
- **Confidence:** High
- **Category:** API
- **OWASP Mapping:** A06:2025 Insecure Design; API4:2023 Unrestricted Resource Consumption
- **CWE Mapping:** CWE-770 Allocation of Resources Without Limits
- **Affected File:** `backend/app/routes/projects.py`, `backend/app/routes/regions.py`, `backend/app/routes/assistant.py`, `backend/app/routes/estimation.py`, `backend/app/routes/materials.py`, `backend/app/services/ai_models.py`
- **Affected Lines:** `projects.py` 34-39, 42-82, 164-170; `regions.py` 75-120; `assistant.py` 32-43, 57-78; `estimation.py` 150-178; `materials.py` 60-69, 85-91; `ai_models.py` 88, 100-101

**Description:** Anyone can create a guest account with one request. A user may then create any number of projects, photos and materials. Detection, 3D depth, rendering and PDF creation can be repeated without a limit. All AI models share one lock, so runs wait for each other. The texture preview needs no session at all and accepts many parameter combinations.

**Security Risk:** One visitor can fill the disk or keep the AI queue busy, which blocks every other user.

**Potential Exploitation Scenario:** A script opens guest sessions, uploads photos and repeatedly starts detection. Other visitors wait or see errors.

**Evidence:**

```python
_turn = threading.Lock()
...
with Model._turn:
    return self._session.run(outputs, inputs, after)
```

**Recommended Solution:** Set limits per user for projects, stored files and materials. Rate limit the expensive routes, with stricter limits for guests. Put AI work in a bounded queue that refuses new work when full.

**Verification Notes:** Limits do exist inside one project: 12 designs and 60 regions. Uploads are limited to 15 MB and 60 megapixels each. No limit was found on the number of projects, accounts or requests.

---

### [SEC-004] Windows network paths can reach the page file handler

- **Finding ID:** SEC-004
- **Severity:** Medium
- **Verification Status:** Potential
- **Confidence:** Medium
- **Category:** Configuration
- **OWASP Mapping:** A01:2025 Broken Access Control
- **CWE Mapping:** CWE-40 Path Traversal: Windows UNC Share; CWE-918 Server-Side Request Forgery
- **Affected File:** `backend/app/main.py`
- **Affected Lines:** 114-119

**Description:** The handler that serves the React app joins the requested address to a folder and calls `resolve()` before it checks that the result is inside that folder. On Windows, a path that starts with a network share replaces the folder. `resolve()` may then contact that remote computer.

**Security Risk:** A Windows server could connect to a computer chosen by an attacker and send the Windows account's sign-in response (NTLM). This affects Windows only. The documented Linux containers do not treat such paths as network shares.

**Potential Exploitation Scenario:** The application runs on a developer's Windows computer. A crafted address, possibly triggered by another website, makes it look up a remote share.

**Evidence:**

```python
file = (settings.frontend_dist / path).resolve()
if path and file.is_relative_to(settings.frontend_dist.resolve()) and file.is_file():
    return FileResponse(file)
```

**Recommended Solution:** Reject paths that contain a backslash or colon, or that start with a slash, before joining them. Another option is to serve these files through Starlette `StaticFiles`, which already rejects such paths.

**Verification Notes:** Path joining was checked with Python's `PureWindowsPath`, which makes no network connection. The network lookup itself was not executed. Normal path traversal is blocked by the `is_relative_to` check, so files outside the folder are not returned. The route exists only when the frontend has been built.

---

### Low

### [SEC-005] Paid AI services have no spending limit when enabled

- **Finding ID:** SEC-005
- **Severity:** Low
- **Verification Status:** Potential
- **Confidence:** High
- **Category:** API
- **OWASP Mapping:** A06:2025 Insecure Design; API4:2023 Unrestricted Resource Consumption
- **CWE Mapping:** CWE-770 Allocation of Resources Without Limits
- **Affected File:** `backend/app/services/llm_reader.py`, `backend/app/services/ai_redesign.py`, `backend/app/routes/projects.py`, `backend/app/routes/assistant.py`
- **Affected Lines:** `llm_reader.py` 47-61; `ai_redesign.py` 63-69, 79-88, 101-106; `projects.py` 164-170; `assistant.py` 32-43

**Description:** When the owner enables a paid image service or the Claude reader, any guest can call it repeatedly. The application has no limit per user or per day.

**Security Risk:** Visitors could use up the owner's credit.

**Potential Exploitation Scenario:** The owner adds an API key to a public server. A script requests new AI images until the account limit is reached.

**Evidence:**

```python
image_provider: str = "none"      # none | openai | stability
assistant_provider: str = "local" # local | claude
```

**Recommended Solution:** Require a registered account for paid functions, add limits per user and per day, and set a spending limit at the provider.

**Verification Notes:** Both services are off by default, so the risk is not active in the default setup. Treat this as Medium if a paid service is enabled publicly.

---

### [SEC-006] Older sessions stay valid after registration and sign-in

- **Finding ID:** SEC-006
- **Severity:** Low
- **Verification Status:** Confirmed
- **Confidence:** High
- **Category:** Authentication
- **OWASP Mapping:** A07:2025 Authentication Failures; API2:2023 Broken Authentication
- **CWE Mapping:** CWE-384 Session Fixation; CWE-613 Insufficient Session Expiration
- **Affected File:** `backend/app/routes/auth.py`, `backend/app/services/auth.py`
- **Affected Lines:** `routes/auth.py` 33-38, 49-51; `services/auth.py` 46-57

**Description:** When a guest registers, the same user record becomes the account and a new session is created. The old guest session is not deleted, so its token now opens the registered account for up to 30 days. Signing in while already signed in to an account also leaves the previous session active.

**Security Risk:** Someone who obtained the earlier guest token keeps access after the user has set a password.

**Potential Exploitation Scenario:** On a shared computer, a person records the guest cookie. The next user registers in the same browser. The recorded cookie then opens the new account.

**Evidence:**

```python
user.name, user.email, user.password_hash = ...
db.flush()
auth.start_session(db, user, response)   # the earlier session is not removed
```

**Recommended Solution:** Delete all earlier sessions of the user during registration, and delete the current session during sign-in, before starting the new one.

**Verification Notes:** `start_session` deletes only expired sessions. A guest who signs in to an existing account is not affected, because the guest record and its sessions are deleted.

---

### [SEC-007] Password hashing cost is below the current OWASP minimum

- **Finding ID:** SEC-007
- **Severity:** Low
- **Verification Status:** Confirmed
- **Confidence:** High
- **Category:** Authentication
- **OWASP Mapping:** A04:2025 Cryptographic Failures
- **CWE Mapping:** CWE-916 Use of Password Hash With Insufficient Computational Effort
- **Affected File:** `backend/app/services/auth.py`
- **Affected Lines:** 23-24

**Description:** Passwords use scrypt with a random salt, which is a sound choice. The cost settings are N=2^14, r=8, p=1. OWASP recommends N=2^17, r=8, p=1, or p=5 when N=2^14 is used.

**Security Risk:** If the database were stolen, guessing weak passwords would be cheaper than it should be.

**Potential Exploitation Scenario:** An attacker with a copy of the database tests common passwords offline.

**Evidence:**

```python
return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1)
```

**Recommended Solution:** Raise the cost to an OWASP-recommended setting. Store the settings with each hash and upgrade old hashes at the next sign-in. Add rate limiting first, because higher cost also makes each attempt more expensive for the server.

**Verification Notes:** Salts are random, and comparison uses a constant-time function.

---

### [SEC-008] The original photo is kept with its location data

- **Finding ID:** SEC-008
- **Severity:** Low
- **Verification Status:** Confirmed
- **Confidence:** High
- **Category:** Other
- **OWASP Mapping:** A06:2025 Insecure Design
- **CWE Mapping:** CWE-212 Improper Removal of Sensitive Information Before Storage; CWE-359 Exposure of Private Personal Information
- **Affected File:** `backend/app/services/images.py`, `frontend/src/components/UploadCover.jsx`, `frontend/src/pages/project/PhotoStep.jsx`
- **Affected Lines:** `images.py` 107-110; `UploadCover.jsx` 12; `PhotoStep.jsx` 62

**Description:** The working copy has its metadata removed. The original file is also saved unchanged, including any GPS position. The interface tells users that location data is removed, which is true only for the working copy.

**Security Risk:** A leak of the storage folder or a backup could reveal the exact location of users' homes. The statement to users is also inaccurate.

**Potential Exploitation Scenario:** A storage backup is exposed. The original files contain home coordinates that users believed were removed.

**Evidence:**

```python
(s.uploads_dir / original).write_bytes(data)
# Saving from pixels drops EXIF, including any GPS position of the house
working.save(s.uploads_dir / copy, quality=93)
```

**Recommended Solution:** Do not keep the original, or save it again without metadata. Remove or clean existing originals as a separate, planned step.

**Verification Notes:** `original_path` is only written and deleted. No route serves the original file.

---

### [SEC-009] Guest data is kept without an end date and accounts cannot be deleted

- **Finding ID:** SEC-009
- **Severity:** Low
- **Verification Status:** Confirmed
- **Confidence:** High
- **Category:** Database
- **OWASP Mapping:** A06:2025 Insecure Design
- **CWE Mapping:** CWE-459 Incomplete Cleanup
- **Affected File:** `backend/app/services/auth.py`, `backend/app/routes/auth.py`
- **Affected Lines:** `services/auth.py` 46-53, 67-71; `routes/auth.py` 17-62

**Description:** Expired sessions are deleted, but guest users, their projects and their photos are not. After a guest session ends, nobody can open or delete that data. Registered users can delete projects but not their account.

**Security Risk:** Private photos collect over time without a purpose, which increases the effect of any future leak.

**Potential Exploitation Scenario:** A storage leak exposes photos from visitors who used the application once, long ago.

**Evidence:**

```python
db.execute(delete(AuthSession).where(AuthSession.expires_at < _now()))
# no matching cleanup for guest users, projects or files
```

**Recommended Solution:** Delete guest data some days after its last session ends, including files. Add an account deletion function and a short privacy notice.

**Verification Notes:** Deleting a project does remove its photos, masks, renders and reports. The deployment guide says that a Hugging Face Space loses all data at each restart unless a persistent disk is attached.

---

### [SEC-010] Security response headers are missing

- **Finding ID:** SEC-010
- **Severity:** Low
- **Verification Status:** Confirmed
- **Confidence:** High
- **Category:** Configuration
- **OWASP Mapping:** A02:2025 Security Misconfiguration; API8:2023 Security Misconfiguration
- **CWE Mapping:** CWE-693 Protection Mechanism Failure; CWE-1021 Improper Restriction of Rendered UI Layers
- **Affected File:** `backend/app/main.py`, `frontend/index.html`
- **Affected Lines:** `main.py` 42-48, 110-119; `index.html` 3-10

**Description:** The application does not send Content-Security-Policy, frame restrictions, `X-Content-Type-Options`, `Referrer-Policy` or Strict-Transport-Security.

**Security Risk:** The browser's additional protection layers are not used. A future script injection mistake would have a larger effect.

**Potential Exploitation Scenario:** A later change introduces unsafe HTML output. Without a content policy, the browser runs the injected script.

**Evidence:** No middleware or response in `main.py` sets these headers, and `index.html` has no policy tag.

**Recommended Solution:** Add middleware that sets the headers. Start the content policy in report-only mode and test it. Set `frame-ancestors` to match the hosting choice. Send Strict-Transport-Security only over HTTPS.

**Verification Notes:** No script injection was found. The page refuses to run inside a frame (`frontend/src/App.jsx`), and SameSite=Lax cookies reduce the framing risk. A proxy may add headers, which could not be checked.

---

### [SEC-011] Registration reveals which email addresses have an account

- **Finding ID:** SEC-011
- **Severity:** Low
- **Verification Status:** Confirmed
- **Confidence:** High
- **Category:** Authentication
- **OWASP Mapping:** A07:2025 Authentication Failures
- **CWE Mapping:** CWE-204 Observable Response Discrepancy
- **Affected File:** `backend/app/routes/auth.py`
- **Affected Lines:** 31-32

**Description:** Registering with an existing address returns a clear message that the account exists.

**Security Risk:** Someone can test a list of addresses and use the result for password guessing or phishing. SEC-001 makes this faster.

**Potential Exploitation Scenario:** An attacker filters a leaked address list down to users of this application.

**Evidence:**

```python
raise HTTPException(409, "An account with this email already exists. Sign in instead.")
```

**Recommended Solution:** Rate limit registration first. A fully neutral answer requires email confirmation, which the project does not have yet.

**Verification Notes:** The sign-in route is protected: the message is the same, and unknown accounts take the same hashing work.

---

### [SEC-012] Many lockfile entries have no integrity hash

- **Finding ID:** SEC-012
- **Severity:** Low
- **Verification Status:** Confirmed
- **Confidence:** High
- **Category:** Dependencies
- **OWASP Mapping:** A03:2025 Software Supply Chain Failures; A08:2025 Software or Data Integrity Failures
- **CWE Mapping:** CWE-353 Missing Support for Integrity Check
- **Affected File:** `frontend/package-lock.json`
- **Affected Lines:** For example 1391-1399 (`axios`) and 2946-2952 (`react`)

**Description:** 51 of 238 entries have neither an `integrity` hash nor a `resolved` address. Of these, 45 are production packages, including `react`, `react-dom`, `react-router`, `axios` and `konva`. The lockfile marks 49 packages as production packages in total.

**Security Risk:** The versions are fixed, but the project has no recorded hash to compare these packages with. A changed package at the registry or in a mirror would not be noticed from the lockfile.

**Potential Exploitation Scenario:** A build uses a compromised package mirror. The altered package is accepted because the lockfile holds no expected hash.

**Evidence:**

```json
"node_modules/axios": {
  "version": "1.23.0",
  "license": "MIT",
  "dependencies": { ... }
}
```

**Recommended Solution:** Create the lockfile again from a clean state with the current npm version. Check that every registry package has `resolved` and `integrity`, then review the difference before committing.

**Verification Notes:** Six of the 51 entries are bundled inside another package, where a missing hash is normal. npm still checks downloads against the hash that the registry supplies, which lowers the risk. No entry points to another registry.

---

### [SEC-013] Build inputs are not pinned to exact content

- **Finding ID:** SEC-013
- **Severity:** Low
- **Verification Status:** Confirmed
- **Confidence:** High
- **Category:** Dependencies
- **OWASP Mapping:** A03:2025 Software Supply Chain Failures
- **CWE Mapping:** CWE-1357 Reliance on Insufficiently Trustworthy Component; CWE-829 Inclusion of Functionality from Untrusted Control Sphere
- **Affected File:** `Dockerfile`, `deploy/huggingface/Dockerfile`, `.github/workflows/container.yml`, `backend/requirements.txt`
- **Affected Lines:** `Dockerfile` 2, 9, 15; `deploy/huggingface/Dockerfile` 3-4, 6, 13, 19; `container.yml` 15; `requirements.txt` whole file

**Description:** Container images use tags instead of digests, and `alpine/git` has no tag. The GitHub action uses a version tag. The Hugging Face build takes whatever is on the main branch. Python requirements fix direct versions, but not indirect packages or hashes.

**Security Risk:** Two builds of the same code can contain different software. A compromised upstream image, tag or package would enter the build.

**Potential Exploitation Scenario:** An indirect Python package publishes a malicious release. The next build installs it automatically.

**Evidence:**

```dockerfile
FROM alpine/git AS source
RUN git clone --depth 1 <repository> /src
RUN pip install --no-cache-dir --user -r backend/requirements.txt
```

**Recommended Solution:** Pin images by digest and the action by commit. Build from a tag or commit. Use a complete Python lockfile with hashes. Let an update tool propose changes.

**Verification Notes:** Good controls exist: AI models are checked against fixed SHA-256 values, the workflow has read-only permission, and the container does not run as root.

---

### [SEC-014] Security events are not logged

- **Finding ID:** SEC-014
- **Severity:** Low
- **Verification Status:** Confirmed
- **Confidence:** High
- **Category:** Other
- **OWASP Mapping:** A09:2025 Security Logging and Alerting Failures
- **CWE Mapping:** CWE-778 Insufficient Logging
- **Affected File:** `backend/app/routes/auth.py`, `backend/app/main.py`
- **Affected Lines:** `routes/auth.py` 17-57; `main.py` 56

**Description:** The application logs unexpected value errors and model downloads. It does not log failed sign-ins, registrations, refused access or deletions.

**Security Risk:** Password guessing or abuse could go unnoticed and would be hard to investigate later.

**Potential Exploitation Scenario:** An account is taken over after many attempts. The owner has no application record of when it started.

**Evidence:** Outside command-line scripts, only two logging calls exist: `backend/app/main.py:56` and `backend/app/services/ai_models.py:127`.

**Recommended Solution:** Log sign-in results, registrations, limit hits and deletions with time and user ID. Never log passwords, tokens or full request bodies. Add an alert for unusual numbers of failures.

**Verification Notes:** The web server's access log shows addresses and status codes, which gives partial information.

---

### [SEC-015] The session cookie is not marked Secure by default

- **Finding ID:** SEC-015
- **Severity:** Low
- **Verification Status:** Potential
- **Confidence:** High
- **Category:** Configuration
- **OWASP Mapping:** A02:2025 Security Misconfiguration
- **CWE Mapping:** CWE-614 Sensitive Cookie in HTTPS Session Without 'Secure' Attribute
- **Affected File:** `backend/app/config.py`, `backend/.env.example`
- **Affected Lines:** `config.py` 21; `.env.example` 7

**Description:** `cookie_secure` is false unless the operator changes it. This helps local development, but a server set up without the Dockerfile could go public with the unsafe value.

**Security Risk:** The browser could send the session cookie over an unencrypted connection.

**Potential Exploitation Scenario:** The application is hosted by hand and the setting is forgotten. Someone on the same network reads the cookie from a plain HTTP request.

**Evidence:**

```python
cookie_secure: bool = False
```

**Recommended Solution:** Make the secure value the default and require an explicit setting for local HTTP. Consider the `__Host-` cookie prefix.

**Verification Notes:** Both Dockerfiles set `COOKIE_SECURE=true`, so the documented deployment is not affected. The cookie is already HttpOnly and SameSite=Lax.

---

### Informational

### [SEC-016] Proxy headers are trusted from every address

- **Finding ID:** SEC-016
- **Severity:** Informational
- **Verification Status:** Potential
- **Confidence:** High
- **Category:** Configuration
- **OWASP Mapping:** A02:2025 Security Misconfiguration
- **CWE Mapping:** CWE-348 Use of Less Trusted Source
- **Affected File:** `Dockerfile`, `deploy/huggingface/Dockerfile`
- **Affected Lines:** `Dockerfile` 22; `deploy/huggingface/Dockerfile` 26

**Description:** uvicorn accepts forwarded client addresses from any sender.

**Security Risk:** If the container can be reached directly, a client can fake its address in logs. A future rate limiter based on that address could be bypassed.

**Potential Exploitation Scenario:** After a limiter is added, an attacker sends a different fake address with each request.

**Evidence:** `--proxy-headers --forwarded-allow-ips='*'`

**Recommended Solution:** Allow only the address range of the real proxy, or make sure the container can be reached only through it.

**Verification Notes:** The application does not use the client address for any decision today.

---

### [SEC-017] Basic account protection functions are missing

- **Finding ID:** SEC-017
- **Severity:** Informational
- **Verification Status:** Confirmed
- **Confidence:** High
- **Category:** Authentication
- **OWASP Mapping:** A07:2025 Authentication Failures
- **CWE Mapping:** CWE-1390 Weak Authentication; CWE-521 Weak Password Requirements
- **Affected File:** `backend/app/routes/auth.py`, `backend/app/schemas/api.py`
- **Affected Lines:** `routes/auth.py` 17-62; `api.py` 25-28

**Description:** There is no email confirmation, password change, password reset, "sign out everywhere" or check against known leaked passwords. The only password rule is a length of 8 to 128 characters.

**Security Risk:** A user cannot respond to a stolen password or session. Someone can also register an address that is not theirs.

**Potential Exploitation Scenario:** A user suspects that their password is known to somebody else but has no way to change it.

**Evidence:** The account router offers only guest, register, login, logout and me.

**Recommended Solution:** Add password change and "sign out everywhere" first. Add email confirmation and reset when email sending is available. Refuse commonly leaked passwords.

**Verification Notes:** This is a missing function, not a flaw in the existing code. It may be acceptable for a demonstration.

---

### [SEC-018] The assistant accepts an unchecked earlier brief

- **Finding ID:** SEC-018
- **Severity:** Informational
- **Verification Status:** Confirmed
- **Confidence:** Medium
- **Category:** API
- **OWASP Mapping:** A10:2025 Mishandling of Exceptional Conditions
- **CWE Mapping:** CWE-20 Improper Input Validation; CWE-1284 Improper Validation of Specified Quantity in Input
- **Affected File:** `backend/app/services/brief.py`, `backend/app/routes/assistant.py`, `backend/app/services/assistant.py`
- **Affected Lines:** `brief.py` 39-47; `routes/assistant.py` 28; `services/assistant.py` 416

**Description:** The browser sends back the brief of the previous answer. Unlike the other request types, this model has no list length limits, no budget range and no block on infinite numbers.

**Security Risk:** An infinite budget would raise an `OverflowError` and return a server error. Long lists cost extra processing. Only the sender's own request is affected.

**Potential Exploitation Scenario:** A signed-in user sends unusual values and receives error 500 instead of a clear message.

**Evidence:**

```python
budget: float | None = Field(None, description="Upper limit in rupees")
...
budget = round(brief.budget * 100) if brief.budget is not None else None
```

**Recommended Solution:** Add a range with `allow_inf_nan=False` for the budget and maximum lengths for the lists.

**Verification Notes:** The behaviour of JSON parsing, Pydantic and `round` was checked separately; the route was not called. Prices are still calculated by the server. The design search is limited to 8 open wishes, so its work cannot grow without bound through them.

---

### [SEC-019] Some internal error text can reach the client

- **Finding ID:** SEC-019
- **Severity:** Informational
- **Verification Status:** Potential
- **Confidence:** Medium
- **Category:** API
- **OWASP Mapping:** A10:2025 Mishandling of Exceptional Conditions
- **CWE Mapping:** CWE-209 Generation of Error Message Containing Sensitive Information
- **Affected File:** `backend/app/main.py`
- **Affected Lines:** 51-57

**Description:** The handler returns the text of any plain `ValueError`. It is meant for messages written by the application, but libraries raise the same type.

**Security Risk:** An unexpected library message could show technical details.

**Potential Exploitation Scenario:** Unusual input causes a library error, and its internal text appears in the answer.

**Evidence:**

```python
if type(e) is ValueError or type(e).__module__.startswith("app."):
    return JSONResponse({"detail": str(e)}, status_code=422)
```

**Recommended Solution:** Return text only for the application's own error classes. Log everything else and answer with a general message.

**Verification Notes:** No message containing sensitive data was found.

---

### [SEC-020] API documentation is public

- **Finding ID:** SEC-020
- **Severity:** Informational
- **Verification Status:** Confirmed
- **Confidence:** High
- **Category:** Configuration
- **OWASP Mapping:** A02:2025 Security Misconfiguration; API9:2023 Improper Inventory Management
- **CWE Mapping:** CWE-200 Exposure of Sensitive Information to an Unauthorized Actor
- **Affected File:** `backend/app/main.py`
- **Affected Lines:** 1, 42-48

**Description:** The interactive documentation and the OpenAPI file are available to everyone.

**Security Risk:** They make it easier to find the routes. They do not give access to data.

**Potential Exploitation Scenario:** An attacker uses the route list to plan automated requests.

**Evidence:** `FastAPI(...)` keeps the default documentation addresses, and the module text points to `/docs`.

**Recommended Solution:** Keep them for the demonstration if they are useful. Otherwise, switch them off with a production setting.

**Verification Notes:** The source code is public as well, so hiding the documentation adds little protection.

---

### [SEC-021] Opening a link can start work or change a design

- **Finding ID:** SEC-021
- **Severity:** Informational
- **Verification Status:** Confirmed
- **Confidence:** Medium
- **Category:** Frontend
- **OWASP Mapping:** A01:2025 Broken Access Control
- **CWE Mapping:** CWE-352 Cross-Site Request Forgery
- **Affected File:** `frontend/src/pages/project/DesignStep.jsx`, `backend/app/routes/estimation.py`
- **Affected Lines:** `DesignStep.jsx` 99-107; `estimation.py` 126-135, 150-178

**Description:** The design page sends the text in the `ask` address parameter to the assistant automatically. The GET routes for the estimate and the report also save data and may render an image.

**Security Risk:** A crafted link could add a design or start processing in the project of the person who opens it.

**Potential Exploitation Scenario:** Someone who knows a project's address sends its owner a link with a prepared request.

**Evidence:**

```jsx
const request = params.get('ask')
...
ask(request)
```

**Recommended Solution:** Fill in the text and let the user press the button, or pass it through in-app navigation state. Use POST for actions that save data.

**Verification Notes:** The attacker must know the random project ID, and the change can be undone by deleting the design. SameSite=Lax blocks the cookie on cross-site POST, PUT and DELETE requests.

---

### [SEC-022] The installed Pillow version has an advisory in a function that is not used

- **Finding ID:** SEC-022
- **Severity:** Informational
- **Verification Status:** Potential
- **Confidence:** High
- **Category:** Dependencies
- **OWASP Mapping:** A03:2025 Software Supply Chain Failures
- **CWE Mapping:** CWE-190 Integer Overflow or Wraparound
- **Affected File:** `backend/requirements.txt`
- **Affected Lines:** The `pillow==13.0.0` line

**Description:** Pillow up to version 13.0.0 is affected by CVE-2026-137940 (GHSA-rr9w-vmjp-9cg9). A certain division in the `ImageMath` module can crash the process.

**Security Risk:** None was identified in the current code, because the application does not use `ImageMath`.

**Potential Exploitation Scenario:** The risk would exist only if a later change used `ImageMath` on user photos.

**Evidence:** A search of the application and all installed packages found `ImageMath` only in Pillow itself.

**Recommended Solution:** Watch for a fixed release and update then. Avoid `ImageMath` on user images until that time.

**Verification Notes:** The advisory rates it Moderate and lists no fixed version. 13.0.0 was the newest release on PyPI on the audit date.

---

### [SEC-023] The local Python environment contains an outdated pip

- **Finding ID:** SEC-023
- **Severity:** Informational
- **Verification Status:** Potential
- **Confidence:** High
- **Category:** Dependencies
- **OWASP Mapping:** A03:2025 Software Supply Chain Failures
- **CWE Mapping:** CWE-1395 Dependency on Vulnerable Third-Party Component
- **Affected File:** `backend/.venv` (local environment, not tracked by Git)
- **Affected Lines:** Not applicable

**Description:** The local environment uses pip 25.0.1, which has six known advisories. They concern installing manipulated packages.

**Security Risk:** Only a developer who installs a malicious package would be affected. The running application does not use pip.

**Potential Exploitation Scenario:** A developer installs a manipulated package, and pip writes a file outside the intended folder.

**Evidence:** Installed version 25.0.1; all six advisories are fixed in pip 26.2.0 or earlier. Section 12 lists them.

**Recommended Solution:** Update pip in the local environment.

**Verification Notes:** The pip version in the container comes from the Python base image and was not checked.

---

## 6. OWASP Top 10 Assessment

The 2025 edition was used. "No finding" means that nothing was identified in the inspected scope, not that the category is free of risk.

| Category | Status | Findings | Main files | Explanation and limitations |
|---|---|---|---|---|
| A01 Broken Access Control | Minor concerns | SEC-004, SEC-021 | `backend/app/routes/common.py`, `backend/app/main.py` | Ownership is checked centrally. No cross-user access was found by reading. Not tested at runtime. |
| A02 Security Misconfiguration | Concerns | SEC-010, SEC-015, SEC-016, SEC-020 | `backend/app/main.py`, `backend/app/config.py`, `Dockerfile` | Headers are missing. The live hosting configuration was not checked. |
| A03 Software Supply Chain Failures | Concerns | SEC-012, SEC-013, SEC-022, SEC-023 | `frontend/package-lock.json`, `Dockerfile` | No reachable vulnerable package was found. Container system packages were not scanned. |
| A04 Cryptographic Failures | Minor concern | SEC-007 | `backend/app/services/auth.py` | Random salts and hashed session tokens are used. TLS depends on the host. |
| A05 Injection | No finding | None | `backend/app/routes/`, `backend/app/services/report.py` | Database access uses ORM parameters. PDF text is escaped. React escapes output. |
| A06 Insecure Design | Concerns | SEC-002, SEC-003, SEC-005, SEC-008, SEC-009 | `backend/app/routes/projects.py`, `backend/app/services/images.py` | Quotas and data retention were not designed in. |
| A07 Authentication Failures | Concerns | SEC-001, SEC-006, SEC-011, SEC-017 | `backend/app/routes/auth.py` | Unlimited sign-in attempts are the main point. |
| A08 Software or Data Integrity Failures | Minor concern | SEC-012 | `frontend/package-lock.json`, `backend/app/services/ai_models.py` | AI models are checked by hash. No unsafe deserialisation was found in application code. |
| A09 Security Logging and Alerting Failures | Concern | SEC-014 | `backend/app/main.py` | Host-level logging and alerts were not checked. |
| A10 Mishandling of Exceptional Conditions | Minor concerns | SEC-018, SEC-019 | `backend/app/main.py`, `backend/app/services/assistant.py` | Most errors give clear, safe messages. |

---

## 7. API Security Assessment

| Area | Assessment |
|---|---|
| Authentication | Private routes require a valid session through `current_user`. |
| Authorization | All `/api/projects/{project_id}` routes depend on `owned_project`. Designs, regions and assignments are looked up inside the owned project. |
| Input validation | Most bodies refuse unknown fields and have ranges and lengths. Gaps are described in SEC-002 and SEC-018. |
| Injection | No string-built SQL. The only raw statements are two constant SQLite settings in `backend/app/database.py:22-24`. |
| Rate limiting | None (SEC-001, SEC-003, SEC-005). |
| CORS | No CORS middleware exists, so browsers do not let other websites read API answers. |
| CSRF | SameSite=Lax blocks the cookie on cross-site changes, and JSON routes require a JSON content type. See SEC-021 for GET. |
| Data exposure | Answers are built from chosen fields. Password hashes, session tokens and file system paths are not included. Photo addresses contain the generated file name as a version value. |
| Mass assignment | Not found. Body fields are fixed, and owner fields cannot be sent by the client. |
| Server-side requests | Outbound hosts are fixed in the code. No user-supplied address is fetched. SEC-004 is a possible Windows exception. |

### Endpoints without a session

| Endpoint | Assessment |
|---|---|
| `/api/health`, `/api/capabilities`, `/api/evaluation` | Public by design. No personal data. Capabilities show which AI options are active. |
| `/api/auth/guest`, `/register`, `/login`, `/logout`, `/me` | Public by design. Need rate limits. |
| `/api/materials/textures/{kind}` | Public by design. Uses processor time (SEC-003). |
| `/docs`, `/openapi.json` | Public (SEC-020). |

---

## 8. Authentication and Authorization Assessment

### Controls in place

- Passwords use scrypt with a random 16-byte salt and constant-time comparison.
- Session tokens have 32 random bytes. Only their SHA-256 hash is stored.
- Cookies are HttpOnly and SameSite=Lax, and are Secure in both container files.
- Signing out deletes the session on the server.
- Sign-in gives the same message, and does the same hashing work, for unknown addresses.
- Other users' projects return "not found", so their existence is not revealed.
- Users can edit and delete only their own materials.

### Weaknesses

- No attempt limits (SEC-001)
- Older sessions stay valid (SEC-006)
- Low hashing cost (SEC-007)
- Registration reveals accounts (SEC-011)
- Missing account functions (SEC-017)

There is no administrator role, so role escalation does not apply. Sessions end 30 days after sign-in, without a shorter limit for inactivity.

---

## 9. Database and Data Protection Assessment

| Topic | Assessment |
|---|---|
| Query safety | SQLAlchemy expressions with bound parameters. No injection path found. |
| Relationships | Foreign keys are switched on in SQLite. Deleting a user or project cascades in the database. |
| Stored personal data | Name, email, password hash, house photos, project notes and possibly photo location (SEC-008). |
| Encryption at rest | Not provided by the application. Depends on the host. |
| Retention | No automatic removal of guest data (SEC-009). |
| Credentials | `DATABASE_URL` comes from the environment. |
| Backups | None are defined in the repository. |

No database was opened or queried during this audit.

---

## 10. Frontend and File Handling Assessment

### Frontend

- No `dangerouslySetInnerHTML`, `innerHTML`, `eval` or `postMessage` use was found.
- No session data is kept in browser storage. No secret was found in the source or the local build.
- Links that open a new tab use `rel="noopener"`.
- No source maps were found in the local build.
- The `ask` parameter is shown as text, not HTML. See SEC-021 for its automatic use.

### File handling

- The server checks the actual file format and accepts only JPG and PNG.
- Pixel size is checked before the image is decoded, with a limit of 60 megapixels.
- File names are generated by the server. The user's file name is never used as a path.
- Photos, masks, renders and reports are served only through owner-checked routes.
- The report's download name allows only letters, digits and hyphens.
- Weak points are SEC-002 (body size), SEC-004 (Windows paths) and SEC-008 (original file).

Pillow is asked to recognise any format before unsupported ones are refused. Passing `formats=("JPEG", "PNG")` in `backend/app/services/images.py:26` would reduce the amount of parsing code that uploads can reach.

---

## 11. Secrets and Configuration Assessment

| Check | Result |
|---|---|
| Tracked and staged files | No real API key, token, password or private key found |
| Full Git history | One pattern match: the placeholder database address in `backend/.env.example`. It is an example, not a credential: `[REDACTED DATABASE URL]` |
| `.env` files | None present in the project folder. None were ever committed |
| Databases, uploads and reports | Never committed. Only empty placeholder files exist |
| Ignore rules | `.env`, databases and private folders are excluded from Git and Docker |
| Frontend | No keys. AI keys are used only on the server |
| Tracked images | No EXIF or GPS data |

The pattern search finds common key formats. It cannot prove that no unusual secret exists.

---

## 12. Dependency Security Analysis

### Packages with known advisories

| Package | Installed | Affected | ID | Severity | Description | Why it matters here | Solution |
|---|---|---|---|---|---|---|---|
| pillow | 13.0.0 | Up to 13.0.0 | CVE-2026-137940 | Moderate | Crash in `ImageMath` division | Function not used (SEC-022) | Update when a fix is released |
| pip | 25.0.1 | Before 25.3 | CVE-2025-8869 | Moderate | Unsafe symbolic links in archives | Local tool only (SEC-023) | Update pip to 26.2.0 or later |
| pip | 25.0.1 | Before 26.0 | CVE-2026-1703 | Low | Path traversal | Local tool only | Same update |
| pip | 25.0.1 | Before 26.1 | CVE-2026-3219 | Moderate | Mixed tar and ZIP files misread | Local tool only | Same update |
| pip | 25.0.1 | Before 26.1 | CVE-2026-6357 | Moderate | Functionality included from an untrusted source | Local tool only | Same update |
| pip | 25.0.1 | Before 26.1.2 | CVE-2026-8643 | Moderate | Scripts installed outside the target folder | Local tool only | Same update |
| pip | 25.0.1 | Before 26.2.0 | CVE-2026-13346 | Moderate | Encoded package addresses handled wrongly | Local tool only | Same update |

Severity is the rating given by the advisory database, not the rating for this project.

**npm:** OSV returned no advisory for the 238 package versions in the lockfile.

### Outdated packages

A full comparison with the newest versions was not made. An older version alone is not a vulnerability. pip is the only outdated package identified. Pillow 13.0.0 was the newest release on the audit date.

### Limits of this check

- OSV knows only published advisories.
- Indirect Python packages are not fixed, so a new build may contain other versions than the local environment.
- System packages in the container images and the software inside compiled wheels were not scanned.

---

## 13. Potential False Positives and Manual Verification

| Item | Why it needs checking | How to check |
|---|---|---|
| SEC-004 | The network lookup was not executed | Test on an isolated Windows machine and watch outgoing connections |
| SEC-001, SEC-002 | The host may already limit requests or body size | Review the hosting provider's proxy limits |
| SEC-005 | Applies only with a paid service enabled | Check the production settings |
| SEC-010 | A proxy may add headers | Inspect the headers of the published site |
| SEC-015 | Depends on the deployment method | Check the cookie on the published site |
| SEC-016 | Depends on network access to the container | Check that only the proxy can reach it |
| SEC-018 | The route was not called | Add a test with an infinite budget |
| SEC-019 | No sensitive message was found | Review logs for unexpected value errors |
| SEC-022 | Reachability may change with new code | Search for `ImageMath` before each release |

### Items reviewed and not reported as vulnerabilities

- **Limits checked before saving:** Two simultaneous requests could pass the design or region limit together. The effect is a slightly exceeded limit or a refused save. Concurrency was not tested.
- **Prompt injection:** User text can reach the optional AI services. The answers can only fill a fixed structure or change pixels inside marked regions, and prices are calculated separately.
- **Model loading in `backend/tools/convert_facade_model.py:24`:** It uses `weights_only=True`, the safer mode, and is a developer tool.
- **Placeholder in `backend/.env.example`:** It is documentation, not a credential.
- **Commit email addresses:** Git history contains author email addresses, which are visible in a public repository. The owner should decide whether this is intended.

---

## 14. Recommended Remediation Priorities

None of these steps has been carried out.

### Priority 1: Before opening the application to the public

- SEC-002: Set a request body limit
- SEC-001: Limit sign-in, registration and guest requests
- SEC-003: Add quotas and limits for expensive functions

### Priority 2: Soon

- SEC-004: Reject Windows network paths. Do this first if the server runs on Windows
- SEC-006: Remove earlier sessions at registration and sign-in
- SEC-008: Stop keeping location data in original photos
- SEC-005: Add spending limits before enabling a paid service

### Priority 3: Planned hardening

- SEC-010: Add security headers
- SEC-007: Raise the password hashing cost
- SEC-012: Rebuild the npm lockfile with integrity hashes
- SEC-014: Log security events
- SEC-015: Use the secure cookie setting by default

### Priority 4: Privacy and build process

- SEC-009: Delete old guest data and allow account deletion
- SEC-013: Pin build inputs
- SEC-011 and SEC-017: Improve account functions
- SEC-016: Restrict trusted proxy addresses

### Priority 5: Small improvements

- SEC-018, SEC-019, SEC-020, SEC-021, SEC-022 and SEC-023

---

## 15. Final Security Recommendations

1. Fix the Priority 1 findings together. They support each other and reduce most of the practical risk on a public server.
2. Keep the central ownership check, and use it for every new project route.
3. Add tests for each fix, such as body limits, attempt limits, ended sessions and removed photo metadata.
4. Run a dependency check, a secret scan and a static analyser in the GitHub workflow.
5. Check headers, cookies and limits on the published site after each deployment change.
6. Write a short privacy notice that says what is stored, for how long and how to delete it.
7. Have the running application tested in an isolated copy before it handles real customer data.

---

## 16. Audit Limitations

- The application, tests and build were not run for this audit, so no weakness was proven at runtime.
- No dedicated static analysis, secret or container scanner was installed, and installing one was not allowed.
- No live site, hosting account, proxy, database or cloud setting was inspected.
- User uploads, the local database and generated private files were not opened.
- Minified vendor code, AI model behaviour and compiled libraries were not reviewed.
- Installed package versions were taken from the local environment. A container may contain different indirect versions.
- The secret scan depends on known patterns.
- The review covers the code on the audit date. Later changes are not covered.
- This report is not a certification and does not state compliance with any standard.

---

## 17. Final Audit Conclusion

The inspected code has a sound base: central ownership checks, safe database access, careful file naming, protected session tokens and no exposed secrets found. No Critical or High vulnerability was identified in the inspected scope.

The application is not yet well protected against heavy or automated use. Request limits, body limits and quotas should be added before a public launch. The potential Windows path problem should be corrected if the server is run on Windows.

This audit made no changes to the source code. All 23 findings remain open, and the project should not be described as secured on the basis of this report.

---

## 18. Remediation Status

Added on 26 December 2026, after the audit. The sections above describe the code as it was audited and were not changed. The person who made the fixes also checked them; no independent retest was done.

| ID | Severity | Status | What changed |
|---|---|---|---|
| SEC-001 | Medium | Fixed | Attempts are limited per address and account, and guest creation per address |
| SEC-002 | Medium | Fixed | Requests are limited to 1 MB, photo uploads to 16 MB |
| SEC-003 | Medium | Fixed | Limits on projects, materials, uploads and AI work; uploads stop when the disk is nearly full |
| SEC-004 | Medium | Fixed | Network paths are refused before the file system is asked |
| SEC-005 | Low | Fixed | Daily limit per user for paid AI requests |
| SEC-006 | Low | Fixed | The old session ends at sign-in and registration |
| SEC-007 | Low | Fixed | Stronger scrypt setting; old passwords are upgraded at the next sign-in |
| SEC-008 | Low | Fixed for new photos | The original is no longer stored. Originals saved earlier were kept on purpose, to preserve existing data |
| SEC-009 | Low | Fixed | Accounts can be deleted. Containers delete unused guests after 30 days; elsewhere this is off by default |
| SEC-010 | Low | Fixed | Security headers and a content security policy |
| SEC-011 | Low | Partly fixed | Attempts are limited. Hiding whether an email is registered needs an email service |
| SEC-012 | Low | Fixed | Every package in the npm lockfile has a hash |
| SEC-013 | Low | Fixed | Base images, the GitHub action and Python packages are pinned with hashes. The Space builds the `main` branch unless a full commit id is given |
| SEC-014 | Low | Fixed | Sign-in and account events are logged without email addresses |
| SEC-015 | Low | Fixed | The cookie is marked Secure on every https request |
| SEC-016 | Informational | Fixed | Proxy headers are trusted only from private network addresses |
| SEC-017 | Informational | Partly fixed | Password change, sign-out of other devices, account deletion and a check for common passwords were added. Reset and confirmation by email need an email service |
| SEC-018 | Informational | Fixed | The earlier brief is checked like other input |
| SEC-019 | Informational | Fixed | Internal error text is no longer shown |
| SEC-020 | Informational | Fixed | API documentation is off in the containers |
| SEC-021 | Informational | Fixed | A link can no longer start work |
| SEC-022 | Informational | Reduced | No fixed Pillow version exists yet. The affected function is not used, and a lint rule now blocks it |
| SEC-023 | Informational | Fixed | pip updated to 26.3.1 |

**Result:** 20 fixed, 2 partly fixed, 1 reduced.

Tests on 26 December 2026: 194 backend tests and 18 browser steps passed. The container images were not built on this computer because Docker is not installed. The *Container* workflow on GitHub builds them after a push.
