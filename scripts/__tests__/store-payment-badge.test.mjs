import assert from 'node:assert/strict';
import fs from 'node:fs';
import Module from 'node:module';
import path from 'node:path';
import test from 'node:test';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import ts from 'typescript';

const filename = path.resolve('src/components/StorePaymentBadge.tsx');
const { outputText } = ts.transpileModule(fs.readFileSync(filename, 'utf8'), {
  compilerOptions: { jsx: ts.JsxEmit.ReactJSX, module: ts.ModuleKind.CommonJS },
});
const badgeModule = new Module(filename);
badgeModule.filename = filename;
badgeModule.paths = Module._nodeModulePaths(path.dirname(filename));
badgeModule._compile(outputText, filename);

function renderBadge(storeUrl) {
  return renderToStaticMarkup(createElement(badgeModule.exports.StorePaymentBadge, { storeUrl }));
}

test('shows Naver Pay for confirmed official product pages', () => {
  assert.match(renderBadge('https://anthracitecoffee.com/shop/?idx=73'), /네이버페이 가능/);
  assert.match(renderBadge('https://www.centercoffee.co.kr/67/?idx=220&utm_source=coffee'), /네이버페이 가능/);
});

test('keeps other products, lookalike stores and ambiguous links unlabelled', () => {
  for (const storeUrl of [
    undefined,
    'https://anthracitecoffee.com/shop/?idx=71',
    'https://centercoffee.co.kr/67/?idx=267',
    'https://centercoffee.co.kr/other/?idx=220',
    'https://centercoffee.co.kr/67/?idx=220&idx=267',
    'https://anthracitecoffee.com.example.com/shop/?idx=73',
    'http://anthracitecoffee.com/shop/?idx=73',
  ]) {
    assert.equal(renderBadge(storeUrl), '', storeUrl);
  }
});
