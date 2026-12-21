const { test } = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');
const result = { exports: {} };
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../src/service.js'), 'utf8'), {
  require: (name) => name === './paths' ? {} : require(name),
  module: result, process, fetch, AbortSignal, setTimeout, console,
});
test('configured IPv4 and IPv6 bind addresses yield the actual port', () => {
  const { portFromBind } = result.exports;
  assert.equal(typeof portFromBind, 'function');
  assert.equal(portFromBind('0.0.0.0:9911\r\n'), 9911);
  assert.equal(portFromBind('[::]:9922'), 9922);
  assert.throws(() => portFromBind('0.0.0.0:0'));
  assert.throws(() => portFromBind('0.0.0.0:99999'));
  assert.throws(() => portFromBind('invalid'));
});
