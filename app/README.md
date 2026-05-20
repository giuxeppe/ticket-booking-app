# pwsec — Password Security Analyzer & Cracker

CPU-bound FastAPI workload used to demonstrate horizontal autoscaling
(HPA) on a self-managed Kubernetes cluster.

This README only covers **local dev** and **Docker**. Kubernetes
manifests live in `../k8s/` and are deployed in the next phase.

## Endpoints

| Method | Path             | Purpose                                  |
| ------ | ---------------- | ---------------------------------------- |
| GET    | `/`              | HTML UI (hacker-terminal theme)          |
| GET    | `/health`        | K8s liveness/readiness probe             |
| POST   | `/api/analyze`   | Password strength + entropy estimate     |
| POST   | `/api/benchmark` | bcrypt benchmark (heavy CPU)             |
| POST   | `/api/crack`     | SHA-256 dictionary attack                |
| GET    | `/metrics`       | In-pod counters (count, avg_ms, hostname)|

## Project layout

```
app/
├── main.py                       FastAPI app, all routes
├── requirements.txt              pinned deps
├── Dockerfile                    multi-stage, non-root runtime
├── .dockerignore
├── README.md                     this file
├── templates/
│   └── index.html                single-page UI
├── static/
│   ├── css/style.css             hacker-terminal theme
│   └── js/app.js                 vanilla JS client
└── dictionary/
    └── rockyou-10k.txt           ~500-entry curated placeholder
```

## Dictionary

The shipped `rockyou-10k.txt` is a **curated placeholder** of ~500 of
the most common real-world passwords. To use the full rockyou top-10k:

```bash
# from app/
curl -L -o dictionary/rockyou-10k.txt \
  https://raw.githubusercontent.com/danielmiessler/SecLists/master/Passwords/Common-Credentials/10-million-password-list-top-10000.txt
```

Any plain-text file with one password per line is fine — `main.py` loads
it once at startup.

## Environment variables

| Var         | Default | Effect                                    |
| ----------- | ------- | ----------------------------------------- |
| `LOG_LEVEL` | `INFO`  | Python log level (`DEBUG`/`INFO`/`WARN`)  |
| `HOSTNAME`  | (auto)  | Shown in `/metrics`, useful to see HPA scaling |

The number of uvicorn workers is intentionally fixed at 1 in the
Dockerfile — HPA scales by pod count, not by intra-pod parallelism.

---

## Local development (no Docker)

Requires Python 3.11+. From repo root:

```bash
cd app

# 1. virtualenv + install
python -m venv .venv
# Linux / macOS:
source .venv/bin/activate
# Windows PowerShell:
.venv\Scripts\Activate.ps1

pip install -r requirements.txt

# 2. run with auto-reload
uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

Open <http://127.0.0.1:8000> in a browser. The UI auto-loads.

### Quick API smoke tests

```bash
# health
curl http://127.0.0.1:8000/health

# strength analyzer
curl -X POST http://127.0.0.1:8000/api/analyze \
  -H 'Content-Type: application/json' \
  -d '{"password":"Tr0ub4dor&3"}'

# bcrypt benchmark — careful, this hogs CPU
curl -X POST http://127.0.0.1:8000/api/benchmark \
  -H 'Content-Type: application/json' \
  -d '{"cost":12,"iterations":10}'

# dictionary attack
curl -X POST http://127.0.0.1:8000/api/crack \
  -H 'Content-Type: application/json' \
  -d '{"password":"password"}'

# metrics
curl http://127.0.0.1:8000/metrics
```

PowerShell equivalents (Windows):

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:8000/api/analyze `
  -Method POST -ContentType 'application/json' `
  -Body '{"password":"Tr0ub4dor&3"}'
```

---

## Docker

### Build

From the `app/` directory:

```bash
docker build -t pwsec:dev .
```

Verify image size (target < 200 MB):

```bash
docker images pwsec:dev
```

### Run locally

```bash
docker run --rm -p 8000:8000 --name pwsec pwsec:dev
```

Then hit <http://127.0.0.1:8000>. To verify it's running as non-root:

```bash
docker exec pwsec id
# uid=10001(app) gid=10001(app) groups=10001(app)
```

To verify Docker healthcheck:

```bash
docker inspect --format '{{.State.Health.Status}}' pwsec
```

Stop:

```bash
docker stop pwsec
```

### Push to Docker Hub

Replace `<DOCKERHUB_USER>` with your username:

```bash
# 1. log in
docker login

# 2. tag with your account + a version
docker tag pwsec:dev <DOCKERHUB_USER>/pwsec:1.0.0
docker tag pwsec:dev <DOCKERHUB_USER>/pwsec:latest

# 3. push both tags
docker push <DOCKERHUB_USER>/pwsec:1.0.0
docker push <DOCKERHUB_USER>/pwsec:latest
```

### Multi-arch (optional but recommended for AWS)

EC2 t3.medium is amd64, so the default `docker build` from an amd64 host
is fine. If you build from an arm64 Mac, force the target arch:

```bash
docker buildx build --platform linux/amd64 \
  -t <DOCKERHUB_USER>/pwsec:1.0.0 --push .
```

## Notes for the Kubernetes phase

- `/health` is intentionally CPU-free so liveness probes don't fail
  while the pod is busy serving `/api/benchmark`.
- Single uvicorn worker per pod — HPA handles scaling.
- Logs are JSON on stdout, ready for `kubectl logs` or any aggregator.
- `/metrics` includes the hostname so you can visually confirm which
  pod handled a request as HPA scales replicas up.
