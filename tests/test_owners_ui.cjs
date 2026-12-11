"use strict";
// Run with: node tests/test_owners_ui.cjs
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
const context = vm.createContext({
  document, navigator: {language:"en"}, localStorage: {getItem(){return null;}},
  window: {matchMedia(){return {matches:false};}, addEventListener(){}, location:{search:""}},
  performance: {now(){return 0;}}, requestAnimationFrame(){},
  setTimeout(){return 1;}, clearTimeout(){}, console,
});
const source = fs.readFileSync(path.resolve(__dirname, "../miniapp/app.js"), "utf8")
  .replace(/\}\)\(\);\s*$/, "globalThis.check = {state, renderAdmin, renderAdminUser};})();");
vm.runInContext(source, context);
const ui = context.check;
assert.ok(ui);
ui.state.adminScreen = "roles";
ui.state.me = {is_admin:true, is_staff:true, role_title:"👑 Владелец"};
const html = () => node("view").innerHTML;
function render(data) {
  ui.state.adminData = data;
  ui.renderAdmin();
  return html();
}
function ownerCount() {
  return (html().match(/class="row-title">👑 Владелец</g) || []).length;
}

// Legacy responses still expose the primary owner and never offer to demote it.
render({owner_id:101, items:[{user_id:101, name:"Old admin", role_title:"🛡 Админ"}], env_admins:[101]});
assert.equal(ownerCount(), 1);
assert.ok(html().includes("ID 101"));
assert.ok(!html().includes("Old admin"));
assert.ok(!html().includes('data-action="admin-role-clear"'));
assert.ok(!html().includes("админ из ADMIN_IDS"));

// The new list includes both owners even if a stale DB/admin list overlaps it.
for (const lang of ["ru", "uk", "be", "en"]) {
  ui.state.lang = lang;
  render({
    owner_id:101, owner_ids:[101, 202],
    items:[
      {user_id:"202", name:"Stale owner role", role_title:"🎫 Саппорт"},
      {user_id:303, name:"Staff member", role_title:"🛡 Админ"},
    ],
    env_admins:["101", 202, 404],
    assignable:[{role:"admin", title:"🛡 Админ"}],
  });
  assert.equal(ownerCount(), 2);
  for (const id of [101, 202]) {
    assert.equal((html().match(new RegExp("ID " + id + "<", "g")) || []).length, 1);
    assert.ok(!html().includes('data-action="admin-role-clear" data-value="' + id + '"'));
  }
  assert.ok(html().includes("Владельцы"));
  assert.ok(html().includes("Все владельцы имеют полный доступ"));
  assert.ok(html().includes("OWNER_ID и OWNER_IDS"));
  assert.ok(!html().includes("Stale owner role"));
  assert.ok(html().includes("Staff member"));
  assert.ok(html().includes('data-action="admin-role-clear" data-value="303"'));
  assert.ok(html().includes("ID 404"));
  assert.ok(html().includes('data-action="admin-role-grant" data-value="admin"'));
}

// An array is authoritative; only missing or non-array fields use the old field.
render({owner_id:909, owner_ids:[101, 202]});
assert.equal(ownerCount(), 2);
assert.ok(!html().includes("ID 909"));
render({owner_id:909, owner_ids:[]});
assert.equal(ownerCount(), 0);
assert.ok(html().includes("Владельцы не заданы"));
for (const owner_ids of [undefined, null, "101,202", {}]) {
  render({owner_id:101, owner_ids});
  assert.equal(ownerCount(), 1);
  assert.ok(html().includes("ID 101"));
}
for (const data of [{}, {owner_id:0}, {owner_ids:[]}]) {
  render(data);
  assert.equal(ownerCount(), 0);
  assert.ok(html().includes("Владельцы не заданы"));
  assert.ok(!html().includes("ID 0"));
}

// IDs and labels are escaped in text and attributes, including legacy payloads.
const payload = '<img src=x onerror="alert(1)">';
for (const ownerData of [{owner_id:payload}, {owner_ids:[payload]}]) {
  render(ownerData);
  assert.ok(!html().includes("<img"));
  assert.ok(html().includes("&lt;img"));
}
render({
  owner_ids:[101], env_admins:[payload],
  items:[{user_id:payload, name:payload, role_title:payload}],
  assignable:[{role:payload, title:payload}],
});
assert.ok(!html().includes("<img"));
assert.ok(!html().includes('onerror="'));
assert.ok(html().includes('data-value="&lt;img src=x onerror=&quot;alert(1)&quot;&gt;"'));

// The owners list stays within the staff-only admin view.
ui.state.adminUser = {card:{user:{id:202, name:"Co-owner", wallet:{}}, role:"owner", role_title:"👑 Владелец", can_manage_roles:true, assignable:[], models:[]}};
ui.renderAdminUser();
assert.ok(html().includes("Владелец защищён от блокировки"));
assert.ok(!html().includes('data-action="admin-user-ban"'));
assert.ok(!html().includes('data-action="admin-user-role-clear"'));

ui.state.me = {is_admin:false, is_staff:false};
render({owner_ids:[101, 202]});
assert.ok(html().includes("Нет доступа"));
assert.ok(!html().includes("ID 101"));
assert.ok(!html().includes("ID 202"));
console.log("Owner UI checks passed: multiple owners, legacy fallback, protected rows, Russian admin labels, escaping, and access guard.");
