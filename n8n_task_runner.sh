# 创建网络
# docker network create n8n-net

docker stop n8n-runners
docker rm n8n-runners

docker run -d --name n8n-runners --restart always \
  --network n8n-net \
  -e N8N_RUNNERS_AUTH_TOKEN=your-secret-here \
  -e N8N_RUNNERS_TASK_BROKER_URI=http://n8n:5679 \
  -e N8N_RUNNERS_AUTO_SHUTDOWN_TIMEOUT=600 \
  -e N8N_RUNNERS_TASK_TIMEOUT=600 \
  -v /data/AnyaCoder/PythonProject/VLM-Image/n8n-task-runners.json:/etc/n8n-task-runners.json \
  my-n8n-runners:2.16.0
