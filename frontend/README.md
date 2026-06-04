# Frontend

React + TypeScript SPA for DocQuery.

## Development

```bash
npm install
npm run dev
```

Backend should be running at `http://localhost:8000` (or set `VITE_API_URL`).

## Production build

```bash
npm run build
```

Docker image uses nginx to serve the built assets (see `Dockerfile`).

## Pages

- **Login** — signup/sign-in
- **Upload** — file upload, document library, delete
- **Chat** — Q&A with source citations
