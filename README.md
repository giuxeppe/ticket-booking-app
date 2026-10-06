# TicketWave: Kubernetes Horizontal Pod Autoscaling on AWS EC2

[![Kubernetes](https://img.shields.io/badge/Kubernetes-v1.29-326CE5?logo=kubernetes&logoColor=white)](https://kubernetes.io/)
[![FastAPI](https://img.shields.io/badge/FastAPI-v0.111-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Docker](https://img.shields.io/badge/Docker-Multi--stage-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![AWS EC2](https://img.shields.io/badge/AWS-EC2%20Self--Managed-FF9900?logo=amazonec2&logoColor=white)](https://aws.amazon.com/ec2/)
[![Locust](https://img.shields.io/badge/Locust-v2.24-00A86B?logo=locust&logoColor=white)](https://locust.io/)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)](https://www.python.org/)

**TicketWave** is a stateless concert ticket booking microservice deployed on a self-managed, multi-node **Kubernetes (v1.29)** cluster on **AWS EC2**, built to empirically evaluate **Horizontal Pod Autoscaling (HPA)** under realistic CPU-bound web traffic.

The booking endpoint deliberately performs cryptographic token hashing (`bcrypt`) and dynamic QR-code generation, translating user checkouts into measurable CPU pressure for the autoscaler.

<p align="center">
  <img width="920" alt="TicketWave Web UI" src="https://github.com/user-attachments/assets/0347b038-c997-4584-8caf-603fa2424fa5" />
</p>

---

## Architecture & Cluster Setup

The testbed uses four dedicated AWS EC2 instances across a private subnet:

- **1 Control Plane (`t3.medium`)**: Bootstrapped with `kubeadm`, running `containerd` and Flannel CNI (`10.244.0.0/16`).
- **2 Worker Nodes (`t3.medium`)**: Hosting application pods and `metrics-server` (`--kubelet-insecure-tls`).
- **1 Load Generator (`t3.small`)**: Physically isolated instance running headless Locust to prevent client-side benchmarking overhead from interfering with application worker metrics.

```text
[ Locust Load Generator (t3.small) ]
               │
               ▼  HTTP (NodePort 30080)
┌────────────────────────────────────────────────────────┐
│  Kubernetes Service (NodePort: 30080 -> Port: 8000)    │
└──────────────────────────┬─────────────────────────────┘
                           ▼
 ┌──────────────────────────────────────────────────────┐
 │ Application Pods (ticketing-app: 1 to 10 replicas)   │
 │   - Requests: 250m CPU, 128Mi RAM                    │
 │   - Limits:   500m CPU, 256Mi RAM                    │
 └──────────────────────────┬───────────────────────────┘
                            │ Scraped every 15s
                            ▼
 ┌──────────────────────────────────────────────────────┐
 │ Metrics Server ──► HPA Controller (Target: 50% CPU)  │
 └──────────────────────────────────────────────────────┘
```

---

## Application & Workload Engineering

- **FastAPI Concurrency**: The CPU-heavy checkout endpoint (`/api/book`) is implemented as a synchronous function (`def book(...)`), dispatched automatically to FastAPI's internal threadpool executor. This keeps the asynchronous event loop completely unblocked for `/health` liveness/readiness probes.
- **Synthetic CPU Burn**:
  - `PAYMENT_BCRYPT_COST=12` ($2^{12} = 4096$ key expansions $\approx 200\text{--}300\text{ ms}$ CPU).
  - `PAYMENT_HASH_ROUNDS=4` (4 sequential passes $\approx 800\text{--}1200\text{ ms}$ CPU per transaction).
  - Algorithmic QR code PNG generation (in-memory Base64) + optional PDF generation (`reportlab`).
- **In-Memory Inventory**: Seat inventory is tracked per-pod in memory (`threading.Lock()`), deliberately avoiding external databases to cleanly isolate Kubernetes scheduling and autoscaling dynamics from database I/O bottlenecks.
- **Docker Multi-Stage Build**: Compiles C-extensions in a builder stage; runtime image runs unprivileged (`app:app`) on `python:3.11-slim` with a total footprint under 250 MB.

---

## Kubernetes HPA Scaling Policy

Defined in `ProjectCC/k8s/hpa.yaml`, the HPA scales between **1 and 10 replicas** targeting **50% average CPU utilization** (50% of 250m request = **125m per pod**):

- **Rapid Scale-Up**: `stabilizationWindowSeconds: 0`, adding up to **2 pods every 15 seconds** for fast spike absorption.
- **Gradual Scale-Down**: `stabilizationWindowSeconds: 60`, removing at most **1 pod every 30 seconds** to avoid thrashing and maintain warm capacity during traffic fluctuations.

---

## Workload Profiles & Test Suite

The test suite in `ProjectCC/scripts/locustfile.py` defines four realistic traffic shapes. Each primary experiment was **repeated 5 times** ($N=5$) and synchronized on fixed time grids ($\Delta t = 15\text{s}$ server, $\Delta t = 5\text{s}$ client):

| Shape | Pattern | Duration | Objective |
|:---|:---|:---:|:---|
| **Baseline** | 20 constant users | 5 min | Measure steady-state behavior without scaling |
| **Continuous** | 5 $\to$ 40 $\to$ 5 users (trapezoid) | 18 min | Verify full scale-out and scale-in lifecycle |
| **Bursty** | Two sudden 5 $\to$ 40 user spikes | 15 min | Test rapid reaction and warm-capacity hysteresis |
| **Stress** | 60 constant users | 10 min | Saturate the 10-pod ceiling and evaluate resilience |

---

## Experimental Results

### Aggregate Performance Summary

*Mean values across 5 independent runs per workload profile:*

| Workload | Pod Range | Peak Cluster CPU | Avg Throughput | Peak Throughput | Avg Latency $p_{50}$ | Avg Latency $p_{95}$ | Max Latency $p_{95}$ | Error Rate | Availability |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| **Continuous** | 1 – 10 | 1516 m | 8.54 req/s | 17.14 req/s | 162.9 ms | 911.3 ms | 2260.0 ms | 0.000% | **100.00%** |
| **Bursty** | 1 – 10 | 2047 m | 7.15 req/s | 17.90 req/s | 327.6 ms | 1291.6 ms | 5000.0 ms | 0.010% | **99.99%** |
| **Stress** | 1 – 10 | 1693 m | 14.25 req/s | 17.64 req/s | 1994.0 ms | 6312.9 ms | 16200.0 ms | 0.349% | **99.65%** |

---

### 1. Continuous Workload (Trapezoidal Demand)

The Continuous test showcases a complete, balanced horizontal scaling lifecycle:

<p align="center">
  <img src="ProjectCC/experiments/output/09_panel_continuous.png" alt="Continuous Workload Panel" width="95%" />
</p>

- **Proportional Scaling**: As concurrent users climb from 5 to 40, active pods scale smoothly from 1 to the 10-pod maximum in increments of 2 pods.
- **Latency Containment**: Median latency ($p_{50}$) stays flat at ~163 ms during scaling. Tail latency ($p_{95}$) experiences a short transient bump during pod startup before stabilizing below 900 ms.
- **Hysteresis & Stabilization**: When load drops back to 5 users, the 60-second stabilization window prevents abrupt deallocations, stepping down 1 pod every 30 seconds with **100% availability and zero errors**.

---

### 2. Bursty Workload (Dual Traffic Spikes)

The Bursty test models flash-sale traffic with two sudden surges from 5 to 40 users:

<p align="center">
  <img src="ProjectCC/experiments/output/09_panel_bursty.png" alt="Bursty Workload Panel" width="95%" />
</p>

- **Warm Capacity Advantage**: Because scale-down is constrained to 1 pod / 30s after a 60s window, the cluster only decommissions down to ~5 pods before the second burst hits.
- **Faster Second Absorption**: The residual warm pods absorb the second traffic spike significantly faster than the first cold start, proving the value of conservative scale-down behavior.
- **Peak Resource Usage**: The cluster reaches peak utilization at 2047 m CPU while sustaining **99.99% availability**.

---

### 3. Stress Workload (System Ceiling & Saturation)

The Stress test pushes 60 constant concurrent users into the deployment, deliberately exceeding total cluster capacity:

<p align="center">
  <img src="ProjectCC/experiments/output/09_panel_stress.png" alt="Stress Workload Panel" width="95%" />
</p>

- **Ceiling Clamping**: The deployment immediately scales to the 10-pod ceiling and remains locked there.
- **Throughput Saturation**: Served throughput caps at ~17.6 req/s, confirming full compute saturation of the 2-vCPU worker budget.
- **Controlled Latency Degradation**: While request queues push $p_{95}$ latency to 6.3s (peaking at 16.2s), the system does not crash: availability remains remarkably high at **99.65%** with only 0.35% transient errors.

---

### 4. Cross-Workload Comparative Analysis

Comparing aggregated data across all workloads reveals clear system design boundaries:

#### Scalability: Pods vs Served Throughput
Each pod provides approximately $1.5\text{--}1.8\text{ req/s}$ of CPU-heavy booking capacity. The cluster shows linear scalability up to ~17 req/s, after which the 10-pod limit forms a hard vertical ceiling.

<p align="center">
  <img src="ProjectCC/experiments/output/05_scalability_pods_vs_throughput.png" alt="Scalability: Pods vs Throughput" width="75%" />
</p>

#### Response Time vs Workload Intensity
Tail latency ($p_{95}$) remains stable and well below 1.5 seconds up to 40 concurrent users. The performance knee occurs between 40 and 45 users; beyond that point, capacity exhaustion drives exponential queue delays.

<p align="center">
  <img src="ProjectCC/experiments/output/06_latency_vs_workload.png" alt="Response Time vs Workload" width="75%" />
</p>

#### Normalized CPU Utilization per Pod
Average CPU per pod remains close to the 50% target ($125\text{ m}$) during normal elastic scaling, leaving ample headroom below the $250\text{ m}$ request and $500\text{ m}$ limit. Under Stress, per-pod CPU approaches full capacity.

<p align="center">
  <img src="ProjectCC/experiments/output/07_cpu_per_pod.png" alt="CPU per Pod" width="75%" />
</p>

#### Availability & Resilience
Availability remained at **99.65% – 100.0%** across all test runs, demonstrating strong fault tolerance under severe resource contention.

<p align="center">
  <img src="ProjectCC/experiments/output/08_availability.png" alt="Availability over Time" width="75%" />
</p>

---

## Cost Analysis (Self-Managed EC2 vs Amazon EKS)

A 6-month projected Total Cost of Ownership (TCO) comparison based on our lab cluster sizing:

| Component | Self-Managed on AWS EC2 | Amazon EKS | Details |
|:---|:---:|:---:|:---|
| **Control Plane Fee** | **$0.00** | **$438.00** | EKS charges $0.10/hr ($\approx \$73/\text{month}$) |
| **Control Plane VM** | **$225.50** | Included | 1x `t3.medium` on-demand ($0.0416/hr) |
| **Worker Nodes VM** | **$451.00** | **$451.00** | 2x `t3.medium` on-demand |
| **Load Generator VM** | **$112.75** | **$112.75** | 1x `t3.small` on-demand ($0.0208/hr) |
| **EBS Storage (gp3)** | **$36.00** | **$28.80** | 75 GB total (self-managed) vs 60 GB total (EKS) |
| **Network Egress** | $\approx \$10.00$ | $\approx \$10.00$ | Standard AWS data transfer |
| **Total 6-Month Estimate** | **USD ~585** | **USD ~832** | **Self-managed is ~30% cheaper** |

*Takeaway*: Self-managed Kubernetes is ~30% more cost-effective for labs, dev/test, and cost-sensitive projects, but requires manual OS patching, etcd backups, and control-plane maintenance.

---

## Quickstart & Reproduction

### Run Locally (Python 3.11+)
```bash
cd ProjectCC/app
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### Run with Docker
```bash
docker build -t ticketwave:local ProjectCC/app
docker run --rm -p 8000:8000 ticketwave:local
```

### Deploy to Kubernetes
```bash
kubectl apply -f ProjectCC/k8s/metrics-server.yaml
kubectl apply -f ProjectCC/k8s/deployment.yaml
kubectl apply -f ProjectCC/k8s/service.yaml
kubectl apply -f ProjectCC/k8s/hpa.yaml

# Verify status
kubectl get hpa ticketing-hpa
kubectl get pods -l app=ticketing
```
Access the application at `http://<NODE_PUBLIC_IP>:30080`.

### Run Benchmarks & Recreate Report Plots
```bash
# On load-generator node:
./ProjectCC/scripts/run-experiment.sh continuous continuous_run1 1080 http://<NODE_IP>:30080

# On master node:
./ProjectCC/scripts/collect-metrics.sh continuous_run1 1080
./ProjectCC/scripts/reset-inventory.sh

# Generate all output plots and tables:
python3 ProjectCC/experiments/scripts/generate_report_plots.py
```

---

## Authors & Academic Context

Developed for the **Cloud Computing** course (Academic Year 2025/2026), **Department of Computer Science**, **Sapienza University of Rome**.

- **Giovanni Ciarravano**
- **Francesco Fratello**
- **Giuseppe Marchio**
