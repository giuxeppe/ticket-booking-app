# TicketWave: Kubernetes Horizontal Pod Autoscaling on AWS EC2

[![Kubernetes](https://img.shields.io/badge/Kubernetes-v1.29-326CE5?logo=kubernetes&logoColor=white)](https://kubernetes.io/)
[![FastAPI](https://img.shields.io/badge/FastAPI-v0.111-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Docker](https://img.shields.io/badge/Docker-Multi--stage-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![AWS EC2](https://img.shields.io/badge/AWS-EC2%20Self--Managed-FF9900?logo=amazonec2&logoColor=white)](https://aws.amazon.com/ec2/)
[![Locust](https://img.shields.io/badge/Locust-v2.24-00A86B?logo=locust&logoColor=white)](https://locust.io/)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)](https://www.python.org/)

> **Academic Project** &middot; Cloud Computing Course (Academic Year 2025/2026)  
> **Department of Computer Science**, Sapienza University of Rome  
> **Authors**: Giovanni Ciarravano, Francesco Fratello, Giuseppe Marchio

---

## Table of Contents

- [Overview](#overview)
- [System Architecture](#system-architecture)
  - [Cluster Infrastructure](#cluster-infrastructure)
  - [Hardware & Topology](#hardware--topology)
  - [Network & Service Ingress](#network--service-ingress)
- [Application Design & Engineering](#application-design--engineering)
  - [FastAPI Asynchronous Web Engine](#fastapi-asynchronous-web-engine)
  - [Synthetic CPU Workload Simulation](#synthetic-cpu-workload-simulation)
  - [Concurrency Model & Thread Isolation](#concurrency-model--thread-isolation)
  - [In-Memory State & Architectural Trade-offs](#in-memory-state--architectural-trade-offs)
  - [API Specification](#api-specification)
  - [Structured Observability](#structured-observability)
- [Containerization & Docker Packaging](#containerization--docker-packaging)
  - [Multi-Stage Build Pipeline](#multi-stage-build-pipeline)
  - [Security Hardening & Health Probing](#security-hardening--health-probing)
  - [Runtime Configuration Variables](#runtime-configuration-variables)
- [Infrastructure Provisioning & Cluster Bootstrap](#infrastructure-provisioning--cluster-bootstrap)
  - [Automated Node Setup (`prepare-node-v3.sh`)](#automated-node-setup-prepare-node-v3sh)
  - [Control Plane & Worker Orchestration](#control-plane--worker-orchestration)
  - [Metrics Server Integration](#metrics-server-integration)
- [Kubernetes Autoscaling Policy (HPA)](#kubernetes-autoscaling-policy-hpa)
  - [Resource Request & Limit Geometry](#resource-request--limit-geometry)
  - [Target Utilization Formula](#target-utilization-formula)
  - [Custom Scale-Up and Scale-Down Behaviors](#custom-scale-up-and-scale-down-behaviors)
- [Experimental Methodology & Benchmarking](#experimental-methodology--benchmarking)
  - [Locust Load Generator Suite](#locust-load-generator-suite)
  - [Workload Profiles & Shapes](#workload-profiles--shapes)
  - [Automated Test Execution Pipeline](#automated-test-execution-pipeline)
  - [Statistical Alignment & Data Pipeline](#statistical-alignment--data-pipeline)
- [Experimental Results & In-Depth Analysis](#experimental-results--in-depth-analysis)
  - [Comprehensive Summary Table](#comprehensive-summary-table)
  - [Experiment 1: Continuous Workload (Trapezoidal Demand)](#experiment-1-continuous-workload-trapezoidal-demand)
  - [Experiment 2: Bursty Workload (Dual Traffic Spikes)](#experiment-2-bursty-workload-dual-traffic-spikes)
  - [Experiment 3: Stress Workload (System Saturation)](#experiment-3-stress-workload-system-saturation)
  - [Cross-Experiment Comparative Metrics](#cross-experiment-comparative-metrics)
    - [Scalability: Pod Replicas vs Served Throughput](#scalability-pod-replicas-vs-served-throughput)
    - [Response Time vs Workload Intensity](#response-time-vs-workload-intensity)
    - [Normalized Resource Utilization (CPU per Pod)](#normalized-resource-utilization-cpu-per-pod)
    - [High Availability & Resilience](#high-availability--resilience)
- [Total Cost of Ownership (TCO) Analysis](#total-cost-of-ownership-tco-analysis)
  - [Self-Managed Kubernetes on EC2 vs Amazon EKS](#self-managed-kubernetes-on-ec2-vs-amazon-eks)
  - [Operational & Financial Trade-offs](#operational--financial-trade-offs)
- [How to Run & Reproduce](#how-to-run--reproduce)
  - [Local Development](#local-development)
  - [Docker Standalone](#docker-standalone)
  - [Kubernetes Cluster Deployment](#kubernetes-cluster-deployment)
  - [Running the Benchmarks & Generating Plots](#running-the-benchmarks--generating-plots)
- [Repository File Hierarchy](#repository-file-hierarchy)
- [Limitations & Future Improvements](#limitations--future-improvements)
- [Authors & License](#authors--license)

---

## Overview

**TicketWave** is an end-to-end cloud computing experimentation platform designed to empirically evaluate the performance, elasticity, latency bounds, and cost-efficiency of **Kubernetes Horizontal Pod Autoscaling (HPA)** under realistic web workloads.

Deployed on a self-managed multi-node Kubernetes cluster on **Amazon Web Services (AWS) EC2**, the platform hosts a concert ticket reservation microservice built with **FastAPI**. To overcome the limitations of trivial benchmark endpoints, TicketWave embeds synthetic, cryptographically grounded CPU workloads within the transaction path—combining multi-round `bcrypt` hashing, algorithmic QR ticket synthesis, and PDF document assembly.

<p align="center">
  <img width="955" height="545" alt="TicketWave Web Application Interface" src="https://github.com/user-attachments/assets/0347b038-c997-4584-8caf-603fa2424fa5" />
  <br>
  <em>Figure 1: TicketWave responsive web booking client displaying live seat availability, active pod identifier, and real-time checkout flow.</em>
</p>

### Key Experimental Objectives

1. **Bare-Metal Cluster Operations**: Bootstrap, configure, and operate a self-managed, production-grade Kubernetes v1.29 cluster across heterogeneous AWS EC2 instances without managed control-plane layers like EKS.
2. **Workload Realism**: Implement a CPU-bound web microservice whose resource consumption profile directly maps transaction volume to system load.
3. **Elastic Behavior Characterization**: Measure horizontal scaling dynamics under four distinct traffic profiles: baseline, gradual trapezoidal ramp (continuous), double flash crowd (bursty), and sustained overload (stress).
4. **Resilience & SLA Assurance**: Quantify median ($p_{50}$) and tail ($p_{95}, p_{99}$) latencies, HTTP error rates, and system availability while pods dynamically spawn and terminate.
5. **Economic Trade-off Evaluation**: Compare the 6-month Total Cost of Ownership (TCO) of operating self-managed Kubernetes infrastructure versus cloud-provider managed platforms (Amazon EKS).

---

## System Architecture

### Cluster Infrastructure

The experimental bed consists of four dedicated virtual machines hosted on AWS EC2 in a private subnet architecture:

```mermaid
flowchart TD
    subgraph Client Tier
        LG["EC2 t3.small\nLoad Generator (Locust)"]
    end

    subgraph AWS VPC / Security Group
        subgraph Kubernetes Control Plane
            CP["EC2 t3.medium\nControl Plane Node\nkubeadm / containerd\nK8s v1.29.x"]
        end

        subgraph Kubernetes Worker Nodes
            W1["EC2 t3.medium\nWorker Node 1\nkubelet / containerd"]
            W2["EC2 t3.medium\nWorker Node 2\nkubelet / containerd"]
        end

        subgraph Kubernetes Cluster Workloads
            SVC["Kubernetes Service\nNodePort: 30080\nPort: 80 -> Target: 8000"]
            MS["Metrics Server\nCustom Scraper"]
            HPA["Horizontal Pod Autoscaler\nTarget: 50% CPU\nMin: 1 | Max: 10"]
            
            POD1["Pod: ticketing-app-1\nRequests: 250m CPU\nLimits: 500m CPU"]
            PODN["Pod: ticketing-app-N\n(Up to 10 Replicas)"]
        end
    end

    LG -->|"HTTP Workload (req/s)\nNodePort 30080"| SVC
    SVC --> POD1
    SVC --> PODN
    
    MS -->|"Scrapes kubelet cAdvisor"| POD1
    MS -->|"Scrapes kubelet cAdvisor"| PODN
    
    HPA -->|"Queries CPU Utilization"| MS
    HPA -->|"Scales Deployment"| CP
    CP -->|"Schedules Pods"| W1
    CP -->|"Schedules Pods"| W2
```

### Hardware & Topology

| Node Role | EC2 Instance Type | vCPU | RAM (GiB) | Storage (EBS) | Primary Software Components |
|:---|:---|:---:|:---:|:---|:---|
| **Control Plane** | `t3.medium` | 2 | 4.0 | 20 GB gp3 | `kube-apiserver`, `etcd`, `kube-controller-manager`, `kube-scheduler`, `flannel CNI` |
| **Worker Node 1** | `t3.medium` | 2 | 4.0 | 20 GB gp3 | `kubelet`, `kube-proxy`, `containerd`, `ticketing-app` pods |
| **Worker Node 2** | `t3.medium` | 2 | 4.0 | 20 GB gp3 | `kubelet`, `kube-proxy`, `containerd`, `ticketing-app` pods |
| **Load Generator** | `t3.small` | 2 | 2.0 | 15 GB gp3 | `Locust v2.24`, Python virtual environment, headless test scripts |

### Network & Service Ingress

- **Overlay Pod Network**: Implemented via **Flannel CNI** (`vxlan` backend), assigning each pod a routable virtual IP address within the `10.244.0.0/16` subnet.
- **Service Mesh / Routing**: The application is exposed through a Kubernetes `NodePort` service (`port: 80`, `targetPort: 8000`, `nodePort: 30080`). Traffic arriving on port 30080 of any cluster node is distributed across healthy container endpoints using `iptables`-based round-robin packet rewriting.
- **Isolation**: The Locust load generator instance is physically separated from worker nodes to guarantee that client-side load synthesis (thread scheduling, HTTP socket pools) does not compete for CPU or memory with the target application pods.

---

## Application Design & Engineering

The core service (`ProjectCC/app/main.py`) is written in Python using the high-performance **FastAPI** web framework.

### FastAPI Asynchronous Web Engine

FastAPI operates atop Starlette and Uvicorn with an `asyncio` event loop. A critical architectural challenge in containerized environments is ensuring that heavy processing does not starve health check probes:
- Lightweight endpoints (e.g., `/health`, `/api/concerts`, `/`) are declared as `async def` coroutines, allowing hundreds of concurrent requests to execute within the single-threaded asynchronous event loop with sub-millisecond latencies.
- The transactional checkout endpoint (`/api/book`) is declared as a standard synchronous function (`def book(...)`). FastAPI automatically offloads synchronous endpoints to an internal thread pool executor (`anyio`), preventing CPU-bound computational loops from blocking incoming asynchronous I/O or Kubernetes liveness probes.

### Synthetic CPU Workload Simulation

To create a realistic, reproducible, and dynamically scalable CPU-bound bottleneck, the reservation pipeline does not execute arbitrary `sleep()` loops. Instead, it computes cryptographic algorithms:

1. **Multi-Round Bcrypt Token Hashing**:
   - Parameterized via environment variables: `PAYMENT_BCRYPT_COST` (default `12`) and `PAYMENT_HASH_ROUNDS` (default `4`).
   - Bcrypt cost factor 12 requires $2^{12} = 4096$ key expansion iterations, consuming approximately $200-300\text{ ms}$ of raw compute time on a modern cloud vCPU.
   - Executing 4 consecutive rounds burns approximately $800-1200\text{ ms}$ of unyielding CPU time per reservation.
2. **Algorithmic QR Code Generation**:
   - Generates an encrypted/structured payload (`TICKET=<uuid>;CONCERT=<id>;NAME=<name>;QTY=<n>;TX=<txid>`).
   - Dynamically compiles a PNG matrix with error correction level M and base64-encodes the image in memory.
3. **Optional PDF Ticket Synthesis (`ENABLE_PDF`)**:
   - Employs `reportlab` to construct a multi-element printable A4 PDF document incorporating vector headers, typography, and the rendered QR image, adding another $50-100\text{ ms}$ of CPU operations.

```python
def _simulate_payment_processing(payment_token: str) -> str:
    token_bytes = payment_token.encode("utf-8")
    digest = token_bytes
    for _ in range(max(1, PAYMENT_HASH_ROUNDS)):
        salt = bcrypt.gensalt(rounds=PAYMENT_BCRYPT_COST)
        digest = bcrypt.hashpw(digest[:72], salt)
    return digest.decode("utf-8", errors="ignore")[-24:]
```

### Concurrency Model & Thread Isolation

Inside each pod, the application runs under Uvicorn with **two worker processes** (`--workers 2`), corresponding to the 2-vCPU capacity of the worker EC2 instances. Each worker maintains its own thread pool, enabling true multi-core parallel execution of concurrent `/api/book` requests.

### In-Memory State & Architectural Trade-offs

- **Stateless Pod Design**: The container maintains no disk state and does not create sticky sessions.
- **Soft Consistency Model**: Seat inventory is deliberately maintained in-memory per pod with thread-safe reentrant locks (`threading.Lock()`). For this experiment, avoiding external datastores (such as Redis or Postgres) was an intentional design decision: it isolates Kubernetes pod scheduling and compute metrics from external I/O latency, network packet congestion, or database connection pool limits.

### API Specification

| Method | Endpoint | Description | Typical Latency | Response Content |
|:---|:---|:---|:---:|:---|
| `GET` | `/` | Web UI client with dynamic server-side Jinja2 template rendering | $< 5\text{ ms}$ | HTML (`text/html`) |
| `GET` | `/health` | Kubernetes readiness & liveness probe verification | $< 2\text{ ms}$ | `{"status": "ok", "pod_id": "..."}` |
| `GET` | `/api/concerts` | Real-time concert listing and available seat inventory | $< 3\text{ ms}$ | JSON concert catalog |
| `POST` | `/api/book` | Ticket booking transaction, bcrypt hashing, QR rendering | $800 - 1500\text{ ms}$ | JSON ticket confirmation + Base64 QR |
| `GET` | `/metrics` | Pod-internal operational instrumentation | $< 2\text{ ms}$ | JSON metrics snapshot |

### Structured Observability

Logs are emitted directly to `stdout` in single-line JSON format, allowing standard Kubernetes log drivers (`containerd`) to collect and stream events without local disk overhead:

```json
{"ts":"2026-10-06 09:40:12,105","level":"INFO","logger":"ticketing","msg":{"event":"booking_ok","ticket_id":"TIX-8A4F1D9B02","concert_id":"c1","quantity":2,"processing_ms":842.18,"pod_id":"ticketing-app-6c9bbf6cf7-8h7zt"}}
```

---

## Containerization & Docker Packaging

The application image is structured using a hardened, multi-stage Docker build (`ProjectCC/app/Dockerfile`).

### Multi-Stage Build Pipeline

1. **Stage 1 (`builder`)**:
   - Base image: `python:3.11-slim`
   - Installs development toolchains (`build-essential`, `libffi-dev`) required to compile native C-extensions for `bcrypt` and `Pillow`.
   - Compiles wheels into an isolated virtual environment (`/opt/venv`).
2. **Stage 2 (`runtime`)**:
   - Base image: `python:3.11-slim`
   - Discards compilers and apt caches, copying only the compiled `/opt/venv` tree.
   - Results in an optimized, minimal image footprint under **250 MB**.

### Security Hardening & Health Probing

- **Non-Root Execution**: Creates a dedicated system user and group (`app:app`, UID/GID 1000) to execute the runtime process, complying with the principle of least privilege.
- **Native Health Probes**: Incorporates a built-in container-level `HEALTHCHECK` executing a lightweight Python HTTP probe against `/health`.

```dockerfile
# Multi-stage snippet
FROM python:3.11-slim AS runtime
RUN groupadd --system app && useradd --system --gid app --home /app app
WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY --chown=app:app main.py templates static /app/
USER app
EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "2", "--no-access-log"]
```

### Runtime Configuration Variables

| Variable | Type | Default | Description |
|:---|:---:|:---:|:---|
| `PORT` | `int` | `8000` | TCP binding port for Uvicorn |
| `LOG_LEVEL` | `string` | `INFO` | Standard logging verbosity (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |
| `PAYMENT_BCRYPT_COST` | `int` | `12` | Logarithmic work factor for password hashing ($2^{\text{cost}}$ iterations) |
| `PAYMENT_HASH_ROUNDS` | `int` | `4` | Sequential hashing iterations executed per transaction |
| `ENABLE_PDF` | `bool` | `false` | Dynamically enables ReportLab PDF generation |

---

## Infrastructure Provisioning & Cluster Bootstrap

Cluster deployment is automated through an enterprise-grade shell provisioning script: `ProjectCC/scripts/prepare-node-v3.sh`.

### Automated Node Setup (`prepare-node-v3.sh`)

Every EC2 instance running Ubuntu 24.04 LTS undergoes automated baseline configuration:

1. **IPv4 Network Pinning**: Enforces `Acquire::ForceIPv4 "true"` in apt configurations, resolving routing and DNS timeouts inherent to AWS Academy / Learner Lab subnets.
2. **Swap Deactivation**: Disables virtual memory swapping (`swapoff -a` and commenting `/etc/fstab`), a mandatory requirement for `kubelet` deterministic memory guarantees.
3. **Kernel Modules & Packet Forwarding**:
   - Loads `overlay` (layered storage driver) and `br_netfilter` (bridge packet filtering).
   - Configures sysctl parameters: `net.bridge.bridge-nf-call-iptables = 1`, `net.bridge.bridge-nf-call-ip6tables = 1`, and `net.ipv4.ip_forward = 1` to enable inter-pod packet traversal.
4. **Containerd Container Runtime Engine**:
   - Generates default configurations and modifies the cgroup driver to `SystemdCgroup = true` to align containerd cgroups with systemd.
5. **Kubernetes Package Locking**:
   - Imports official Kubernetes v1.29 apt repositories.
   - Installs `kubeadm`, `kubelet`, and `kubectl`, pinning versions via `apt-mark hold` to prevent unplanned minor-version upgrades.

### Control Plane & Worker Orchestration

- **Control Plane Init**: Bootstrapped via `sudo kubeadm init --pod-network-cidr=10.244.0.0/16`.
- **Pod Network Overlay**: Deployed using the Flannel CNI manifest (`kube-flannel.yml`).
- **Worker Node Joins**: Workers attach to the control plane via tokenized TLS handshake (`kubeadm join <control-plane-ip>:6443 --token ... --discovery-token-ca-cert-hash ...`).

### Metrics Server Integration

Horizontal Pod Autoscaling depends upon real-time metrics collection. We deploy a customized `metrics-server` manifest (`ProjectCC/k8s/metrics-server.yaml`):
- Uses container argument `--kubelet-insecure-tls` to scrape worker node `cAdvisor` endpoints over TLS without requiring external enterprise PKI certificate authority verification.
- Scrapes pod CPU and memory usage statistics at 15-second intervals.

---

## Kubernetes Autoscaling Policy (HPA)

The Horizontal Pod Autoscaler (`ProjectCC/k8s/hpa.yaml`) monitors container CPU utilization and issues replica adjustments to the Deployment controller.

```yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata:
  name: ticketing-hpa
spec:
  scaleTargetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: ticketing-app
  minReplicas: 1
  maxReplicas: 10
  metrics:
    - type: Resource
      resource:
        name: cpu
        target:
          type: Utilization
          averageUtilization: 50
  behavior:
    scaleUp:
      stabilizationWindowSeconds: 0
      policies:
        - type: Pods
          value: 2
          periodSeconds: 15
    scaleDown:
      stabilizationWindowSeconds: 60
      policies:
        - type: Pods
          value: 1
          periodSeconds: 30
```

### Resource Request & Limit Geometry

Pods are scheduled with strict resource bounds in `ProjectCC/k8s/deployment.yaml`:
- **CPU Request**: `250m` ($0.25$ cores)
- **CPU Limit**: `500m` ($0.50$ cores)
- **Memory Request**: `128Mi`
- **Memory Limit**: `256Mi`

### Target Utilization Formula

The HPA calculates the desired number of replicas using the formula:

$$\text{DesiredReplicas} = \left\lceil \sum_{i=1}^{N} \frac{\text{CurrentMetric}_i}{\text{TargetMetric}} \times \text{CurrentReplicas} \right\rceil$$

With `averageUtilization: 50` against a `250m` CPU request:
- The target threshold per pod is:

$$\text{Target CPU} = 250\text{m} \times 50\% = 125\text{m}$$

Whenever average CPU consumption exceeds $125\text{m}$, the HPA schedules additional replicas.

### Custom Scale-Up and Scale-Down Behaviors

To provide operational stability and prevent the classic **autoscaler thrashing** (rapid alternating scale-up and scale-down cycles):
- **Aggressive Scale-Up (`scaleUp`)**:
  - `stabilizationWindowSeconds: 0`: Immediate trigger upon threshold breach.
  - Policy: Adds up to **2 pods every 15 seconds**, absorbing sudden traffic spikes before queues build up.
- **Conservative Scale-Down (`scaleDown`)**:
  - `stabilizationWindowSeconds: 60`: Enforces a 60-second observation window where load must remain consistently low.
  - Policy: Terminates at most **1 pod every 30 seconds**, preserving warm capacity for subsequent requests and preventing premature resource deallocation.

---

## Experimental Methodology & Benchmarking

### Locust Load Generator Suite

The benchmarking harness (`ProjectCC/scripts/locustfile.py`) simulates realistic human navigation and purchasing behaviors:
- **Task Weighting**:
  - `book_ticket()` (**Weight 10**): High-frequency POST request generating synthetic CPU load.
  - `view_concerts()` (**Weight 2**): Medium-frequency catalog queries.
  - `health_check()` (**Weight 1**): Background heartbeat checks.
- **Think Time**: Users wait between 1 and 3 seconds (`between(1, 3)`) between interactions.

### Workload Profiles & Shapes

We designed four distinct experimental workloads to test different operational regimes:

```mermaid
xychart-beta
    title "Workload Traffic Profiles (Concurrent Users over Time)"
    x-axis "Experiment Progress (%)" [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100]
    y-axis "Concurrent Users" 0 --> 70
    line "Continuous (Trapezoid)" [5, 5, 20, 40, 40, 40, 40, 25, 5, 5, 5]
    line "Bursty (Two Spikes)" [5, 40, 40, 5, 5, 40, 40, 5, 5, 5, 5]
    line "Stress (Overload)" [60, 60, 60, 60, 60, 60, 60, 60, 60, 60, 60]
```

1. **Baseline**: Constant load of 20 users for 5 minutes (300 s). Validates steady-state capacity without autoscaling events.
2. **Continuous (Trapezoidal)**: 18-minute evaluation (1080 s) modeling a gradual business rush:
   - 0–180s: Warm-up at 5 users
   - 180–360s: Linear ramp-up from 5 to 40 users (`spawn_rate: 0.2`)
   - 360–720s: Plateau at 40 concurrent users
   - 720–900s: Ramp-down from 40 to 5 users
   - 900–1080s: Cooldown at 5 users
3. **Bursty (Dual Spike)**: 15-minute evaluation (900 s) modeling sudden flash sales:
   - 0–120s: Baseline at 5 users
   - 120–300s: Violent spike to 40 users (`spawn_rate: 5`)
   - 300–420s: Rapid drop to 5 users
   - 420–600s: Second sudden spike to 40 users
   - 600–900s: Return to baseline and stabilization
4. **Stress (Saturation)**: 10-minute evaluation (600 s) with 60 constant concurrent users, purposely exceeding the 10-pod cluster ceiling to observe saturation behavior and failure modes.

### Automated Test Execution Pipeline

Every test is orchestrated via automated shell scripts:
- `run-experiment.sh`: Launches headless Locust with full CSV history logging (`--csv-full-history`).
- `collect-metrics.sh`: Concurrently polls the Kubernetes cluster every 15 seconds, recording active pod count, HPA status, and aggregated CPU millicores via `kubectl top`.
- `reset-inventory.sh`: Restores single-replica baseline state between runs, issuing `kubectl rollout restart` and blocking until CPU drops below 30%.

### Statistical Alignment & Data Pipeline

To guarantee statistical significance, **every primary experiment was executed 5 times ($N=5$ runs)**.  
The data analysis pipeline (`ProjectCC/experiments/scripts/generate_report_plots.py`):
1. Ingests all 15 raw server-side metric CSVs and 15 client-side Locust history CSVs.
2. Interpolates runs onto unified temporal grids ($\Delta t = 15\text{s}$ for cluster metrics, $\Delta t = 5\text{s}$ for client requests).
3. Computes the **arithmetic mean ($\mu$) and standard deviation ($\sigma$) band** across all 5 runs for every metric.

---

## Experimental Results & In-Depth Analysis

### Comprehensive Summary Table

The aggregate results across all 5 repeated runs of each primary workload profile are summarized below:

| Experiment Profile | Pod Range | Max Cluster CPU | Avg Throughput | Peak Throughput | Avg Latency $p_{50}$ | Avg Latency $p_{95}$ | Max Latency $p_{95}$ | Error Rate | System Availability |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **Continuous** | $1 \to 10$ | $1516\text{ m}$ | $8.54\text{ req/s}$ | $17.14\text{ req/s}$ | $162.9\text{ ms}$ | $911.3\text{ ms}$ | $2260.0\text{ ms}$ | $0.000\%$ | **100.00%** |
| **Bursty** | $1 \to 10$ | $2047\text{ m}$ | $7.15\text{ req/s}$ | $17.90\text{ req/s}$ | $327.6\text{ ms}$ | $1291.6\text{ ms}$ | $5000.0\text{ ms}$ | $0.010\%$ | **99.99%** |
| **Stress** | $1 \to 10$ | $1693\text{ m}$ | $14.25\text{ req/s}$ | $17.64\text{ req/s}$ | $1994.0\text{ ms}$ | $6312.9\text{ ms}$ | $16200.0\text{ ms}$ | $0.349\%$ | **99.65%** |

---

### Experiment 1: Continuous Workload (Trapezoidal Demand)

The Continuous profile evaluated the complete end-to-end lifecycle of horizontal scaling: idle baseline, smooth scale-out, steady-state plateau, and conservative scale-in.

<p align="center">
  <img src="ProjectCC/experiments/output/09_panel_continuous.png" alt="Continuous Workload 4-in-1 Panel" width="100%" />
  <br>
  <em>Figure 2: Comprehensive 4-panel dashboard for the Continuous Workload (mean ± standard deviation across 5 runs).</em>
</p>

#### Multi-Angle Detailed Breakdown

<p align="center">
  <img src="ProjectCC/experiments/output/01_resources_vs_workload_continuous.png" alt="Resources vs Workload - Continuous" width="48%" />
  <img src="ProjectCC/experiments/output/02_cpu_hpa_continuous.png" alt="CPU and HPA - Continuous" width="48%" />
</p>
<p align="center">
  <img src="ProjectCC/experiments/output/03_latency_continuous.png" alt="Latency Percentiles - Continuous" width="48%" />
  <img src="ProjectCC/experiments/output/04_throughput_continuous.png" alt="Throughput - Continuous" width="48%" />
  <br>
  <em>Figure 3: Detailed timeseries for Continuous Workload: (top-left) Pods vs Concurrent Users; (top-right) Total CPU and HPA utilization; (bottom-left) Response time percentiles; (bottom-right) Served throughput.</em>
</p>

#### Key Takeaways:
1. **Dynamic Tracking**: As users increase from 5 to 40 between $t=180\text{s}$ and $t=360\text{s}$, average cluster CPU quickly breaches the 50% target. The HPA responds by stepping pod count from 1 to 10 in steps of +2 pods every 15 seconds.
2. **Latency Stability**: During the scale-out phase, median latency ($p_{50}$) remains exceptionally controlled at approximately $162.9\text{ ms}$, while tail latency ($p_{95}$) peaks temporarily at $2260\text{ ms}$ during pod cold-start before settling to under $900\text{ ms}$.
3. **Graceful Scale-In**: When the load ramps down at $t=720\text{s}$, the 60-second stabilization window prevents immediate termination. The cluster slowly decommissions pods one by one, avoiding flapping and achieving **100% availability with 0 errors**.

---

### Experiment 2: Bursty Workload (Dual Traffic Spikes)

The Bursty profile tests the HPA's ability to cope with abrupt flash crowds and evaluates the benefit of warm capacity hysteresis.

<p align="center">
  <img src="ProjectCC/experiments/output/09_panel_bursty.png" alt="Bursty Workload 4-in-1 Panel" width="100%" />
  <br>
  <em>Figure 4: Comprehensive 4-panel dashboard for the Bursty Workload (mean ± standard deviation across 5 runs).</em>
</p>

#### Multi-Angle Detailed Breakdown

<p align="center">
  <img src="ProjectCC/experiments/output/01_resources_vs_workload_bursty.png" alt="Resources vs Workload - Bursty" width="48%" />
  <img src="ProjectCC/experiments/output/02_cpu_hpa_bursty.png" alt="CPU and HPA - Bursty" width="48%" />
</p>
<p align="center">
  <img src="ProjectCC/experiments/output/03_latency_bursty.png" alt="Latency Percentiles - Bursty" width="48%" />
  <img src="ProjectCC/experiments/output/04_throughput_bursty.png" alt="Throughput - Bursty" width="48%" />
  <br>
  <em>Figure 5: Detailed timeseries for Bursty Workload: (top-left) Pods vs Concurrent Users; (top-right) Total CPU and HPA utilization; (bottom-left) Response time percentiles; (bottom-right) Served throughput.</em>
</p>

#### Key Takeaways:
1. **Warm Capacity Advantage**: Between the first spike ($t=120-300\text{s}$) and the second spike ($t=420-600\text{s}$), the scale-down stabilization window prevents the cluster from returning to 1 replica. The pod count only drops to ~5 pods.
2. **Second-Spike Absorption**: When the second 40-user burst arrives, the presence of warm, ready pods allows the cluster to absorb the load with significantly less latency perturbation than during the first cold burst.
3. **Peak CPU Utilization**: Total cluster CPU reaches an experimental peak of $2047\text{ m}$ (equivalent to over 2 fully utilized physical cores), maintaining an outstanding **99.99% availability**.

---

### Experiment 3: Stress Workload (System Saturation)

The Stress experiment subjects the application to 60 concurrent users—far exceeding the configured cluster ceiling of 10 pods.

<p align="center">
  <img src="ProjectCC/experiments/output/09_panel_stress.png" alt="Stress Workload 4-in-1 Panel" width="100%" />
  <br>
  <em>Figure 6: Comprehensive 4-panel dashboard for the Stress Workload (mean ± standard deviation across 5 runs).</em>
</p>

#### Multi-Angle Detailed Breakdown

<p align="center">
  <img src="ProjectCC/experiments/output/01_resources_vs_workload_stress.png" alt="Resources vs Workload - Stress" width="48%" />
  <img src="ProjectCC/experiments/output/02_cpu_hpa_stress.png" alt="CPU and HPA - Stress" width="48%" />
</p>
<p align="center">
  <img src="ProjectCC/experiments/output/03_latency_stress.png" alt="Latency Percentiles - Stress" width="48%" />
  <img src="ProjectCC/experiments/output/04_throughput_stress.png" alt="Throughput - Stress" width="48%" />
  <br>
  <em>Figure 7: Detailed timeseries for Stress Workload: (top-left) Pods vs Concurrent Users; (top-right) Total CPU and HPA utilization; (bottom-left) Response time percentiles; (bottom-right) Served throughput.</em>
</p>

#### Key Takeaways:
1. **Ceiling Saturation**: The autoscaler immediately hits the maximum cap of 10 replicas and cannot scale further.
2. **Throughput Ceiling**: Throughput plateaus at $17.64\text{ req/s}$ ($14.25\text{ req/s}$ average). This confirms that the 10-pod limit fully saturates the worker nodes' available vCPU budget.
3. **Latency Degradation**: As incoming requests exceed processing capacity, thread pools saturate, causing queue buildup. Tail latency ($p_{95}$) rises sharply to an average of $6312.9\text{ ms}$, with instantaneous spikes reaching $16.2\text{ s}$.
4. **Resilience**: Despite severe queuing, the system demonstrates high resilience: error rates remain at only $0.349\%$, achieving **99.65% availability** without pod crashes or cascading node failures.

---

### Cross-Experiment Comparative Metrics

To synthesize the experimental findings, all three regimes were evaluated side-by-side using four cross-cutting analyses.

#### Scalability: Pod Replicas vs Served Throughput

<p align="center">
  <img src="ProjectCC/experiments/output/05_scalability_pods_vs_throughput.png" alt="Scalability: Pods vs Throughput" width="70%" />
  <br>
  <em>Figure 8: Number of active pods as a function of served throughput across all experiments.</em>
</p>

The scatter distribution shows clear linear scaling across the Continuous and Bursty workloads: each additional pod provides approximately $1.5 - 1.8\text{ req/s}$ of CPU-intensive booking capacity. In the Stress regime, the cluster clusters tightly at the 10-pod boundary across varying throughputs, identifying the hardware saturation threshold.

#### Response Time vs Workload Intensity

<p align="center">
  <img src="ProjectCC/experiments/output/06_latency_vs_workload.png" alt="Latency vs Workload Intensity" width="70%" />
  <br>
  <em>Figure 9: Tail latency (p95) as a function of concurrent users.</em>
</p>

The knee in the performance curve appears between 40 and 45 concurrent users:
- From 1 to 40 users, $p_{95}$ latency remains flat ($< 1200\text{ ms}$) thanks to proactive HPA scale-out.
- Beyond 45 users (Stress regime), the lack of additional pods leads to queue growth, causing exponential latency degradation.

#### Normalized Resource Utilization (CPU per Pod)

<p align="center">
  <img src="ProjectCC/experiments/output/07_cpu_per_pod.png" alt="Normalized CPU per Pod" width="70%" />
  <br>
  <em>Figure 10: Normalized CPU utilization per pod over time against the 250m request baseline.</em>
</p>

The HPA's target of 50% utilization ($125\text{m}$) keeps the per-pod CPU usage well below the $250\text{m}$ request and far below the $500\text{m}$ limit during elastic regimes, leaving sufficient headroom for sudden request spikes. Under Stress, per-pod consumption approaches the $250\text{m}$ allocation ceiling.

#### High Availability & Resilience

<p align="center">
  <img src="ProjectCC/experiments/output/08_availability.png" alt="Availability over Time" width="70%" />
  <br>
  <em>Figure 11: Real-time system availability ($1 - \text{error rate}$) across all experimental runs.</em>
</p>

System availability remained consistently above **99.6%** across all workloads and runs. Even during the extreme Stress tests with 60 users, transient connection resets or timeouts were limited to a tiny fraction of total requests.

---

## Total Cost of Ownership (TCO) Analysis

A critical question when architecting cloud solutions is whether to deploy self-managed Kubernetes on vanilla EC2 instances or adopt managed orchestrators like Amazon Elastic Kubernetes Service (EKS).

### Self-Managed Kubernetes on EC2 vs Amazon EKS

The 6-month projected operational cost comparison based on the experimental infrastructure sizing:

| Cost Component | Self-Managed on AWS EC2 | Managed Amazon EKS | Notes |
|:---|:---:|:---:|:---|
| **Control Plane Fee** | **$0.00** | **$438.00** | EKS charges $0.10/hour per cluster ($\approx \$73/\text{month}$) |
| **Control Plane Compute** | **$225.50** | Included in fee | 1x `t3.medium` on-demand instance ($0.0416/hr) |
| **Worker Nodes Compute** | **$451.00** | **$451.00** | 2x `t3.medium` on-demand instances |
| **Locust Load Generator** | **$112.75** | **$112.75** | 1x `t3.small` instance ($0.0208/hr) |
| **EBS Storage (gp3)** | **$36.00** | **$28.80** | 75 GB total (self-managed) vs 60 GB total (EKS) |
| **Network & Inter-AZ Egress** | $\approx \$10.00$ | $\approx \$10.00$ | Container registry pulls & Locust telemetry |
| **Total 6-Month Projected Cost** | **USD ~585** | **USD ~832** | **Self-managed setup is ~30% cheaper** |

### Operational & Financial Trade-offs

```mermaid
flowchart LR
    subgraph Self-Managed EC2 ["Self-Managed EC2 (~$585)"]
        direction TB
        C1["Lower cloud bill (-30%)"]
        C2["No cluster hourly fee"]
        C3["Full control over OS & kubeadm"]
        D1["Manual control-plane upgrades"]
        D2["Manual etcd backups & HA setup"]
        D3["Self-managed OS kernel patching"]
    end

    subgraph Amazon EKS ["Amazon EKS (~$832)"]
        direction TB
        E1["Automated control-plane HA"]
        E2["Zero-downtime managed upgrades"]
        E3["Native IAM & VPC CNI integration"]
        F1["Higher fixed cost (+$73/month)"]
        F2["Managed node group constraints"]
    end
```

**Conclusion**: For research, laboratory, and non-critical workloads, self-managed Kubernetes provides significant cost savings (~30%). For enterprise production deployments, the managed control plane, automated multi-AZ etcd replication, and zero-downtime upgrades of Amazon EKS justify the additional cost.

---

## How to Run & Reproduce

### Local Development

Prerequisites: Python 3.11+, pip, virtualenv.

```bash
# Clone the repository
git clone https://github.com/gioviciarra/ticketing-app.git
cd ticket-booking-app-main/ProjectCC/app

# Initialize virtual environment
python3 -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Run development server
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```
Navigate to `http://localhost:8000`.

### Docker Standalone

```bash
# Build the multi-stage image
docker build -t ticketwave:local ProjectCC/app

# Run the container
docker run --rm -p 8000:8000 \
  -e PAYMENT_HASH_ROUNDS=4 \
  -e PAYMENT_BCRYPT_COST=12 \
  -e ENABLE_PDF=false \
  ticketwave:local
```

### Kubernetes Cluster Deployment

Ensure your `kubectl` context points to your Kubernetes cluster:

```bash
# 1. Deploy Metrics Server
kubectl apply -f ProjectCC/k8s/metrics-server.yaml

# 2. Deploy Application & NodePort Service
kubectl apply -f ProjectCC/k8s/deployment.yaml
kubectl apply -f ProjectCC/k8s/service.yaml

# 3. Deploy Horizontal Pod Autoscaler
kubectl apply -f ProjectCC/k8s/hpa.yaml

# 4. Verify deployment and autoscaler status
kubectl get pods -l app=ticketing -o wide
kubectl get service ticketing-service
kubectl get hpa ticketing-hpa
kubectl top pods -l app=ticketing
```

The application is reachable at: `http://<NODE_PUBLIC_IP>:30080`.

### Running the Benchmarks & Generating Plots

On the load generator node (where Locust is installed):

```bash
# Example: Run the continuous workload experiment
./ProjectCC/scripts/run-experiment.sh continuous continuous_run1 1080 http://<NODE_PUBLIC_IP>:30080

# Concurrently collect server-side metrics on the control-plane node:
./ProjectCC/scripts/collect-metrics.sh continuous_run1 1080

# Clean up and reset between test runs:
./ProjectCC/scripts/reset-inventory.sh

# Generate all report charts and summary tables:
python3 ProjectCC/experiments/scripts/generate_report_plots.py
```

All output PNG and PDF figures will be placed in `ProjectCC/experiments/output/`.

---

## Repository File Hierarchy

```text
.
├── ProjectCC/
│   ├── app/                              # Core FastAPI Microservice
│   │   ├── static/                       # UI styling & frontend logic
│   │   │   ├── app.js                    # Modal interaction & booking client
│   │   │   └── style.css                 # Responsive stylesheet
│   │   ├── templates/                    # Jinja2 presentation templates
│   │   │   ├── base.html                 # Base HTML layout & pod banner
│   │   │   └── index.html                # Concert listing & booking modal
│   │   ├── .dockerignore                 # Docker build ignore rules
│   │   ├── Dockerfile                    # Multi-stage production container build
│   │   ├── main.py                       # FastAPI application & CPU workload simulation
│   │   └── requirements.txt              # Pinned Python package dependencies
│   │
│   ├── k8s/                              # Kubernetes Resource Manifests
│   │   ├── deployment.yaml               # 1-replica base deployment with probes & limits
│   │   ├── hpa.yaml                      # HPA policy (50% CPU, 1-10 replicas, custom behaviors)
│   │   ├── metrics-server.yaml           # Metrics Server with insecure TLS flag
│   │   └── service.yaml                  # NodePort service definition (port 30080)
│   │
│   ├── scripts/                          # Operational & Test Harness Scripts
│   │   ├── collect-metrics.sh            # Periodic cluster metrics logger (15s polling)
│   │   ├── locustfile.py                 # Locust test suite with 4 custom LoadTestShapes
│   │   ├── prepare-node-v3.sh            # Full Ubuntu 24.04 k8s node bootstrap script
│   │   ├── reset-inventory.sh            # Safe cluster stabilization script between runs
│   │   └── run-experiment.sh             # Headless Locust execution runner
│   │
│   └── experiments/                      # Data, Evaluation & Visualization Engine
│       ├── data/                         # Raw metrics & logs from repeated runs
│       │   ├── baseline_run[1-3]/        # Baseline runs data
│       │   ├── bursty_run[1-5]/          # 5 repetitions of Bursty workload
│       │   ├── continuous_run[1-5]/      # 5 repetitions of Continuous workload
│       │   └── stress_run[1-5]/          # 5 repetitions of Stress workload
│       ├── output/                       # Generated publication plots & summaries
│       │   ├── 01_resources_vs_workload_*.png / .pdf
│       │   ├── 02_cpu_hpa_*.png / .pdf
│       │   ├── 03_latency_*.png / .pdf
│       │   ├── 04_throughput_*.png / .pdf
│       │   ├── 05_scalability_pods_vs_throughput.png / .pdf
│       │   ├── 06_latency_vs_workload.png / .pdf
│       │   ├── 07_cpu_per_pod.png / .pdf
│       │   ├── 08_availability.png / .pdf
│       │   ├── 09_panel_*.png / .pdf     # 4-in-1 consolidated dashboards
│       │   └── summary_table.csv         # Consolidated statistical metrics
│       └── scripts/                      # Plotting and analysis utilities
│           ├── generate_report_plots.py  # Multi-run aggregation & matplotlib generator
│           └── preview_run.py            # Single-run rapid inspection script
│
├── README.md                             # Original project overview
└── README_DETAILED.md                    # Comprehensive scientific & technical documentation
```

---

## Limitations & Future Improvements

1. **Distributed State Store**: In-memory seat management isolates compute metrics for autoscaling analysis, but a production deployment would require an external state layer (e.g., Redis cluster or PostgreSQL with row locking) to guarantee global inventory consistency across replicas.
2. **Cluster Autoscaler / Karpenter**: The current deployment autoscales pods horizontally up to 10 replicas on a fixed 2-worker EC2 topology. Adding **AWS Karpenter** or the **Kubernetes Cluster Autoscaler** would enable end-to-end elasticity at both the pod and virtual machine instance levels.
3. **Advanced Ingress & TLS**: Replacing the NodePort service with an **AWS Application Load Balancer (ALB) Ingress Controller** and TLS termination would provide production-grade ingress routing.
4. **Custom Prometheus Metrics**: Extending the HPA configuration to autoscale on custom application metrics (e.g., HTTP request latency or in-flight connection queue depth) alongside CPU utilization.

---

## Authors & Academic Context

This project was developed for the **Cloud Computing** course (Academic Year 2025/2026) at the **Department of Computer Science**, **Sapienza University of Rome**.

- **Giovanni Ciarravano**
- **Francesco Fratello**
- **Giuseppe Marchio**

---
*Built with Python, FastAPI, Docker, and Kubernetes.*
