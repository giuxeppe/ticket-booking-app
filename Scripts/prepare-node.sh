#!/bin/bash
set -e  # esci subito se un comando fallisce

echo "=========================================="
echo "  Kubernetes Node Preparation Script"
echo "=========================================="

# ----- 1. Aggiornamento sistema -----
echo ">>> [1/8] Aggiornamento pacchetti sistema..."
sudo apt-get update -y
sudo apt-get upgrade -y

# ----- 2. Disabilita swap (Kubernetes lo richiede) -----
echo ">>> [2/8] Disabilitazione swap..."
sudo swapoff -a
sudo sed -i '/ swap / s/^\(.*\)$/#\1/g' /etc/fstab

# ----- 3. Caricamento moduli kernel -----
echo ">>> [3/8] Configurazione moduli kernel..."
cat <<EOF | sudo tee /etc/modules-load.d/k8s.conf
overlay
br_netfilter
EOF

sudo modprobe overlay
sudo modprobe br_netfilter

# ----- 4. Parametri sysctl per il networking K8s -----
echo ">>> [4/8] Configurazione sysctl..."
cat <<EOF | sudo tee /etc/sysctl.d/k8s.conf
net.bridge.bridge-nf-call-iptables  = 1
net.bridge.bridge-nf-call-ip6tables = 1
net.ipv4.ip_forward                 = 1
EOF

sudo sysctl --system

# ----- 5. Installazione containerd -----
echo ">>> [5/8] Installazione containerd..."
sudo apt-get install -y ca-certificates curl gnupg
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | \
  sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
sudo chmod a+r /etc/apt/keyrings/docker.gpg

echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
https://download.docker.com/linux/ubuntu $(lsb_release -cs) stable" | \
  sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

sudo apt-get update -y
sudo apt-get install -y containerd.io

# ----- 6. Configurazione containerd (CGroup systemd) -----
echo ">>> [6/8] Configurazione containerd con SystemdCgroup..."
sudo mkdir -p /etc/containerd
containerd config default | sudo tee /etc/containerd/config.toml > /dev/null
sudo sed -i 's/SystemdCgroup = false/SystemdCgroup = true/' /etc/containerd/config.toml
sudo systemctl restart containerd
sudo systemctl enable containerd

# ----- 7. Installazione kubeadm, kubelet, kubectl -----
echo ">>> [7/8] Installazione kubeadm, kubelet, kubectl..."
sudo apt-get install -y apt-transport-https ca-certificates curl

curl -fsSL https://pkgs.k8s.io/core:/stable:/v1.29/deb/Release.key | \
  sudo gpg --dearmor -o /etc/apt/keyrings/kubernetes-apt-keyring.gpg

echo 'deb [signed-by=/etc/apt/keyrings/kubernetes-apt-keyring.gpg] \
https://pkgs.k8s.io/core:/stable:/v1.29/deb/ /' | \
  sudo tee /etc/apt/sources.list.d/kubernetes.list

sudo apt-get update -y
sudo apt-get install -y kubelet kubeadm kubectl
sudo apt-mark hold kubelet kubeadm kubectl

# ----- 8. Verifica installazione -----
echo ">>> [8/8] Verifica installazione..."
echo "-----"
kubeadm version
echo "-----"
kubectl version --client
echo "-----"
kubelet --version
echo "-----"
sudo systemctl is-active containerd

echo ""
echo "=========================================="
echo "  ✓ Preparazione nodo completata!"
echo "=========================================="