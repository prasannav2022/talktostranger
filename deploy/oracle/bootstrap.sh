#!/bin/bash
# Executed by cloud-init on a new Ubuntu Arm64 host. No app credentials here.
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive
test "$(dpkg --print-architecture)" = arm64
. /etc/os-release
test "$ID" = ubuntu
test "$VERSION_CODENAME" = noble
apt-get -o Acquire::Retries=4 update
apt-get -o Acquire::Retries=4 install -y unzip ca-certificates curl openssl
install -d -m 0755 /etc/apt/keyrings
curl --fail --silent --show-error --retry 4 https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
chmod 0644 /etc/apt/keyrings/docker.asc
cat > /etc/apt/sources.list.d/docker.sources <<'REPO'
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: noble
Components: stable
Architectures: arm64
Signed-By: /etc/apt/keyrings/docker.asc
REPO
apt-get -o Acquire::Retries=4 update
apt-get -o Acquire::Retries=4 install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
systemctl enable --now docker
docker compose version
install -d -m 0700 -o ubuntu -g ubuntu /home/ubuntu/vibetalk
touch /var/lib/cloud/vibetalk-ready
