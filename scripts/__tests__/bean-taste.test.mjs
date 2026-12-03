import assert from "node:assert/strict";
import { createRequire } from "node:module";
import test from "node:test";
import { register } from "ts-node";

register({ transpileOnly: true, compilerOptions: { module: "CommonJS", moduleResolution: "Node" } });
const require = createRequire(import.meta.url);
const { getBeanDescription, matchesBeanFlavor, readBeanTaste } = require("../../src/utils/beanTaste.ts");

test("recovers origin and processing from the title and reads official legacy notes", () => {
  const taste = readBeanTaste({
    name: "에티오피아 리무 아가로 토착종 워시드",
    origin: "로스팅",
    flavors: [],
    flavor_notes: "섬세한 홍차 향과 싱그러운 살구 용량 : 250g / 1kg",
  });
  assert.equal(taste.origin, "에티오피아");
  assert.equal(taste.processing, "워시드");
  assert.equal(taste.notes, "섬세한 홍차 향과 싱그러운 살구");
  assert.equal(getBeanDescription(taste.notes + " 용량 : 250g / 1kg", taste.notes), "용량 : 250g / 1kg");
  assert.equal(matchesBeanFlavor(taste, ["티라이크", "와이니"]), true);
  assert.equal(matchesBeanFlavor(taste, ["와이니"]), false);
});

test("accepts either selected cup-note group and ignores wine yeast or grapes alone", () => {
  assert.equal(matchesBeanFlavor(readBeanTaste({ flavors: ["Earl Grey"] }), ["티라이크"]), true);
  assert.equal(matchesBeanFlavor(readBeanTaste({ flavor: "레드와인, 복숭아" }), ["티라이크", "와이니"]), true);
  assert.equal(matchesBeanFlavor(readBeanTaste({ flavor_notes: "청포도, red wine yeast" }), ["와이니"]), false);
  assert.equal(matchesBeanFlavor(readBeanTaste({ name: "Ethiopia Red Wine Washed" }), ["와이니"]), false);
});

test("keeps explicit fields and distinguishes the Geisha variety from Panama", () => {
  const taste = readBeanTaste({ name: "Geisha Washed", origin: "Ethiopia", processing: "Semi-Washed" });
  assert.equal(taste.origin, "에티오피아");
  assert.equal(taste.processing, "세미워시드");
  assert.equal(readBeanTaste({ name: "Geisha Washed" }).origin, null);
  assert.equal(readBeanTaste({ name: "Guatemala Pulped Natural" }).processing, "펄프드 내추럴");
});
