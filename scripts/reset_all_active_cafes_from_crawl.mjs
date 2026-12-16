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

const inputPath = process.argv[2];
if (!inputPath) {
  console.error('Usage: node scripts/reset_all_active_cafes_from_crawl.mjs <crawl-json>');
  process.exit(1);
}

const crawled = JSON.parse(fs.readFileSync(inputPath, 'utf8'));
fs.mkdirSync('reports', { recursive: true });

const normalized = crawled.map(normalizeBean);
const brands = [...new Set(normalized.map((x) => x.brand).filter(Boolean))].sort();
const summary = [];

for (const brand of brands) {
  const newRows = normalized.filter((x) => x.brand === brand);
  const existingSnap = await db.collection('beans').where('brand', '==', brand).get();
  const existingRows = existingSnap.docs.map((d) => ({ id: d.id, ...d.data() }));
  const backupPath = `reports/${brand.replace(/[^a-zA-Z0-9가-힣]+/g, '_')}-backup-${new Date().toISOString().replace(/[:.]/g, '-')}.json`;
  fs.writeFileSync(backupPath, JSON.stringify(existingRows, null, 2));

  const { batches } = await applyCrawlBeanWrites(db, newRows, existingSnap.docs);

  const verifySnap = await db.collection('beans').where('brand', '==', brand).get();
  const verifyRows = verifySnap.docs.map((d) => ({ id: d.id, ...d.data() }));
  summary.push({
    brand,
    backupPath,
    oldCount: existingRows.length,
    newCount: newRows.length,
    finalCount: verifyRows.length,
    empty: verifyRows.filter((x) => !String(x.link || x.url || '').trim()).length,
    placeholder: verifyRows.filter((x) => String(x.link || x.url || '').includes('example.com')).length,
    dead: verifyRows.filter((x) => x.linkStatus === 'dead').length,
    batches,
  });
  console.log(`done ${brand} old=${existingRows.length} new=${newRows.length} final=${verifyRows.length}`);
}

console.log(JSON.stringify(summary, null, 2));
