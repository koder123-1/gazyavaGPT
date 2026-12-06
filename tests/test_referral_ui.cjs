"use strict";
// Run with: node tests/test_referral_ui.cjs
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const nodes = {};
function node(id) {
  return nodes[id] || (nodes[id] = {
    innerHTML: "", textContent: "", value: "", style: {setProperty(){}},
    classList: {add(){}, remove(){}, toggle(){}},
    setAttribute(){}, querySelector(){return null;}, querySelectorAll(){return [];},
    addEventListener(){}, appendChild(){}, remove(){},
  });
}
const document = {
  documentElement: node("root"), body: node("body"), getElementById: node,
  querySelector(){return null;}, createElement(){return node("element");}, addEventListener(){},
};
let response = {}, status = 200;
const context = vm.createContext({
  document, navigator: {language: "en"}, localStorage: {getItem(){return null;}},
  window: {matchMedia(){return {matches:false};}, addEventListener(){}, location:{search:""}},
  performance: {now(){return 0;}}, requestAnimationFrame(){},
  setTimeout(){return 1;}, clearTimeout(){}, console,
  fetch(){return Promise.resolve({ok: status < 400, status, json(){return Promise.resolve(response);}});},
});
const source = fs.readFileSync(path.resolve(__dirname, "../miniapp/app.js"), "utf8")
  .replace(/\}\)\(\);\s*$/, `globalThis.check = {state, I18N, renderHome, renderFriends, renderError, load};})();`);
vm.runInContext(source, context);
const ui = context.check;
assert.ok(ui);
const html = () => node("view").innerHTML;
const wallet = {balance_cents:5000, initial_cents:5000, text_cost_cents:1, image_cost_cents:10};
function me() {
  return {
    user:{id:42, first_name:"Offline"}, wallet, bot_name:"Offline", model:{id:"model", title:"Model"},
    style:"auto", models:[], used_today:0, total_requests:0, bonus_streak:0,
    bonus_claimed_today:false, bonus_max_cents:10, invites:3,
    invite_reward_cents:5, invited_reward_cents:3, invite_link:"https://example.invalid/ref",
    gamification:{xp:0}, payments_enabled:true,
    referral:{pending:4, review:2, credited:13, reward_cents:2500, network_accounts:2, warning:true, check_required:true},
  };
}
const keys = ["friends_activation", "referral_status", "referral_pending", "referral_review", "referral_credited",
  "referral_warning_title", "referral_warning", "referral_check_title", "referral_check_hint"];
for (const lang of ["ru", "uk", "be", "en"]) {
  ui.state.lang = lang;
  ui.state.me = me();
  ui.state.fatal = null;
  ui.state._heroAnimated = true;
  for (const key of keys) assert.ok(ui.I18N[lang][key], `${lang}:${key}`);
  ui.renderFriends(true);
  for (const amount of ["$25.00", "$50.00", "$0.03"]) assert.ok(html().includes(amount), `${lang}:${amount}`);
  assert.ok(!html().includes("$0.05"));
  for (const key of keys) assert.ok(html().includes(ui.I18N[lang][key]), `${lang}:${key}`);
  for (const count of [4, 2, 13]) assert.ok(html().includes(`class="stat-value">${count}<`));
  assert.ok(!/\{(?:reward|friend|initial|count)\}/.test(html()));
  ui.renderHome();
  assert.ok(html().includes(ui.I18N[lang].referral_warning));
  assert.ok(html().includes('data-action="claim"'));

  // Old API responses retain their explicit reward and show no collision warning.
  delete ui.state.me.referral;
  ui.renderFriends(true);
  assert.ok(html().includes("$0.05"));
  assert.ok(!html().includes("referral-warning"));
  assert.ok(!html().includes(ui.I18N[lang].referral_check_hint));
  ui.renderHome();
  assert.ok(!html().includes("referral-warning"));
}

ui.state.lang = "en";
ui.state.me = me();
ui.state.me.invite_link = '<img src=x onerror="alert(1)">';
ui.state.me.referral.pending = '<img src=x onerror="alert(2)">';
ui.state.me.referral.review = Infinity;
ui.state.me.referral.credited = -20;
ui.state.me.referral.message = '<script>alert(3)</script>';
ui.state.me.referral.ip = "198.51.100.45";
ui.state.me.referral.user_ids = [777888999];
ui.state.top = [{name:'<img src=x onerror="alert(4)">', count:1}];
ui.renderFriends(true);
assert.ok(!html().includes("<img"));
assert.ok(!html().includes("<script"));
assert.ok(!html().includes("198.51.100.45"));
assert.ok(!html().includes("777888999"));
assert.ok(html().includes("&lt;img"));
assert.equal((html().match(/class="stat-value">0</g) || []).length, 3);

// A zero reward is valid and must not silently become the $25 default.
ui.state.me = me();
ui.state.me.referral.reward_cents = 0;
ui.renderFriends(true);
assert.ok(html().includes("+$0.00"));
assert.ok(!html().includes("$25.00"));

async function checkLoad() {
  status = 403;
  response = {error:"referral_verification", message:"<script>raw server error</script>"};
  await ui.load();
  assert.equal(ui.state.fatal, ui.I18N.en.referral_check_hint);
  ui.renderError();
  assert.ok(!html().includes("referral_verification"));
  assert.ok(!html().includes("raw server error"));
  status = 200;
  response = me();
  await ui.load();
  assert.equal(ui.state.fatal, null);
  assert.equal(ui.state.paywall, null);
  ui.renderHome();
  assert.ok(html().includes('data-action="claim"'));
  console.log("Referral UI checks passed: 4 languages, $25 rewards, status counts, shared-IP notes, escaping, and normal access.");
}
checkLoad().catch(error => {console.error(error); process.exitCode=1;});
