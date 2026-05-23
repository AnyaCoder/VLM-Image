#!/bin/bash

docker stop n8n
docker rm n8n

docker run -d --name n8n --restart always -p 5678:5678 \
  --network n8n-net \
  -e N8N_HOST=0.0.0.0 \
  -e N8N_PORT=5678 \
  -e N8N_PROTOCOL=http \
  -e NODE_ENV=production \
  -e N8N_EDITOR_BASE_URL=http://10.126.56.7:5678 \
  -e WEBHOOK_URL=http://10.126.56.7:5678 \
  -e GENERIC_TIMEZONE=Asia/Shanghai \
  -e TZ=Asia/Shanghai \
  -e N8N_SECURE_COOKIE=false \
  -e N8N_SSRF_PROTECTION_ENABLED=false \
  -e N8N_SSRF_ALLOWED_IP_RANGES=10.0.0.0/8,127.0.0.0/8,10.126.56.7/32,10.126.62.90/32,172.16.0.0/12 \
  -e N8N_RUNNERS_ENABLED=true \
  -e N8N_RUNNERS_MODE=external \
  -e N8N_RUNNERS_TASK_TIMEOUT=600 \
  -e N8N_RUNNERS_TASK_REQUEST_TIMEOUT=120 \
  -e N8N_RUNNERS_BROKER_LISTEN_ADDRESS=0.0.0.0 \
  -e N8N_RUNNERS_AUTH_TOKEN=your-secret-here \
  -e N8N_NATIVE_PYTHON_RUNNER=true \
  -v n8n_data:/home/node/.n8n \
  swr.cn-north-4.myhuaweicloud.com/ddn-k8s/docker.io/n8nio/n8n:2.16.0