// 2-22 Node/Express 对照（环境前提：本机未安装 Node 依赖/未实跑；仅作安全要点审查）
import express from 'express';
import helmet from 'helmet';
import cors from 'cors';
import rateLimit from 'express-rate-limit';
import pg from 'pg';

const pool = new pg.Pool({ connectionString: process.env.DATABASE_URL });
const allowlist = (process.env.ALLOWED_ORIGINS || 'http://127.0.0.1:8080').split(',');
const app = express();
app.disable('x-powered-by');
app.use(helmet());
app.use(cors({ origin: (origin, cb) => cb(null, !origin || allowlist.includes(origin)), credentials: false, methods: ['GET'], allowedHeaders: ['Authorization'] }));
app.use(rateLimit({ windowMs: 60_000, limit: 60, standardHeaders: true, legacyHeaders: false, handler: (req, res) => res.status(429).json({ error: 'rate_limited', retry_after_s: 60 }) }));
app.use(express.json({ limit: '16kb' }));

function requireToken(req, res, next) {
  const h = req.headers.authorization || '';
  const token = h.startsWith('Bearer ') ? h.slice(7) : '';
  if (!token) return res.status(401).json({ error: 'missing bearer token' });
  if (!process.env.API_TOKEN || token !== process.env.API_TOKEN) return res.status(401).json({ error: 'invalid token' });
  next();
}

app.get('/parks/near', requireToken, async (req, res, next) => {
  try {
    const lon = Number(req.query.lon), lat = Number(req.query.lat);
    const radius = Math.min(Math.max(Number(req.query.radius_m || 1000), 1), 10000);
    const limit = Math.min(Math.max(Number(req.query.limit || 5), 1), 20);
    if (!Number.isFinite(lon) || !Number.isFinite(lat)) return res.status(422).json({ error: 'invalid lon/lat' });
    // 参数化：$1..$5，绝不使用模板字符串拼接
    const { rows } = await pool.query(
      `SELECT osm_id, name, area_m2,
              ST_Distance(geom::geography, ST_SetSRID(ST_MakePoint($1, $2), 4326)::geography) AS dist_m
         FROM parks
        WHERE ST_DWithin(geom::geography, ST_SetSRID(ST_MakePoint($1, $2), 4326)::geography, $3)
        ORDER BY dist_m LIMIT $4`,
      [lon, lat, radius, limit]);
    res.json({ count: rows.length, items: rows });
  } catch (err) {
    // 日志与响应分离：不把 err.stack / 数据库细节返回客户端
    console.error(err);
    next(err);
  }
});

app.use((err, req, res, next) => { res.status(500).json({ error: 'internal_error' }); });
app.listen(8000, '127.0.0.1');
