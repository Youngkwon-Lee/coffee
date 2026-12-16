import crypto from 'node:crypto';

function slugId(name) {
  return `_${String(name || '').toLowerCase().replace(/[^a-z0-9가-힣]+/g, '_').replace(/^_+|_+$/g, '')}`;
}

export function normalizeBean(bean) {
  const now = new Date();
  const image = bean.image || (Array.isArray(bean.images) && bean.images[0]) || null;
  const link = bean.link || bean.url || '';
  const out = {
    name: bean.name,
    brand: bean.brand,
    price: bean.price,
    regular_price_krw: bean.regular_price_krw,
    sale_price_krw: bean.sale_price_krw,
    origin: bean.origin,
    roast: bean.roast,
    flavor: bean.flavor,
    process: bean.process,
    variety: bean.variety,
    producer: bean.producer,
    region: bean.region,
    altitude: bean.altitude,
    category: bean.category,
    image,
    images: bean.images,
    link,
    url: bean.url || link,
    flavor_notes: bean.flavor_notes,
    flavor_notes_image: bean.flavor_notes_image,
    flavor_notes_image_pending: bean.flavor_notes_image_pending,
    flavors: bean.flavors,
    processing: bean.processing,
    description: bean.description,
    cafe_id: bean.cafe_id,
    weight_g: bean.weight_g,
    weight_options_g: bean.weight_options_g,
    isActive: true,
    active: true,
    isSample: false,
    linkStatus: link ? 'ok' : 'invalid',
    createdAt: now,
    lastUpdated: now,
    updatedAt: now,
  };
  Object.keys(out).forEach((k) => (out[k] == null || out[k] === '') && delete out[k]);
  out.id = `${out.brand}${slugId(out.name)}`;
  return out;
}

export function catalogHash(out) {
  return crypto.createHash('md5').update(JSON.stringify({
    name: out.name, brand: out.brand, price: out.price, origin: out.origin, process: out.process,
    variety: out.variety, region: out.region, image: out.image, url: out.url, weight_g: out.weight_g,
    weight_options_g: out.weight_options_g, flavor_notes: out.flavor_notes
  })).digest('hex');
}
