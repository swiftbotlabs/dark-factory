# Running the Service

## Build

```bash
docker build -t exposure-stage1 .
```

## Run

```bash
docker run -d -p 8080:8080 -e PORT=8080 --name exposure-stage1 exposure-stage1
```

The service will be available at `http://localhost:8080`.

## Health Check

```bash
curl http://localhost:8080/health
```

Should return `200 OK` once the service is ready.