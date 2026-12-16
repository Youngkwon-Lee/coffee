import fs from 'fs';
import { normalizeBean } from './lib/catalog-row.mjs';
import { initializeApp, cert, applicationDefault } from 'firebase-admin/app';
import { getFirestore } from 'firebase-admin/firestore';
import { applyCrawlBeanWrites } from './lib/crawl-bean-identity.mjs';

// firestore.rules가 beans 쓰기를 admin/system 클레임으로 제한하므로 Admin SDK 필수
const credPath = process.env.GOOGLE_APPLICATION_CREDENTIALS || 'firebase_credentials.json';
const app = fs.existsSync(credPath)
  ? initializeApp({ credential: cert(JSON.parse(fs.readFileSync(credPath, 'utf8'))) })
  : initializeApp({ credential: applicationDefault(), projectId: 'coffee-37b81' });
const db = getFirestore(app);

const [inputPath, brand] = process.argv.slice(2);
if (!inputPath || !brand) {
  console.error('Usage: node scripts/reset_single_brand_from_crawl.mjs <crawl-json> <brand>');
  process.exit(1);
}

const rows = JSON.parse(fs.readFileSync(inputPath, 'utf8'));
fs.mkdirSync('reports', { recursive: true });

const filtered = rows.filter((x) => String(x.brand || '').trim() === brand).map(normalizeBean);
if (!filtered.length) throw new Error('No rows for requested brand');
const snap = await db.collection('beans').where('brand', '==', brand).get();
fs.writeFileSync(`reports/${brand.replace(/[^a-zA-Z0-9가-힣]+/g,'_')}-backup-${new Date().toISOString().replace(/[:.]/g,'-')}.json`, JSON.stringify(snap.docs.map(d => ({ id: d.id, ...d.data() })), null, 2));

const { deleted } = await applyCrawlBeanWrites(db, filtered, snap.docs);
console.log(JSON.stringify({ brand, rows: filtered.length, deleted }, null, 2));
