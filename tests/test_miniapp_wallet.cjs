"use strict";
// Run with: node tests/test_miniapp_wallet.cjs
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const assert = require("node:assert/strict");
const repo = path.resolve(__dirname, "..");
const nodes = {};
const listeners = {};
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
  querySelector(){return null;}, createElement(){return node("element");},
  addEventListener(type, fn){ (listeners[type] ||= []).push(fn); },
};
let response = {}, calls = [];
const context = vm.createContext({
  document, navigator: {language:"en"}, localStorage:{getItem(){return null;}},
  window:{matchMedia(){return {matches:false};},addEventListener(){},location:{search:""}},
  performance:{now(){return 0;}}, requestAnimationFrame(){}, setTimeout(){return 1;},
  clearTimeout(){}, console,
  fetch(url, options){
    calls.push({url, body: JSON.parse(options.body)});
    return Promise.resolve({ok:true,json(){return Promise.resolve(response);}});
  },
});
let source = fs.readFileSync(path.join(repo, "miniapp", "app.js"), "utf8");
source = source.replace(/\}\)\(\);\s*$/, `globalThis.check = {state, I18N, money, renderHome, renderStats,
  renderProfile, renderFriends, renderBuy, renderAdminDash, renderAdminUser, renderAdminPromos,
  renderAdminPayments, renderAdminStats, renderAdminSettings, claimBonus, applyPromo, buyCustom};})();`);
vm.runInContext(source, context);
const t = context.check;
assert.ok(t);
const wallet = {balance_cents:4269,spent_cents:731,spent_today_cents:101,initial_cents:5000,text_cost_cents:1,image_cost_cents:10};
t.state.fatal = null;
t.state._heroAnimated = true;
t.state.me = {
  user:{id:42,first_name:"Offline",username:"offline"},wallet,model:{id:"model",title:"Model"},
  style:"auto",models:[],used_today:41,total_requests:142,bonus_streak:2,
  bonus_claimed_today:false,bonus_max_cents:10,invites:3,invite_reward_cents:5,invited_reward_cents:3,
  payments_enabled:true,is_admin:true,is_staff:true,gamification:{xp:300},invite_link:"https://example.invalid/ref",
};
t.state.buy = {enabled:true,wallet,credit_cents_per_star:2,rate:2,min_stars:1,max_stars:10000,
  packages:[{requests:30,credit_cents:30,stars:3}],models:[],support:{enabled:false}};
function html() {return node("view").innerHTML;}
function moneyVisible(expected) {assert.ok(html().includes(expected), expected + " missing in " + html().slice(0,400));}
for (const lang of ["ru","uk","be","en"]) {
  t.state.lang = lang;
  for (const key of ["wallet_balance","wallet_prices","wallet_terms","wallet_grant","wallet_grant_all",
    "wallet_amount_ph","wallet_invalid_amount","wallet_spent","wallet_initial","promo_ok"]) {
    assert.ok(t.I18N[lang][key], lang + ":" + key);
  }
  t.renderHome(); moneyVisible("$42.69"); moneyVisible("$50.00"); moneyVisible("$0.01"); moneyVisible("$0.10");
  assert.ok(!html().includes("∞"));
  t.renderProfile(); moneyVisible("$42.69"); moneyVisible("$1.01");
  t.renderStats(); moneyVisible("$7.31"); moneyVisible("$1.01");
  t.renderFriends(true); moneyVisible("$0.05"); moneyVisible("$0.03");
  t.renderBuy(); moneyVisible("$0.30"); moneyVisible("$0.02");
  assert.ok(!/30\s+(?:requests|запросов|запитів|запытаў)/.test(html()));
  t.renderAdminDash(); assert.ok(html().includes('step="0.01"'));
  t.state.adminUser = {card:{user:{id:42,wallet},models:[],assignable:[]}};
  t.renderAdminUser(); moneyVisible("$42.69"); assert.ok(!html().includes("admin-images"));
  t.state.adminData = {stats:{credit_cents:125,requests:999},items:[{kind:"requests",requests:999,credit_cents:125,name:"Offline",refunded:true}]};
  t.renderAdminPayments(); moneyVisible("$1.25");
  assert.ok(!html().includes("$9.99"));
  assert.ok(!html().includes("$999.00"));
  t.state.adminData = {stats:{},items:[{code:"PROMO",credit_cents:23}]};
  t.renderAdminPromos(); moneyVisible("$0.23"); assert.ok(html().includes('id="admin-promo-amount"'));
  t.state.adminData = {runtime:{model:"M",daily_limit:0,billing:wallet}};
  t.renderAdminStats(); moneyVisible("$0.01"); moneyVisible("$0.10"); assert.ok(!html().includes("∞"));
  t.state.adminData = {settings:{billing:wallet,items:[{key:"daily_limit",label:"STALEQUOTA"},{key:"image_daily_limit",label:"STALEIMAGE"}]}};
  t.renderAdminSettings(); assert.ok(!html().includes("STALE")); moneyVisible("$50.00");
}
assert.equal(t.money(1), "$0.01");
assert.equal(t.money(10), "$0.10");
assert.equal(t.money(5000), "$50.00");
assert.equal(t.money(1000000000000), "$10000000000.00");
assert.equal(t.money(-125), "-$1.25");
async function flush() {for(let i=0;i<12;i++) await Promise.resolve();}
async function runActions() {
  t.state.lang = "en";
  response = {claimed:true,amount_cents:3,streak:3,wallet:{...wallet,balance_cents:4272}};
  t.claimBonus(); await flush();
  assert.equal(t.state.me.wallet.balance_cents,4272);
  assert.equal(t.state.buy.wallet.balance_cents,4272);
  assert.ok(node("toast").textContent.includes("$0.03"));
  node("promo-input").value = "PROMO";
  response = {status:"ok",credit_cents:23,wallet:{...wallet,balance_cents:4295}};
  t.applyPromo(); await flush();
  assert.equal(t.state.me.wallet.balance_cents,4295);
  assert.equal(t.state.buy.wallet.balance_cents,4295);
  assert.ok(node("toast").textContent.includes("$0.23"));
  response = {};
  const start = calls.length;
  node("buy-stars").value = "2.5"; t.buyCustom(); await flush();
  assert.equal(calls.length,start);
  node("buy-stars").value = "4"; t.buyCustom(); await flush();
  const invoice = calls.at(-1);
  assert.equal(invoice.url,"/app/api/invoice");
  assert.equal(invoice.body.stars,4);
  assert.equal(invoice.body.requests,8);
  for (const fn of listeners.input) fn({target:{id:"buy-stars",value:"4"}});
  assert.ok(node("buy-credit-preview").textContent.includes("$0.08"));
  console.log("Offline UI checks passed: 4 languages, wallet screens, admin dollars, bonus/promo refresh, Stars conversion.");
}
runActions().catch(error => {console.error(error);process.exitCode=1;});
