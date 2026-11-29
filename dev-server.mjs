// 로컬 실행용 서버 (외부 패키지 없음, Node 18 이상)
//   실행:  node dev-server.mjs   →  브라우저에서 http://localhost:3000 열기
// 정적 파일을 서빙하고, /api/subway 요청은 Vercel 함수와 똑같이 서울시 API로 중계한다.
// 인증키는 api/subway.js 에 적힌 기존 키(또는 환경변수 SEOUL_SUBWAY_API_KEY)를 그대로 쓴다.

import http from "node:http";
import { readFile } from "node:fs/promises";
import { extname, join, normalize } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = fileURLToPath(new URL(".", import.meta.url));
const PORT = Number(process.env.PORT) || 3000;

async function getApiKey() {
  if (process.env.SEOUL_SUBWAY_API_KEY) return process.env.SEOUL_SUBWAY_API_KEY.trim();
  const src = await readFile(join(ROOT, "api", "subway.js"), "utf8");
  const m = src.match(/SEOUL_SUBWAY_API_KEY\s*\|\|\s*"([^"]+)"/);
  return m ? m[1].trim() : "";
}

const TYPES = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".mjs": "text/javascript; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".png": "image/png",
  ".svg": "image/svg+xml",
  ".ico": "image/x-icon",
};

function sendJson(res, status, obj) {
  res.writeHead(status, { "Content-Type": "application/json; charset=utf-8" });
  res.end(JSON.stringify(obj));
}

async function handleSubway(url, res) {
  const station = url.searchParams.get("station");
  if (!station) return sendJson(res, 400, { error: "station 파라미터가 필요합니다." });
  const apiKey = await getApiKey();
  if (!apiKey) return sendJson(res, 500, { error: "API 키를 찾을 수 없습니다 (api/subway.js 확인)." });

  const target = `http://swopenAPI.seoul.go.kr/api/subway/${apiKey}/json/realtimeStationArrival/0/30/${encodeURIComponent(station)}`;
  try {
    const upstream = await fetch(target, { headers: { "User-Agent": "Mozilla/5.0" } });
    const text = await upstream.text();
    res.writeHead(200, { "Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store" });
    res.end(text);
  } catch (err) {
    sendJson(res, 502, { error: "API_FETCH_FAILED", detail: err.message });
  }
}

async function handleStatic(url, res) {
  let path = decodeURIComponent(url.pathname);
  if (path === "/") path = "/index.html";
  const filePath = normalize(join(ROOT, path));
  if (!filePath.startsWith(normalize(ROOT))) {
    res.writeHead(403);
    return res.end("Forbidden");
  }
  try {
    const data = await readFile(filePath);
    res.writeHead(200, { "Content-Type": TYPES[extname(filePath).toLowerCase()] || "application/octet-stream" });
    res.end(data);
  } catch {
    res.writeHead(404);
    res.end("Not found");
  }
}

http
  .createServer(async (req, res) => {
    const url = new URL(req.url, `http://${req.headers.host || "localhost"}`);
    if (url.pathname === "/api/subway") return handleSubway(url, res);
    return handleStatic(url, res);
  })
  .listen(PORT, () => {
    console.log(`로컬 서버 실행 중: http://localhost:${PORT}`);
  });
