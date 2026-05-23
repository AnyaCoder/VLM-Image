# embedding_server

Minimal FastAPI embedding retrieval server for explicit tool recall from n8n.

## Run

```bash
conda activate deepscan
cd /data/AnyaCoder/PythonProject/VLM-Image/embedding_server
HF_ENDPOINT=https://hf-mirror.com CUDA_VISIBLE_DEVICES=2 bash start_server.sh
```

Default port for `CUDA_VISIBLE_DEVICES=2` is `8302`.

## API

- `GET /healthz`
- `POST /embed`
- `POST /index`
- `POST /search`
- `POST /retrieve`
- `POST /index/save`
- `POST /index/load`

`/retrieve` is the main endpoint intended for n8n HTTP Request nodes. It can index `documents` for a `collection` and then search the same collection in one request.
