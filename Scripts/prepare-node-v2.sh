#!/bin/bash
set -e

echo "=========================================="
echo "  K8s Node Preparation (v2 - Ubuntu repos)"
echo "=========================================="

# ----- 1-4 già fatti dal precedente script: skip se già eseguito -----

echo ">>> [1/8] Aggiornamento pacchetti..."
sudo apt-get update -y

echo ">>> [2/8] Verifica swap..."
sudo swapoff -a
sudo sed -i '/ swap / s/^\(.*\)$/#\1/g' /etc/fstab

echo ">>> [3/8] Moduli kernel..."
cat <<EOF | sudo tee /etc/modules-load.d/k8s.conf
overlay
br_netfilter
EOF
sudo modprobe overlay
sudo modprobe br_netfilter

echo ">>> [4/8] Parametri sysctl..."
cat <<EOF | sudo tee /etc/sysctl.d/k8s.conf
net.bridge.bridge-nf-call-iptables  = 1
net.bridge.bridge-nf-call-ip6tables = 1
net.ipv4.ip_forward                 = 1
EOF
sudo sysctl --system

# ----- 5. containerd dai repo Ubuntu (NUOVO) -----
echo ">>> [5/8] Installazione containerd (repo Ubuntu)..."
sudo apt-get install -y containerd

# ----- 6. Config containerd con SystemdCgroup -----
echo ">>> [6/8] Configurazione containerd..."
sudo mkdir -p /etc/containerd
containerd config default | sudo tee /etc/containerd/config.toml > /dev/null
sudo sed -i 's/SystemdCgroup = false/SystemdCgroup = true/' /etc/containerd/config.toml
sudo systemctl restart containerd
sudo systemctl enable containerd

# ----- 7. Kubernetes -----
echo ">>> [7/8] Installazione kubeadm/kubelet/kubectl..."
sudo apt-get install -y apt-transport-https ca-certificates curl gpg

sudo mkdir -p /etc/apt/keyrings
curl -fsSL https://pkgs.k8s.io/core:/stable:/v1.29/deb/Release.key | \
  sudo gpg --dearmor -o /etc/apt/keyrings/kubernetes-apt-keyring.gpg

echo 'deb [signed-by=/etc/apt/keyrings/kubernetes-apt-keyring.gpg] https://pkgs.k8s.io/core:/stable:/v1.29/deb/ /' | \
  sudo tee /etc/apt/sources.list.d/kubernetes.list

sudo apt-get update -y
sudo apt-get install -y kubelet kubeadm kubectl
sudo apt-mark hold kubelet kubeadm kubectl

# ----- 8. Verifica -----
echo ">>> [8/8] Verifica..."
kubeadm version --output=short
kubectl version --client --output=yaml | head -5
kubelet --version
sudo systemctl is-active containerd

echo ""
echo "=========================================="
echo "  ✓ Preparazione completata!"
echo "=========================================="